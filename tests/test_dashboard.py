"""The dashboard's tests (05b §9, DEC-102, DEC-103).

05b §9 names five and each is here:

1. **every page opens** — every page in `PAGES` has a `<main>`, a menu link and a script section,
   and no page outside it has any of the three;
2. **headline numbers match the reports** — step-exact accuracy is recomputed from the rows the
   page draws and compared with `reports/m4_results.md`'s own figure, parsed out of the report;
3. **HTML in a log does not run** — a step whose text is a `<script>` tag reaches the browser as
   text, through the prototype's own `esc()`;
4. **the app cannot write to the database** — not "does not": the connection is read-only and
   SQLite refuses;
5. **unopened labels are never sent** — and, since DEC-103, never *written to disk* either, which
   is the stricter claim: a payload in memory dies with the process and a file does not.

Plus the reuse guarantee: `app.js`, `app.css` and `index.html` are regenerated and compared, and
`room.js` is byte-identical to the prototype's.

Tests needing the real database are skipped when it is absent, because `data/agentdoctor.db` is
git-ignored and a fresh clone does not have one.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from agentdoctor.dashboard import data as data_mod
from agentdoctor.paths import REPO_ROOT

STATIC = data_mod.STATIC_DIR
PROTOTYPE = REPO_ROOT / "data" / "exports" / "frontend_prototype"
DB = REPO_ROOT / "data" / "agentdoctor.db"

needs_db = pytest.mark.skipif(not DB.exists(), reason="data/agentdoctor.db is git-ignored")
needs_prototype = pytest.mark.skipif(
    not (PROTOTYPE / "index.html").exists(),
    reason="the prototype lives in the git-ignored data/exports/",
)


def generator():
    """The build script, imported by path so the test runs the same code the build does."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "build_dashboard_js", REPO_ROOT / "scripts" / "build_dashboard_js.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# ------------------------------------------------------------------ 1. every page opens


def test_every_built_page_has_a_main_a_link_and_nothing_else_does() -> None:
    """05b §5: never show an empty page — and never hide a built one behind a missing link.

    `PAGES` names the pages **sliced out of the prototype**. Upload is not one of them: the
    prototype has no Upload page at all, so its `<main>`, its link and its script are additions
    (DEC-106). It still has to satisfy the rule this test is about, which is why it is added to the
    expected set here rather than excused from it.
    """
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    mains = set(re.findall(r'<main id="(\w+)"', html))
    links = set(re.findall(r'<a href="#(\w+)"', html))
    built = (PROTOTYPE / "index.html").exists()
    pages = set(generator().PAGES) | {"upload"} if built else mains
    assert mains == links, f"shown without a link, or linked but not shown: {mains ^ links}"
    assert mains == pages, f"index.html and PAGES disagree: {mains ^ pages}"


def test_the_router_lands_on_a_page_that_exists() -> None:
    """An unknown hash must not send a part-built dashboard to a page it does not have."""
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "const HOME=Object.keys(PG).find(k=>$(k))" in js
    assert "page=(PG[h]&&$(h))?h:HOME;" in js
    # ...and the page router skips a page with no <main> rather than crashing on it.
    assert "Object.keys(PG).filter(k=>$(k)).forEach" in js


def test_the_search_offers_only_pages_that_exist() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "pg=Object.entries(PG).filter(([k])=>$(k))" in js


