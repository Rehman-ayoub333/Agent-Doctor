"""The dashboard's five required tests (05b §9) plus the reuse guarantee (DEC-102).

05b §9 names them, and each is here:

1. **every page opens** — both `<main>` elements are present and routable, and the page renders;
2. **headline numbers match the reports** — step-exact accuracy is recomputed from the rows the
   page draws and compared with `reports/m4_results.md`'s own figure;
3. **HTML in a log does not run** — a step whose text is a `<script>` tag reaches the browser as
   text, and the payload cannot close its own `<script>` tag;
4. **the app cannot write to the database** — not "does not": the connection is read-only and
   SQLite refuses;
5. **unopened labels are never sent** — an allowlist, tested from both directions.

Plus the one 05b asks for implicitly by saying "reuse its code": `app.js` really is the prototype's
code, checked by regenerating it; and `room.js` is byte-identical to the prototype's, with its
licence beside it.

The tests that need the real database are skipped when it is absent, because `data/agentdoctor.db`
is git-ignored and a fresh clone does not have one.
"""

from __future__ import annotations

import json
import re
import sqlite3
from pathlib import Path

import pytest

from agentdoctor.dashboard import data as data_mod
from agentdoctor.dashboard import page as page_mod
from agentdoctor.paths import REPO_ROOT

WEB = data_mod.WEB_DIR
PROTOTYPE = REPO_ROOT / "data" / "exports" / "frontend_prototype"
DB = REPO_ROOT / "data" / "agentdoctor.db"

needs_db = pytest.mark.skipif(not DB.exists(), reason="data/agentdoctor.db is git-ignored")
needs_prototype = pytest.mark.skipif(
    not (PROTOTYPE / "index.html").exists(),
    reason="the prototype lives in the git-ignored data/exports/",
)


# ------------------------------------------------------------------ 1. every page opens


def test_both_finished_pages_are_in_the_markup() -> None:
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert 'id="diagnosis"' in html
    assert 'id="room"' in html


def test_the_sidebar_lists_only_finished_pages() -> None:
    """05b §5: "never show an empty page". Overview, Runs, Lab, Upload and Repair are not built."""
    html = (WEB / "index.html").read_text(encoding="utf-8")
    links = set(re.findall(r'<a href="#(\w+)"', html))
    assert links == {"room", "diagnosis"}, links


def test_the_router_only_knows_the_pages_that_exist() -> None:
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "const PG=['diagnosis','room']" in js
    for gone in ("'overview'", "'runs'", "'lab'"):
        assert f"PG.includes({gone}" not in js


@needs_db
def test_the_page_renders_with_real_data() -> None:
    payload = data_mod.page_payload(limit=3)
    html = page_mod.render(payload)
    assert page_mod.PLACEHOLDER not in html
    assert '<main id="diagnosis"' in html
    assert '<main id="room"' in html
    assert payload["runs"][0]["id"] in html


@needs_db
def test_the_inlined_page_carries_its_own_styles_script_and_font() -> None:
    """The Streamlit host cannot fetch sibling files, so the inlined page must be self-contained."""
    html = page_mod.render_inline(data_mod.page_payload(limit=2))
    assert '<link rel="stylesheet"' not in html
    assert '<script src="room.js">' not in html
    assert '<script src="app.js">' not in html
    assert "data:font/woff2;base64," in html
    assert "makeRoom" in html  # room.js really is in there


def test_the_flat_view_survives_a_browser_with_no_webgl() -> None:
    """05b §5.2: "Without WebGL the flat view (silk spheres) is used by itself."

    The mechanism, which is the prototype's and is kept: `room3d()` wraps `makeRoom` in a
    `try`/`catch`; on failure it sets `RM = 0`, hides the view buttons, and **never assigns
    `SC.ext`** — so `Stage.frame` falls through to its own 2D drawing instead of handing the frame
    to three.js. Asserted on the code because a WebGL-less browser cannot be started from pytest.
    """
    js = (WEB / "app.js").read_text(encoding="utf-8")
    body = js[js.index("function room3d()") :]
    body = body[: body.index("\n")]
    assert "try{RM=window.makeRoom(" in body
    assert "catch(e){RM=0" in body
    assert "$('views').hidden=true" in body
    # `SC.ext` is set only inside the try, so a failure leaves the 2D path in place.
    assert body.index("SC.ext=") < body.index("catch(e){RM=0")


