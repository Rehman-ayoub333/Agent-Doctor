"""Read-only queries behind the dashboard (05b §7, DEC-102).

Three rules this module exists to enforce, each of which is a test:

1. **The connection is opened read-only**, with SQLite's `mode=ro` URI. Not "we do not write" —
   *cannot* write: any `INSERT`/`UPDATE`/`DELETE`/`CREATE` raises `sqlite3.OperationalError`
   ("attempt to write a readonly database") before it reaches a page.
2. **A dataset that has not been opened never sends its labels to the browser, not even hidden.**
   `OPENED_SETS` is an allowlist, not a denylist: a split that is not named there has
   `t`, `ta` and `tr` set to `None`, whatever the `labels` table holds. DEC-060 was breached once
   by a query scoped wider than its writer intended, and an allowlist is the shape of guard that
   survives the next wide query.
3. **The payload carries only what the page draws.** One run at a time for the detail view, and a
   short row per run for the list — not the whole trace of 184 runs.

The payload keys are deliberately the **same short keys the prototype in
`data/exports/frontend_prototype/` already reads** (`id`, `q`, `t`, `p`, `s`, …), so the prototype's
JavaScript works against real data unchanged rather than being rewritten around a nicer schema.
`docs/05b_frontend_spec.md` says to reuse the prototype's code, and reusing it means keeping its
data contract.
"""

from __future__ import annotations

import json
import sqlite3
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agentdoctor.logging_setup import get_logger
from agentdoctor.paths import REPO_ROOT

log = get_logger("dashboard.data")

#: Splits whose true labels may be shown. Opened under DEC-084 (Who&When, 23 Dec 2026) and
#: DEC-099 (the third dataset's 280 held-out runs, 25 Dec 2026, after all six preconditions
#: passed). `train`, `val` and the unsampled remainder of `test` are NOT here and never will be
#: for this page: they are the splits the scorer and the policy were fitted on, and a dashboard
#: that shows their labels invites exactly the comparison the pre-specification forbids.
OPENED_SETS: frozenset[str] = frozenset({"testA", "third_cal", "third_test"})

#: The frozen pipeline (DEC-078's arm codes). A3 is the cheap arm and A4 the strong one, both on
#: the **filtered** view the frozen prompt uses. A1 and A2 are the same two models on the **full
#: log**, and 05b §7 allows them only behind the "Full log" switch — so they travel in their own
#: `full` block rather than being mixed into the headline keys, and a page that never touches the
#: switch cannot accidentally quote a full-log number as the frozen pipeline's.
CHEAP_ARM = "A3"
STRONG_ARM = "A4"
CHEAP_FULL_ARM = "A1"
STRONG_FULL_ARM = "A2"

#: How much of a step's text the page shows. The prototype truncates at 260 characters and marks
#: the cut with an ellipsis; keeping the same number keeps the screenshots comparable.
STEP_TEXT_CHARS = 260

#: Which run list each page opens on. Test A is Who&When's 184 natural failures — the set the
#: prototype shows, and the one whose labels have been open since DEC-084.
DEFAULT_SET = "testA"

#: **The folder must be called `static` and must sit beside `app.py`** — that is Streamlit's own
#: rule for `server.enableStaticServing`, not a preference, and it is why 05b §3's suggested
#: layout says `web/` while the host paragraph it was tested against says `static/`. The tested
#: one wins (DEC-103).
STATIC_DIR = Path(__file__).resolve().parent / "static"

#: What `app.py` writes into `static/` for the page to fetch. **Both are git-ignored**: they are a
#: derived view of a git-ignored database, and they carry run text whose licences (05b §9) forbid
#: publishing it.
RUNS_JSON = STATIC_DIR / "runs.json"
DESK_JSON = STATIC_DIR / "desk.json"

ROUTER_CACHE_PATH = REPO_ROOT / "data" / "cache" / "dashboard_router.json"


class DashboardDataError(RuntimeError):
    """Raised when the page cannot be built, rather than drawing an empty chart."""


def open_read_only(db_path: Path | None = None) -> sqlite3.Connection:
    """A connection that **cannot** write, whatever a later caller tries.

    `mode=ro` is enforced by SQLite itself, so this is not a convention the next person has to
    remember. `immutable=1` is deliberately NOT used: it would also promise the file never changes
    under us, which is false — `agentdoctor` writes to this database from other commands.
    """
    path = Path(db_path) if db_path else REPO_ROOT / "data" / "agentdoctor.db"
    if not path.exists():
        raise DashboardDataError(
            f"no database at {path}. Run `uv run agentdoctor data build` first; the dashboard "
            "never creates one, because creating it would mean opening it for writing."
        )
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