def test_the_page_fetches_its_data_rather_than_carrying_it() -> None:
    """DEC-103: Streamlit serves the JSON as a file, so nothing is inlined into the markup."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "__AGENTDOCTOR_DATA__" not in html
    assert '<script src="app.js"></script>' in html
    assert '<script src="room.js"></script>' in html
    assert '<link rel="stylesheet" href="app.css">' in html
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "['runs.json','desk.json','meta.json']" in js


def test_the_full_log_switch_exists_and_defaults_to_the_frozen_pipeline() -> None:
    """05b §5.3b and §5.3c. The default must be A4, the arm every paper number comes from."""
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert 'id="logsw"' in html
    assert 'data-v="filt" aria-pressed="true"' in html
    assert 'data-v="full" aria-pressed="false"' in html
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "let LOGMODE='filt';" in js


def test_the_flat_view_survives_a_browser_with_no_webgl() -> None:
    """05b §5.2: "Without WebGL the flat view (silk spheres) is used by itself."

    Asserted on the code, because a WebGL-less browser cannot be started from pytest: `room3d()`
    wraps `makeRoom` in `try`/`catch` and on failure never assigns `SC.ext`, so `Stage.frame`
    keeps drawing its own 2D agents instead of handing the frame to three.js.
    """
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    body = js[js.index("function room3d()") :]
    body = body[: body.index("\n")]
    assert "try{RM=window.makeRoom(" in body
    assert "catch" in body
    assert body.index("SC.ext=") < body.index("catch")


# --------------------------------------------------- 2. the numbers match the reports


@needs_db
def test_step_exact_accuracy_matches_the_m4_report() -> None:
    """05b §7: "Headline numbers come from the same functions as reports/m4_results.md."

    The denominator is **every run in the set**, so an abstention or an unusable label counts as
    not correct — which is what makes 66 of 184 come out at 35.9% and not at 36.5% over the 181
    scoreable ones. The flattering reading is the one this test exists to catch.
    """
    report = (REPO_ROOT / "reports" / "m4_results.md").read_text(encoding="utf-8")
    match = re.search(r"\|\s*B2b always-strong \(A4\)\s*\|\s*(\d+\.\d)\s", report)
    assert match, "could not find the always-strong row in reports/m4_results.md"
    expected = float(match.group(1))

    payload = data_mod.page_payload()
    assert payload["n_runs"] == 184
    assert payload["step_exact"] == pytest.approx(expected, abs=0.05), (
        f"the page says {payload['step_exact']}% and the report says {expected}%"
    )


@needs_db
def test_the_router_value_matches_the_frozen_policy_and_its_escalation_rate() -> None:
    import yaml

    frozen = yaml.safe_load((REPO_ROOT / "configs" / "frozen.yaml").read_text(encoding="utf-8"))
    tau = float(frozen["policy"]["thresholds"]["tau"])

    meta = data_mod.router_cache_meta()
    if not meta:
        pytest.skip("no router cache; run `uv run agentdoctor dashboard cache`")
    assert meta["tau"] == pytest.approx(tau)
    assert meta["freeze_id"] == frozen["policy"]["freeze_id"]

    values = data_mod.read_router_values("testA")
    assert len(values) == 184
    rate = sum(1 for p in values.values() if p < tau) / len(values)
    assert rate == pytest.approx(0.897, abs=0.01)


# --------------------------------------------------- 3. HTML in a log does not run


def _fixture_conn() -> sqlite3.Connection:
    """A tiny in-memory database with one run whose step text is an attack."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.executescript(
        """
        CREATE TABLE runs (run_id TEXT, source TEXT, subset TEXT, split TEXT,
                           task_question TEXT, n_steps INT, agents_json TEXT);
        CREATE TABLE steps (run_id TEXT, idx INT, agent TEXT, kind TEXT, content TEXT);
        CREATE TABLE labels (run_id TEXT, agent TEXT, step INT, step_valid INT, reason TEXT);
        CREATE TABLE predictions (run_id TEXT, system TEXT, seed INT, agent TEXT, step INT,
                                  confidence REAL, abstain INT, call_ids TEXT, cost_usd REAL);
        CREATE TABLE step_scores (run_id TEXT, idx INT, scorer_version TEXT, score REAL);
        CREATE TABLE llm_calls (call_id TEXT, run_id TEXT, arm TEXT, status TEXT,
                                input_tokens INT, output_tokens INT, thinking_tokens INT,
                                list_price_usd REAL, response_json TEXT, created_at TEXT);
        """
    )
    conn.execute(
        "INSERT INTO runs VALUES ('r1','who_when','Hand-Crafted','testA','Q?',2,'[\"A\",\"B\"]')"
    )
    conn.execute(
        "INSERT INTO steps VALUES ('r1',1,'A','agent',"
        "'<script>window.__pwned=1</script><img src=x onerror=alert(1)>')"
    )
    conn.execute("INSERT INTO steps VALUES ('r1',2,'B','agent','</script><script>bad()</script>')")
    conn.execute("INSERT INTO labels VALUES ('r1','B',2,1,'the reason')")
    conn.execute("INSERT INTO predictions VALUES ('r1','A4',0,'B',2,0.9,0,'[]',0.0)")
    conn.commit()
    return conn