# --------------------------------------------------- 2. the numbers match the reports


@needs_db
def test_step_exact_accuracy_matches_the_m4_report() -> None:
    """05b §7: "Headline numbers come from the same functions as reports/m4_results.md. A test
    fails if they differ."

    The report's always-strong row for Test A is the figure the Diagnosis page's run list is a
    view of: every run, with the strong arm's answer scored against the label. The denominator is
    **every run in the set**, so an abstention or an unusable label counts as not correct — which
    is what makes 66 of 184 come out at 35.9% and not at 36.5% over the 181 scoreable ones.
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
    """The router value is the frozen policy's, not a re-derivation: τ and the rate must agree."""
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
    # reports/m4_results.md reports 90% escalation on Test A; the stored values must reproduce it.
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
    conn.execute(
        "INSERT INTO predictions VALUES ('r1','A4',0,'B',2,0.9,0,'[]',0.0)"
    )
    conn.commit()
    return conn


def test_html_in_a_step_is_escaped_before_it_reaches_the_dom() -> None:
    """05b §9 and §5.4: "HTML in an uploaded file does not run."

    Two halves, and both matter. **In the page**: every string the prototype writes into
    `innerHTML` goes through its `esc()`, which replaces `& < > " '`. **In the payload**: a step
    whose text contains `</script>` must not be able to end the JSON tag it is carried in, so
    `payload_script` escapes `<`, `>` and `&` as `\\u003c`-style JSON escapes.
    """
    conn = _fixture_conn()
    detail = data_mod.run_detail(conn, "r1", "testA")
    payload = {"runs": [detail]}
    script = page_mod.payload_script(payload)

    assert "<" not in script and ">" not in script
    assert "</script>" not in script
    assert "\\u003c" in script
    # The text is still there, intact, just escaped — the page shows it, it does not run it.
    assert "window.__pwned=1" in script
    assert json.loads(script)["runs"][0]["s"][0][3].startswith("<script>")


def test_the_rendered_page_cannot_be_broken_out_of_by_a_step() -> None:
    conn = _fixture_conn()
    detail = data_mod.run_detail(conn, "r1", "testA")
    html = page_mod.render({"runs": [detail], "set": "testA"})
    opening = html.index('<script id="agentdoctor-data"')
    closing = html.index("</script>", opening)
    block = html[opening:closing]
    assert "window.__pwned" in block  # the attack text is inside the data block...
    assert "<script>" not in block[len('<script id="agentdoctor-data" type="application/json">') :]


def test_the_prototype_escape_helper_is_still_in_the_page() -> None:
    """If `esc` ever went, every assertion above about the DOM would be about nothing."""
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "const esc=s=>String(s??'').replace(/[&<>\"']/g" in js
    # ...and it is what the step list and the tooltip actually use.
    assert "esc(s[3])" in js
    assert "esc(r.q" in js


# ------------------------------------------- 4. the app cannot write to the database


@needs_db
def test_the_connection_is_read_only_and_sqlite_enforces_it() -> None:
    """Not "the code does not write" — SQLite refuses, so a future careless query cannot."""
    with data_mod.open_read_only() as conn:
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("UPDATE runs SET task_question = 'x' WHERE run_id = 'nope'")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("DELETE FROM predictions WHERE run_id = 'nope'")
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            conn.execute("CREATE TABLE scratch (x INT)")


@needs_db
def test_opening_a_missing_database_refuses_rather_than_creating_one() -> None:
    """`sqlite3.connect` happily creates an empty file; `mode=ro` plus this check does not."""
    with pytest.raises(data_mod.DashboardDataError, match="no database"):
        data_mod.open_read_only(REPO_ROOT / "data" / "there_is_no_such.db")