# --------------------------------------------------------------------------- the router value


def read_router_values(set_name: str) -> dict[str, float]:
    """`p̂` per run for `set_name`, from the cache built by `agentdoctor dashboard cache`.

    **Why a cache and not a live computation.** The frozen policy's probability comes from
    `eval.m4.load_set` plus `eval.m4.load_frozen_policy` — the same code path that produced the
    paper's numbers, never a re-implementation (05b §7). That path refits the scorer's feature
    builder on the train split and re-runs the frozen booster, which takes **198 seconds** for Test
    A on this laptop, measured. A page that opens in under 3 seconds (05b §9) cannot do that on
    every load, and a JavaScript re-implementation of the policy is forbidden. So it is computed
    once by a $0 command and read from disk here.

    Returns `{}` when no cache exists. The page then **names the gap** rather than hiding it —
    05b §7's "Missing data is named".
    """
    if not ROUTER_CACHE_PATH.exists():
        return {}
    try:
        blob = json.loads(ROUTER_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:  # pragma: no cover - corrupt cache
        log.warning("router cache unreadable: %s", exc)
        return {}
    sets = blob.get("sets") or {}
    entry = sets.get(set_name) or {}
    return {str(k): float(v) for k, v in (entry.get("p_hat") or {}).items()}


def router_cache_meta() -> dict[str, Any]:
    """`tau`, the policy id and when the cache was built, for the page's own provenance line."""
    if not ROUTER_CACHE_PATH.exists():
        return {}
    try:
        blob = json.loads(ROUTER_CACHE_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):  # pragma: no cover - corrupt cache
        return {}
    return {k: v for k, v in blob.items() if k != "sets"}


# --------------------------------------------------------------------------- runs


@dataclass(frozen=True)
class RunRow:
    """One row of the run list. Carries no step text and no label unless the set is open."""

    run_id: str
    question: str
    n_steps: int
    agents: tuple[str, ...]
    predicted_step: int | None
    predicted_agent: str | None
    true_step: int | None
    confidence: float | None
    hit: bool | None


def _split_ids(set_name: str) -> list[str]:
    from agentdoctor.data.splits import read_split

    try:
        return read_split(set_name)
    except FileNotFoundError as exc:
        raise DashboardDataError(
            f"no split file for {set_name!r}; `data/splits/{set_name}.txt` is missing"
        ) from exc


def _labels(conn: sqlite3.Connection, run_ids: list[str], set_name: str) -> dict[str, sqlite3.Row]:
    """Labels, or nothing at all when the set has not been opened.

    The `if` is before the query on purpose. Filtering the result would leave a code path where
    the labels were loaded into this process and one careless `return` away from a browser.
    """
    if set_name not in OPENED_SETS or not run_ids:
        return {}
    marks = ",".join("?" * len(run_ids))
    rows = conn.execute(
        f"SELECT run_id, agent, step, step_valid, reason FROM labels "  # noqa: S608
        f"WHERE run_id IN ({marks})",
        run_ids,
    ).fetchall()
    return {str(row["run_id"]): row for row in rows}


def _predictions(
    conn: sqlite3.Connection, run_ids: list[str], system: str
) -> dict[str, sqlite3.Row]:
    if not run_ids:
        return {}
    marks = ",".join("?" * len(run_ids))
    rows = conn.execute(
        f"SELECT run_id, agent, step, confidence, abstain, cost_usd, call_ids "  # noqa: S608
        f"FROM predictions WHERE system = ? AND COALESCE(seed, 0) = 0 "
        f"AND run_id IN ({marks})",
        (system, *run_ids),
    ).fetchall()
    return {str(row["run_id"]): row for row in rows}


def list_runs(
    conn: sqlite3.Connection, set_name: str = DEFAULT_SET, *, arm: str = STRONG_ARM
) -> list[RunRow]:
    """The run list for the Diagnosis page's left column."""
    ids = _split_ids(set_name)
    if not ids:
        raise DashboardDataError(f"split {set_name!r} is empty")
    marks = ",".join("?" * len(ids))
    runs = {
        str(row["run_id"]): row
        for row in conn.execute(
            f"SELECT run_id, task_question, n_steps, agents_json FROM runs "  # noqa: S608
            f"WHERE run_id IN ({marks})",
            ids,
        )
    }
    preds = _predictions(conn, ids, arm)
    labels = _labels(conn, ids, set_name)

    out: list[RunRow] = []
    for run_id in ids:
        run = runs.get(run_id)
        if run is None:
            continue
        pred = preds.get(run_id)
        label = labels.get(run_id)
        true_step = None
        if label is not None and label["step_valid"] and label["step"] is not None:
            true_step = int(label["step"])
        predicted_step = (
            None if pred is None or pred["abstain"] or pred["step"] is None else int(pred["step"])
        )
        try:
            agents = tuple(json.loads(run["agents_json"] or "[]"))
        except json.JSONDecodeError:  # pragma: no cover - defensive
            agents = ()
        out.append(
            RunRow(
                run_id=run_id,
                question=str(run["task_question"] or ""),
                n_steps=int(run["n_steps"] or 0),
                agents=tuple(str(a) for a in agents),
                predicted_step=predicted_step,
                predicted_agent=None if pred is None else pred["agent"],
                true_step=true_step,
                confidence=None if pred is None else pred["confidence"],
                hit=(
                    None
                    if true_step is None or predicted_step is None
                    else predicted_step == true_step
                ),
            )
        )
    return out


def run_detail(
    conn: sqlite3.Connection,
    run_id: str,
    set_name: str = DEFAULT_SET,
    *,
    arm: str = STRONG_ARM,
    scorer_version: str = "v1",
) -> dict[str, Any]:
    """One run, in the prototype's own key names.

    `s` is `[agent, raw text length, suspicion 0..1, truncated text]` per step, which is exactly
    what the prototype's `geo()`, `Stage` and step list already consume.
    """
    run = conn.execute(
        "SELECT run_id, task_question, n_steps, agents_json, source, subset, split "
        "FROM runs WHERE run_id = ?",
        (run_id,),
    ).fetchone()
    if run is None:
        raise DashboardDataError(f"no run {run_id!r} in the database")

    steps = conn.execute(
        "SELECT idx, agent, kind, content FROM steps WHERE run_id = ? ORDER BY idx", (run_id,)
    ).fetchall()
    if not steps:
        raise DashboardDataError(f"run {run_id!r} has no steps stored")

    scores = {
        int(row["idx"]): row["score"]
        for row in conn.execute(
            "SELECT idx, score FROM step_scores WHERE run_id = ? AND scorer_version = ?",
            (run_id, scorer_version),
        )
    }
    pred = _predictions(conn, [run_id], arm).get(run_id)
    cheap = _predictions(conn, [run_id], CHEAP_ARM).get(run_id)
    label = _labels(conn, [run_id], set_name).get(run_id)

    answer = _answer_call(conn, run_id, arm)
    cheap_answer = _answer_call(conn, run_id, CHEAP_ARM)
    tokens_in, tokens_out, usd = _call_totals(answer)
    _, _, cheap_usd = _call_totals(cheap_answer)

    payload: dict[str, Any] = {
        "id": run_id,
        "q": str(run["task_question"] or ""),
        # A label, or None. `None` is the same value an unopened set produces, which is the point:
        # the page cannot tell "not opened" from "no label" and therefore cannot leak the
        # difference either.
        "t": None,
        "ta": None,
        "tr": None,
        "p": None if pred is None or pred["abstain"] else pred["step"],
        "pa": None if pred is None else pred["agent"],
        "c": None if pred is None else pred["confidence"],
        "ti": tokens_in,
        "to": tokens_out,
        "usd": usd,
        "ex": _reason_text(answer),
        "cheap_step": None if cheap is None or cheap["abstain"] else cheap["step"],
        "cheap_usd": cheap_usd or None,
        "s": [
            [
                str(row["agent"] or ""),
                len(str(row["content"] or "")),
                _suspicion(scores.get(int(row["idx"]))),
                str(row["content"] or "")[:STEP_TEXT_CHARS],
            ]
            for row in steps
        ],
        "set": set_name,
        "labels_open": set_name in OPENED_SETS,
    }
    if label is not None:
        if label["step_valid"] and label["step"] is not None:
            payload["t"] = int(label["step"])
        payload["ta"] = label["agent"]
        payload["tr"] = label["reason"]

    # The "Full log" switch (05b §5.3b and §5.3c). The five keys the page draws from are carried
    # TWICE — once as A4/A3 on the filtered view, which is the frozen pipeline, and once as A2/A1
    # on the full log — and the switch swaps one block in for the other. Keeping both as named
    # blocks rather than mixing them means a page that never touches the switch cannot quote a
    # full-log number as the frozen pipeline's, and the Blame page can say which arm it is showing.
    payload["filt"] = {k: payload[k] for k in ("p", "pa", "c", "ex", "usd")}
    payload["full"] = _arm_block(conn, run_id, STRONG_FULL_ARM)
    payload["cheap_full_step"] = _arm_block(conn, run_id, CHEAP_FULL_ARM)["p"]
    return payload


def _arm_block(conn: sqlite3.Connection, run_id: str, arm: str) -> dict[str, Any]:
    """The five keys the page draws a diagnosis from, for one arm. Never a label."""
    pred = _predictions(conn, [run_id], arm).get(run_id)
    call = _answer_call(conn, run_id, arm)
    _, _, usd = _call_totals(call)
    return {
        "p": None if pred is None or pred["abstain"] else pred["step"],
        "pa": None if pred is None else pred["agent"],
        "c": None if pred is None else pred["confidence"],
        "ex": _reason_text(call),
        "usd": usd,
    }


def _suspicion(score: float | None) -> float | None:
    """The scorer's raw margin for one step, or `None` when the scorer has no row for it.

    Left raw rather than normalised here. The prototype normalises **within a run** (`geo()` maps
    the run's own min and max to 0..1), and doing it twice would flatten the one thing the time
    line is for.
    """
    return None if score is None else float(score)


def _answer_call(conn: sqlite3.Connection, run_id: str, arm: str) -> sqlite3.Row | None:
    """The ledger row for one run's answer from one arm, or `None`.

    **Not via `predictions.call_ids`**, which is `[]` on every stored row — the batch path never
    filled it. The ledger's own `arm` column is the link, and it is the right one: DEC-078 added
    `arm` precisely because A2 and A4 are the same model on the same purpose and nothing else tells
    their rows apart. A4 has exactly one `ok` row per run; A3 has up to three, one per seed, so the
    newest is taken and the choice is stated rather than left to row order.
    """
    return conn.execute(
        "SELECT input_tokens, output_tokens, thinking_tokens, list_price_usd, response_json "
        "FROM llm_calls WHERE arm = ? AND run_id = ? AND status = 'ok' "
        "ORDER BY created_at DESC LIMIT 1",
        (arm, run_id),
    ).fetchone()


def _call_totals(row: sqlite3.Row | None) -> tuple[int, int, float]:
    """Tokens and list price for one answer, read from the ledger.

    05b §8 requires the words "list-price cost", so the figure must be the ledger's
    `list_price_usd` and not `billed_usd` — DEC-014 reports list price whatever was actually paid.
    """
    if row is None:
        return 0, 0, 0.0
    return (
        int(row["input_tokens"] or 0),
        int((row["output_tokens"] or 0) + (row["thinking_tokens"] or 0)),
        float(row["list_price_usd"] or 0.0),
    )


def _reason_text(row: sqlite3.Row | None) -> str | None:
    """The model's own stated reason, from the stored response. Never invented, never summarised.

    The frozen schema's key is `explanation`; the other two are accepted because the prompt-dev
    traces used them and a page that silently shows nothing is worse than one that looks in three
    places.
    """
    if row is None or not row["response_json"]:
        return None
    try:
        parsed = json.loads(row["response_json"])
    except json.JSONDecodeError:  # pragma: no cover - defensive
        return None
    if not isinstance(parsed, dict):
        return None
    for key in ("explanation", "reason", "why"):
        value = parsed.get(key)
        if isinstance(value, str) and value.strip():
            return value.strip()
    return None


# --------------------------------------------------------------------------- the page payload


def page_payload(
    db_path: Path | None = None, set_name: str = DEFAULT_SET, *, limit: int | None = None
) -> dict[str, Any]:
    """Everything the two pages need, in one object.

    `limit` exists for the tests and the speed measurement, not for the page: trimming the run list
    would make the headline counts disagree with the reports, which 05b §7 says must fail a test.
    """
    with open_read_only(db_path) as conn:
        rows = list_runs(conn, set_name)
        if limit is not None:
            rows = rows[:limit]
        router = read_router_values(set_name)
        runs = [run_detail(conn, row.run_id, set_name) for row in rows]
    for payload in runs:
        value = router.get(str(payload["id"]))
        payload["router"] = None if value is None else round(float(value), 4)
    meta = router_cache_meta()
    # THE DENOMINATOR IS EVERY RUN IN THE SET, not every run that has both a label and an answer.
    # `reports/m4_results.md` scores an abstention and an unusable label as "not correct", and 05b
    # §7 says the dashboard's headline numbers must come out the same as the report's — so this is
    # 66 of 184 and not 66 of 181. Dividing by the scoreable subset would read 36.5% where the
    # paper says 35.9%, which is the flattering direction and exactly why the spec asks for a test.
    hits = sum(1 for r in runs if r["t"] is not None and r["p"] is not None and r["p"] == r["t"])
    labelled = sum(1 for r in runs if r["t"] is not None)
    return {
        "set": set_name,
        "labels_open": set_name in OPENED_SETS,
        "n_runs": len(runs),
        "n_with_router": sum(1 for r in runs if r.get("router") is not None),
        "tau": meta.get("tau"),
        "policy": meta.get("freeze_id"),
        "router_built_at": meta.get("built_at"),
        # Recomputed from the same rows the page draws, so a test can assert it against the report
        # instead of against a constant written down beside it.
        "step_exact": None if not runs else round(hits / len(runs) * 100, 1),
        "n_hits": hits,
        "n_labelled": labelled,
        "runs": runs,
    }


# --------------------------------------------------------------- what `app.py` writes to disk


def _assert_no_closed_labels(runs: list[dict[str, Any]], set_name: str) -> None:
    """Refuse to write a file that carries a label from a set that was never opened.

    **Why this is stricter than DEC-102's guard and not a duplicate of it.** That one stands in
    front of a payload in memory, which dies with the process. This one stands in front of a
    **file on disk**, which does not: a `static/runs.json` written once by a mistaken `--set`
    survives the mistake, sits in a folder a web server is pointed at, and is exactly the artefact
    DEC-060 exists to prevent. So the allowlist is checked again here, on the values rather than on
    the set name, and the failure is a refusal rather than a warning.
    """
    if set_name in OPENED_SETS:
        return
    leaked = [
        r["id"]
        for r in runs
        if r.get("t") is not None or r.get("ta") is not None or r.get("tr") is not None
    ]
    if leaked:
        raise DashboardDataError(
            f"refusing to write {len(leaked)} label(s) from the unopened set {set_name!r} into "
            f"static/ — first: {leaked[0]}. This is DEC-060's guard; the set is not in "
            f"OPENED_SETS ({sorted(OPENED_SETS)})."
        )


def write_static_data(
    db_path: Path | None = None,
    set_name: str = DEFAULT_SET,
    *,
    static_dir: Path | None = None,
    desk: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Write `runs.json`, `desk.json` and `meta.json` into `static/` (DEC-103, 05b §3).

    `runs.json` is a **plain array**, which is what the prototype's own boot fetches, so the page's
    loading code needs no change. The page-level figures go to `meta.json` instead of being wrapped
    around the array for the same reason.

    Returns the meta block, so a caller can report what it wrote without re-reading the file.
    """
    directory = static_dir or STATIC_DIR
    payload = page_payload(db_path, set_name)
    runs = payload.pop("runs")
    _assert_no_closed_labels(runs, set_name)

    if desk is None:
        from agentdoctor.dashboard import researchdesk_source

        with open_read_only(db_path) as conn:
            desk, payload["desk_gaps"] = researchdesk_source.build(conn)
            payload["desk_search"] = researchdesk_source.search_rate(conn)
    else:
        payload["desk_gaps"] = []

    # 05b §5.3d: the Router page's figures are the report's, parsed out of it rather than copied.
    # A report that cannot be parsed stops the write — the page would otherwise fall back to the
    # prototype's arrays and look right while being unchecked.
    from agentdoctor.dashboard import page_figures, router_figures

    payload["gt"] = router_figures.build()
    # 05b §5.1 and §5.6: the Overview's cards and the Lab's breakdown, from the reports; and the
    # one figure 05b says in so many words to recompute rather than quote.
    payload["overview"] = page_figures.overview_sets()
    payload["worth"] = page_figures.worth_it()
    with open_read_only(db_path) as conn:
        payload["scorer_top1"] = page_figures.scorer_top1(conn)

    # 05b §5.4: the Upload page prices a call it will not make, from the dated list price rather
    # than from a number typed into a static page (DEC-106).
    from agentdoctor.dashboard import upload_meta

    payload["upload"] = upload_meta.build()

    directory.mkdir(parents=True, exist_ok=True)
    _write_json(directory / "runs.json", runs)
    _write_json(directory / "desk.json", desk)
    _write_json(directory / "meta.json", payload)
    log.info(
        "wrote %d runs to %s", len(runs), (directory / "runs.json").as_posix()
    )
    return payload


def _write_json(path: Path, obj: Any) -> None:
    path.write_text(
        json.dumps(obj, ensure_ascii=False, separators=(",", ":")),
        encoding="utf-8",
        newline="\n",
    )