def test_a_step_containing_html_survives_as_text_and_cannot_close_the_json() -> None:
    """05b §9: "HTML in an uploaded file does not run."

    Since DEC-103 the data is a JSON *file*, not a tag inside the markup, so there is no tag for a
    step to close — but the text still has to arrive intact and still has to be escaped on its way
    into the DOM. Both halves are checked: the JSON round-trips the attack unchanged, and the
    prototype's `esc()` is still what the step list and the tooltip use.
    """
    conn = _fixture_conn()
    detail = data_mod.run_detail(conn, "r1", "testA")
    text = json.dumps([detail], ensure_ascii=False)
    assert json.loads(text)[0]["s"][0][3].startswith("<script>")

    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "const esc=s=>String(s??'').replace(/[&<>\"']/g" in js
    assert "esc(s[3])" in js or "esc(z[3])" in js
    assert "esc(r.q" in js


# ------------------------------------------- 4. the app cannot write to the database


@needs_db
def test_the_connection_is_read_only_and_sqlite_enforces_it() -> None:
    with data_mod.open_read_only() as conn:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("UPDATE runs SET task_question = 'x' WHERE run_id = 'nope'")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("DELETE FROM predictions WHERE run_id = 'nope'")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE scratch (x INT)")


@needs_db
def test_opening_a_missing_database_refuses_rather_than_creating_one() -> None:
    with pytest.raises(data_mod.DashboardDataError, match="no database"):
        data_mod.open_read_only(REPO_ROOT / "data" / "there_is_no_such.db")


# ------------------------------------------- 5. unopened labels are never sent OR WRITTEN


def test_only_the_opened_sets_are_on_the_allowlist() -> None:
    assert set(data_mod.OPENED_SETS) == {"testA", "third_cal", "third_test"}
    for fitted_on in ("train", "val", "test", "routerfit", "promptdev"):
        assert fitted_on not in data_mod.OPENED_SETS


def test_an_unopened_set_sends_no_label_even_though_one_exists() -> None:
    conn = _fixture_conn()
    opened = data_mod.run_detail(conn, "r1", "testA")
    assert opened["t"] == 2 and opened["ta"] == "B" and opened["tr"] == "the reason"

    closed = data_mod.run_detail(conn, "r1", "train")
    assert closed["t"] is None and closed["ta"] is None and closed["tr"] is None
    assert closed["labels_open"] is False
    assert "the reason" not in json.dumps(closed)


def test_the_label_query_is_not_even_run_for_an_unopened_set() -> None:
    """Filtering the result would leave the labels loaded in this process. They are never read."""
    conn = _fixture_conn()
    assert data_mod._labels(conn, ["r1"], "train") == {}
    assert data_mod._labels(conn, ["r1"], "testA") != {}


def test_writing_a_closed_set_to_the_static_folder_is_refused(tmp_path: Path) -> None:
    """DEC-103's stricter guard: nothing from a closed set may reach a file on disk.

    This is not a duplicate of the payload guard. A payload dies with the process; a
    `static/runs.json` written once by a mistaken `--set` survives the mistake and sits in a folder
    a web server is pointed at. So the check is made again, on the values rather than the set name,
    and it refuses rather than warns.
    """
    runs = [{"id": "r1", "t": 2, "ta": "B", "tr": "the reason"}]
    with pytest.raises(data_mod.DashboardDataError, match="refusing to write"):
        data_mod._assert_no_closed_labels(runs, "train")
    # The same rows are fine for an opened set, and a closed set with no labels is fine too.
    data_mod._assert_no_closed_labels(runs, "testA")
    data_mod._assert_no_closed_labels([{"id": "r1", "t": None, "ta": None, "tr": None}], "train")


@needs_db
def test_the_files_actually_written_carry_no_closed_label(tmp_path: Path) -> None:
    """End to end: write the real files for a closed split and check the bytes on disk."""
    written = data_mod.write_static_data(set_name="val", static_dir=tmp_path)
    assert written["labels_open"] is False
    runs = json.loads((tmp_path / "runs.json").read_text(encoding="utf-8"))
    assert runs, "the val split should still produce rows, just no labels"
    assert all(r["t"] is None and r["ta"] is None and r["tr"] is None for r in runs)
    assert (tmp_path / "meta.json").exists()
    assert (tmp_path / "desk.json").exists()