# ------------------------------------------- 5. unopened labels are never sent


def test_only_the_opened_sets_are_on_the_allowlist() -> None:
    assert set(data_mod.OPENED_SETS) == {"testA", "third_cal", "third_test"}
    for fitted_on in ("train", "val", "test", "routerfit", "promptdev"):
        assert fitted_on not in data_mod.OPENED_SETS


def test_an_unopened_set_sends_no_label_even_though_one_exists() -> None:
    """The label is in the database and must still not reach the payload."""
    conn = _fixture_conn()
    conn.execute("UPDATE runs SET split = 'train' WHERE run_id = 'r1'")

    opened = data_mod.run_detail(conn, "r1", "testA")
    assert opened["t"] == 2 and opened["ta"] == "B" and opened["tr"] == "the reason"

    closed = data_mod.run_detail(conn, "r1", "train")
    assert closed["t"] is None
    assert closed["ta"] is None
    assert closed["tr"] is None
    assert closed["labels_open"] is False
    # And nothing else smuggles it: the whole payload must not contain the reason text.
    assert "the reason" not in json.dumps(closed)


def test_the_label_query_is_not_even_run_for_an_unopened_set() -> None:
    """Filtering the result would leave the labels loaded in this process. They are never read."""
    conn = _fixture_conn()
    assert data_mod._labels(conn, ["r1"], "train") == {}
    assert data_mod._labels(conn, ["r1"], "testA") != {}


def test_the_run_list_withholds_labels_for_an_unopened_set() -> None:
    conn = _fixture_conn()
    conn.execute("UPDATE runs SET split = 'val' WHERE run_id = 'r1'")
    conn.commit()
    # `list_runs` reads a split file, so it is exercised through the lower-level call it makes.
    rows = data_mod._labels(conn, ["r1"], "val")
    assert rows == {}


# ------------------------------------------- reuse: app.js and room.js are the prototype's


@needs_prototype
def test_app_js_is_exactly_what_the_generator_produces() -> None:
    """"Reuse the prototype's code" is only checkable if the derivation is re-runnable."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "build_dashboard_js", REPO_ROOT / "scripts" / "build_dashboard_js.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.build() == (WEB / "app.js").read_text(encoding="utf-8"), (
        "web/app.js is out of date; run `uv run python scripts/build_dashboard_js.py`"
    )


@needs_prototype
def test_room_js_is_copied_byte_for_byte() -> None:
    """05b §3: "Copy the bundle." A reformatted three.js bundle is not the same artefact."""
    import hashlib

    ours = hashlib.sha256((WEB / "room.js").read_bytes()).hexdigest()
    theirs = hashlib.sha256((PROTOTYPE / "room.js").read_bytes()).hexdigest()
    assert ours == theirs


def test_the_three_js_licence_travels_with_the_bundle() -> None:
    """05b §3 requires the licence file beside it; MIT requires the notice to be kept."""
    licence = (WEB / "LICENSE-three.txt").read_text(encoding="utf-8")
    assert "MIT" in licence
    assert "three.js" in licence.lower()
    assert (WEB / "fonts" / "OFL-hanken.txt").exists()


def test_the_page_never_reaches_the_network() -> None:
    """A dashboard that fetched anything would be a dashboard that could send a run somewhere."""
    js = (WEB / "app.js").read_text(encoding="utf-8")
    assert "fetch(" not in js
    assert "XMLHttpRequest" not in js
    assert "window.AGENTDOCTOR_DATA" in js
    html = (WEB / "index.html").read_text(encoding="utf-8")
    assert "http://" not in html and "https://" not in html


def test_nothing_in_the_dashboard_can_make_a_paid_call() -> None:
    """DEC-100 and DEC-102: the dashboard reads; it never calls a provider."""
    for name in ("data.py", "page.py", "app.py", "serve.py", "router_cache.py"):
        source = (Path(data_mod.__file__).parent / name).read_text(encoding="utf-8")
        for forbidden in ("LlmClient", "anthropic_client", "GroqProvider", "complete("):
            assert forbidden not in source, f"{name} references {forbidden}"