# ------------------------------------------- Overview and Lab (05b §5.1, §5.6)


def test_the_overview_cards_are_the_reports_own_numbers() -> None:
    """05b §5.1: "The real page must use the real per-run results." Parsed, not copied."""
    from agentdoctor.dashboard import page_figures as pf

    sets = {entry["t"]: entry for entry in pf.overview_sets()}
    assert set(sets) == {"Planted errors", "Real errors", "New real errors"}

    planted = sets["Planted errors"]
    assert planted["n"] == 120
    assert planted["p"]["router"] == [30, 108, 90.0, 0.002216]
    assert planted["p"]["strong"] == [120, 95, 79.2, 0.005818]
    assert planted["rnd"] == 76.7

    real = sets["Real errors"]
    assert real["n"] == 184
    # 165 and not 166: the sweep's 89.7% rather than the results table's rounded 90%.
    assert real["p"]["router"] == [165, 62, 33.7, 0.006844]
    assert real["p"]["strong"] == [184, 66, 35.9, 0.006637]

    third = sets["New real errors"]
    assert third["n"] == 280
    assert third["p"]["router"][2:] == [33.9, 0.006651]
    assert third["p"]["cheap"][2:] == [21.4, 0.000896]
    assert third["rnd"] == 33.6


def test_the_lab_breakdown_sums_to_the_whole_test_set() -> None:
    """05b §5.6's five bars. The arithmetic is the check: anything missing shows up here.

    "Missed help" is a NOT-escalated category — the strong model would have fixed the run and was
    never called — so it belongs with the kept answers. Counting it as escalated gave 23 kept
    where the report's own rows give 28, and 28 is what 05b quotes.
    """
    from agentdoctor.dashboard import page_figures as pf

    bars = {entry["label"]: entry["n"] for entry in pf.worth_it()}
    assert bars["Kept the cheap answer"] == 28
    assert bars["It fixed the cheap answer"] == 50
    assert bars["Both models were wrong"] == 149
    assert bars["The cheap answer was already right"] == 38
    assert bars["It broke a right answer"] == 15
    assert sum(bars.values()) == 280
    # Each bar carries its own sentence, built from the count rather than written beside it.
    assert all("say" in entry and str(entry["n"]) in entry["say"] for entry in pf.worth_it()
               if entry["label"] != "Kept the cheap answer")


@needs_db
def test_the_scorer_top1_figure_is_recomputed_and_does_not_reproduce_05bs_number() -> None:
    """05b §5.6: "Its top suspect was the real mistake in 11 of 181 runs (recompute from the
    database)."

    Recomputed, and it is **10 of 181**, not 11. The denominator reproduces exactly; the numerator
    does not. Both `rank = 1` and the maximum score give 10, and `steps.idx`, `step_scores.idx`
    and `labels.step` are all 1-based and agree, so this is not an off-by-one on our side. The
    page prints what was counted, and the difference is reported rather than nudged.
    """
    from agentdoctor.dashboard import page_figures as pf

    with data_mod.open_read_only() as conn:
        counted = pf.scorer_top1(conn)
    assert counted["runs"] == 181
    assert counted["hits"] == 10


def test_the_lab_sentence_is_the_recomputed_one() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function fanLine()" in js
    # The figure must not be in any **drawable string**. It does appear in a comment, which quotes
    # 05b in order to say that the recomputation disagrees with it — and a test that forbade the
    # number everywhere would forbid explaining why it is not used. So comments are stripped first.
    code = re.sub(r"/\*.*?\*/", "", js, flags=re.DOTALL)
    assert "11 of 181" not in code, "05b's figure was quoted instead of recomputed"


def test_every_page_in_the_spec_is_built() -> None:
    """05b §5 names seven. Upload and Repair are explicitly "added when they work"."""
    module = generator()
    assert set(module.PAGES) == {
        "overview",
        "room",
        "runs",
        "diagnosis",
        "blame",
        "router",
        "lab",
    }


# ------------------------------------------- the Router page (05b §5.3d)


def test_the_router_figures_are_the_reports_own() -> None:
    """05b §5.3d: "All numbers are the stored ones in `reports/m4_exploratory.md`, sections (d)
    and (g), and a test compares them."

    They are parsed out of the report rather than copied into the page, so this compares what the
    page is handed with what the report says — row by row, both sets, all four series.
    """
    from agentdoctor.dashboard import router_figures as rf

    report = rf.REPORT_PATH.read_text(encoding="utf-8")
    built = {entry["set"]: entry for entry in rf.build()}
    assert set(built) == {"testA", "testB"}

    for set_name, entry in built.items():
        for index, tau in enumerate(rf.TAUS):
            # Section (d): accuracy, escalation rate and cost per run.
            row = re.search(
                rf"^\|\s*{tau:.2f}\s*(?:\*\*\(frozen\)\*\*)?\s*\|(.+)\|$",
                report,
                re.MULTILINE,
            )
            assert row, f"section (d) has no tau {tau:.2f} row"
            cells = [c.strip() for c in row.group(1).split("|")]
            offset = 0 if set_name == "testA" else 3
            assert entry["acc"][index] == float(cells[offset].rstrip("%"))
            assert entry["usd"][index] == float(cells[offset + 2].lstrip("$"))
            rate = float(cells[offset + 1].rstrip("%"))
            assert entry["cum"][index] == round(rate / 100 * entry["n"])

    # Section (g): the rate-matched random control, at the frozen point, on both sets.
    assert built["testA"]["rnd"][rf.FROZEN_INDEX] == 34.6
    assert built["testB"]["rnd"][rf.FROZEN_INDEX] == 76.7
    # ...and the frozen point really is tau = 0.80.
    assert rf.TAUS[rf.FROZEN_INDEX] == 0.80


def test_the_two_sets_do_not_borrow_each_others_control_rows() -> None:
    """A fixed-size window over section (g) read Test A's table and ran on into Test B's, and
    because the rows are keyed by tau the second silently overwrote the first. Pinned, because
    the wrong numbers looked entirely plausible."""
    from agentdoctor.dashboard import router_figures as rf

    built = {entry["set"]: entry for entry in rf.build()}
    assert built["testA"]["rnd"] != built["testB"]["rnd"]
    assert built["testA"]["rnd"][0] == 23.4  # Test A's cheap arm
    assert built["testB"]["rnd"][0] == 75.8  # Test B's


def test_any_gate_but_the_frozen_one_says_exploratory() -> None:
    """05b §5.3d, word for word."""
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "The setting we fixed before the test. This is the real result." in js
    assert "Exploratory: not the setting we tested." in js
    # The frozen index is 8 of 0..10, i.e. tau = 0.80.
    assert "gt===8?'The setting we fixed before the test." in js


def test_the_page_is_handed_the_report_figures_not_the_prototypes() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function gtFromMeta()" in js
    assert "GT=META.gt" in js


# ------------------------------------------- the Blame page (05b §5.3c)


@needs_db
def test_the_blame_counts_are_recomputed_for_both_arms() -> None:
    """05b §5.3c: "The real page uses A4 and has the 'Full log' switch. Recompute every number:
    with A2, WebSurfer made 33 of the 184 mistakes and was blamed for 3 of those, and the
    Orchestrator got the blame for 28."

    The spec's three figures are the A2 ones and this reproduces them from the database. It also
    pins A4's, which are different — 1 and 30 — which is the whole reason the sentence on the page
    had to stop being a constant.
    """

    def counts(arm: str) -> tuple[int, int, int]:
        with data_mod.open_read_only() as conn:
            ids = [row.run_id for row in data_mod.list_runs(conn, "testA")]
            labels = data_mod._labels(conn, ids, "testA")
            preds = data_mod._predictions(conn, ids, arm)
        made = blamed = orchestrator = 0
        for run_id in ids:
            label, pred = labels.get(run_id), preds.get(run_id)
            if not label or (label["agent"] or "").replace("_", " ") != "WebSurfer":
                continue
            made += 1
            if pred is None or pred["abstain"]:
                continue
            named = (pred["agent"] or "").replace("_", " ")
            blamed += named == "WebSurfer"
            orchestrator += named == "Orchestrator"
        return made, blamed, orchestrator

    assert counts("A2") == (33, 3, 28), "05b §5.3c's own figures for the full-log arm"
    assert counts("A4") == (33, 1, 30), "and the frozen pipeline's, which differ"


def test_the_blame_sentence_is_counted_rather_than_written_down() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function webSurferLine()" in js
    assert "blamed the Orchestrator for 28" not in js, (
        "the A2 count was hard-coded into a page that opens on A4"
    )
    # The switch must empty the Blame cache, or the threads keep the other arm's shape.
    assert "if(typeof BT!=='undefined')BT=[]" in js


# ------------------------------------------- the ResearchDesk source (05b §5.2)


def _desk_conn() -> sqlite3.Connection:
    """Two ResearchDesk sittings of one question, one before the search fix and one after."""
    conn = sqlite3.connect(":memory:")
    conn.row_factory = sqlite3.Row
    conn.execute(
        "CREATE TABLE llm_calls (run_id TEXT, purpose TEXT, status TEXT, created_at TEXT,"
        " response_json TEXT, input_tokens INT, output_tokens INT, list_price_usd REAL)"
    )
    rows = [
        # 24 Dec: answered from memory, never asked for a paragraph.
        ("rd-q1-0", "2026-12-24T10:00:00Z", "1. Who directed it?"),
        ("rd-q1-0", "2026-12-24T10:00:01Z", "FOUND: It was directed by someone."),
        ("rd-q1-0", "2026-12-24T10:00:02Z", "ANSWER: Someone"),
        # 25 Dec: read a paragraph first.
        ("rd-q1-0", "2026-12-25T10:00:00Z", "1. Who directed it?"),
        ("rd-q1-0", "2026-12-25T10:00:01Z", "READ: The Film"),
        ("rd-q1-0", "2026-12-25T10:00:02Z", "FOUND: [The Film] Directed by Ada Lovelace."),
        ("rd-q1-0", "2026-12-25T10:00:03Z", "ANSWER: Ada Lovelace"),
    ]
    for run_id, when, text in rows:
        conn.execute(
            "INSERT INTO llm_calls VALUES (?,'researchdesk','ok',?,?,10,10,0.0001)",
            (run_id, when, text),
        )
    conn.commit()
    return conn


def test_the_room_reads_the_agent_from_fixed_text_rules_not_from_a_model() -> None:
    """05b §5.2: "Actions come from fixed text rules, never from a model." """
    from agentdoctor.dashboard import researchdesk_source as rd

    entries, gaps = rd.build(_desk_conn())
    assert len(entries) == 1
    steps = entries[0]["s"]
    assert [s["a"] for s in steps] == [
        "Planner",
        "Researcher",
        "Researcher",
        "Verifier-Writer",
    ]
    assert [s["k"] for s in steps] == ["say", "ask", "say", "say"]
    # The latest sitting is the one shown, so the room shows the app as it now stands.
    assert entries[0]["day"] == "2026-12-25"
    assert entries[0]["a"] == "Ada Lovelace"


def test_what_the_ledger_never_held_is_named_and_never_invented() -> None:
    """05b §7: "Missing data is named." The question, the corpus and the gold answer are not
    in `llm_calls`, so they come back empty with a sentence each — not filled in from elsewhere."""
    from agentdoctor.dashboard import researchdesk_source as rd

    entries, gaps = rd.build(_desk_conn())
    assert entries[0]["p"] == []
    assert entries[0]["c"] is None
    assert "not stored" in entries[0]["q"]
    assert any("question" in g for g in gaps)
    assert any("paragraph" in g for g in gaps)
    assert any("correct answer" in g for g in gaps)


def test_the_before_and_after_counts_are_counted_not_carried() -> None:
    """The room's ring was two hard-coded ratios; both are now counted from the ledger."""
    from agentdoctor.dashboard import researchdesk_source as rd

    counts = rd.search_rate(_desk_conn())
    assert counts["before"] == {"searched": 0, "total": 1}
    assert counts["after"] == {"searched": 1, "total": 1}
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "const fxFromMeta=()=>{const DS=META&&META.desk_search;" in js
    assert "41/120" not in js and "174/178" not in js


def test_an_empty_desk_hides_the_source_rather_than_offering_it() -> None:
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "function deskReady()" in js
    assert "if(Array.isArray(DESK)&&DESK.length)src='desk'" in js
    assert "function shelf(d)" in js


@needs_db
def test_the_real_ledger_rebuilds_ten_questions_with_real_steps() -> None:
    from agentdoctor.dashboard import researchdesk_source as rd

    with data_mod.open_read_only() as conn:
        entries, gaps = rd.build(conn)
    assert len(entries) == rd.N_QUESTIONS
    assert gaps
    assert all(entry["s"] for entry in entries)
    assert all(entry["p"] == [] and entry["c"] is None for entry in entries)
    # Every step's text came out of the ledger, so none of them is a placeholder.
    assert all(step["t"].strip() for entry in entries for step in entry["s"])


# ------------------------------------------- reuse: the page really is the prototype's


@needs_prototype
def test_the_generated_files_are_exactly_what_the_generator_produces() -> None:
    """"Reuse the prototype's code" is only checkable if the derivation is re-runnable."""
    module = generator()
    for name, build in (
        ("index.html", module.build_html),
        ("app.js", module.build_js),
        ("app.css", module.build_css),
    ):
        assert build() == (STATIC / name).read_text(encoding="utf-8"), (
            f"static/{name} is out of date; run "
            "`uv run python scripts/build_dashboard_js.py`"
        )


@needs_prototype
def test_the_prototype_sections_are_cut_by_name_not_by_line_number() -> None:
    """The sixth-version prototype moved every line range the first build used."""
    module = generator()
    assert all(isinstance(name, str) for name, _page, _why in module.SECTIONS)
    text = (PROTOTYPE / "index.html").read_text(encoding="utf-8")
    script = text[
        text.rindex(module.SCRIPT_START) + len(module.SCRIPT_START) : text.rindex(module.SCRIPT_END)
    ].strip("\n")
    body = script[1:].rstrip()[:-1] if script.startswith("{") else script
    assert [n for n, _c in module.split_sections(body)] == [
        n for n, _p, _w in module.SECTIONS
    ]


@needs_prototype
def test_room_js_is_copied_byte_for_byte() -> None:
    """05b §3: "Copy the bundle." A reformatted three.js bundle is not the same artefact."""
    import hashlib

    for name in ("room.js", "room.src.js"):
        ours = hashlib.sha256((STATIC / name).read_bytes()).hexdigest()
        theirs = hashlib.sha256((PROTOTYPE / name).read_bytes()).hexdigest()
        assert ours == theirs, name


def test_the_three_js_licence_travels_with_the_bundle() -> None:
    licence = (STATIC / "LICENSE-three.txt").read_text(encoding="utf-8")
    assert "MIT" in licence
    assert "three.js" in licence.lower()
    assert (STATIC / "fonts" / "OFL-hanken.txt").exists()


def test_the_page_reaches_nothing_but_its_own_three_json_files() -> None:
    """A dashboard that fetched anything else would be one that could send a run somewhere."""
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    fetches = re.findall(r"fetch\(([^)]*)\)", js)
    assert fetches == ["f"], fetches  # the one loop over the three file names
    assert "XMLHttpRequest" not in js
    html = (STATIC / "index.html").read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html


def test_nothing_in_the_dashboard_can_make_a_paid_call() -> None:
    """DEC-100 and DEC-103: the dashboard reads; it never calls a provider."""
    for path in sorted(Path(data_mod.__file__).parent.glob("*.py")):
        source = path.read_text(encoding="utf-8")
        for forbidden in ("LlmClient", "anthropic_client", "GroqProvider", "complete("):
            assert forbidden not in source, f"{path.name} references {forbidden}"


def test_streamlit_is_pinned_and_optional() -> None:
    """05b §3 asks for the version to be pinned in an optional `dashboard` group."""
    pyproject = (REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert re.search(r'dashboard = \[\s*"streamlit==\d+\.\d+\.\d+"', pyproject)
    assert "streamlit" not in pyproject.split("[dependency-groups]")[0]


def test_the_host_config_serves_statically_and_binds_to_localhost() -> None:
    """DEC-103, and the LAN URL Streamlit printed on 27 Dec is what `address` stops."""
    config = (REPO_ROOT / ".streamlit" / "config.toml").read_text(encoding="utf-8")
    assert "enableStaticServing = true" in config
    assert 'address = "127.0.0.1"' in config
