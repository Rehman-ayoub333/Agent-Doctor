"""Build the REAL-errors labelling page from the planted one. $0, no model call, nothing fitted.

The first page (`data/exports/AgentDoctor_Labelling_Page.html`) asks why the cheap model blamed the
wrong step on **31 planted** runs. This builds its twin for **30 real** ones, from Test A, and
**never writes to the original** — it is opened read-only and the output goes to a new file.

What changes, and nothing else:

* the 30 runs, with their **full** step text, chosen from Test A where the cheap model on the
  full log (A1, seed 0) named the wrong step — 15 Hand-Crafted, 15 Algorithm-Generated, drawn with
  a fixed seed and written to `data/splits/error_analysis_real_runs.txt`, which is **committed
  before anybody labels anything**;
* a new browser storage key and new file names, so nothing can mix with the planted sheets;
* the opening paragraph, which now says these are real errors;
* step-jump buttons, because these runs are 6 to 130 steps long, median 12, where a planted one
  is 6 — scrolling a 130-step log to find step 94 is not a reasonable thing to ask of anybody.

The seven reasons, their order, the rules and the three invented examples are untouched: the whole
point of a second set is that both are labelled the same way.

Usage: `uv run python scripts/build_labelling_page_real.py`
"""

from __future__ import annotations

import json
import random
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

SOURCE = REPO / "data" / "exports" / "AgentDoctor_Labelling_Page.html"
TARGET = REPO / "data" / "exports" / "AgentDoctor_Labelling_Page_Real.html"
ROSTER = REPO / "data" / "splits" / "error_analysis_real_runs.txt"
DB = REPO / "data" / "agentdoctor.db"

#: 15 from each Who&When subset. Fixed, so the choice is reproducible and cannot be re-rolled.
PER_SUBSET = 15
SELECTION_SEED = 20261230

#: The cheap model on the full log (DEC-033's A1) and the strong one (A2), both at seed 0 — the
#: same two arms the planted sheets used.
CHEAP_ARM = "A1"
STRONG_ARM = "A2"
SEED = 0


def connect() -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def choose_runs(conn: sqlite3.Connection) -> list[str]:
    """15 Hand-Crafted and 15 Algorithm-Generated Test A runs where the cheap arm was wrong."""
    ids = (REPO / "data" / "splits" / "testA.txt").read_text(encoding="utf-8").split()
    marks = ",".join("?" * len(ids))
    rows = conn.execute(
        "SELECT p.run_id, p.step AS pred, p.abstain, l.step AS truth, l.step_valid "  # noqa: S608
        "FROM predictions p JOIN labels l ON l.run_id = p.run_id "
        f"WHERE p.system = ? AND COALESCE(p.seed, 0) = ? AND p.run_id IN ({marks})",
        (CHEAP_ARM, SEED, *ids),
    ).fetchall()

    wrong = [
        str(r["run_id"])
        for r in rows
        if r["abstain"] or r["pred"] is None or not r["step_valid"] or r["pred"] != r["truth"]
    ]
    rng = random.Random(SELECTION_SEED)
    picked: list[str] = []
    for prefix in ("ww_hc_", "ww_ag_"):
        pool = sorted(run_id for run_id in wrong if run_id.startswith(prefix))
        if len(pool) < PER_SUBSET:
            raise SystemExit(f"only {len(pool)} wrong runs under {prefix}, need {PER_SUBSET}")
        picked.extend(rng.sample(pool, PER_SUBSET))
    return picked


def explanation(conn: sqlite3.Connection, run_id: str, arm: str) -> str:
    """The model's own sentence, out of the stored response. Empty when the call was not kept."""
    row = conn.execute(
        "SELECT response_json FROM llm_calls WHERE run_id = ? AND arm = ? AND seed = ? "
        "AND status = 'ok' ORDER BY created_at DESC LIMIT 1",
        (run_id, arm, SEED),
    ).fetchone()
    if row is None or not row["response_json"]:
        return ""
    try:
        return str(json.loads(row["response_json"]).get("explanation") or "")
    except (ValueError, AttributeError):
        return ""


def payload(conn: sqlite3.Connection, run_ids: list[str]) -> list[dict]:
    """The `D` blob the page draws: the facts, the question, the answer and every step."""
    out: list[dict] = []
    for run_id in run_ids:
        run = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        label = conn.execute("SELECT * FROM labels WHERE run_id = ?", (run_id,)).fetchone()
        steps = conn.execute(
            "SELECT idx, agent, kind, content FROM steps WHERE run_id = ? ORDER BY idx", (run_id,)
        ).fetchall()
        preds = {
            arm: conn.execute(
                "SELECT step, agent, confidence, abstain FROM predictions "
                "WHERE system = ? AND run_id = ? AND COALESCE(seed, 0) = ?",
                (arm, run_id, SEED),
            ).fetchone()
            for arm in (CHEAP_ARM, STRONG_ARM)
        }
        cheap, strong = preds[CHEAP_ARM], preds[STRONG_ARM]
        truth = int(label["step"])
        guilty = next((s for s in steps if int(s["idx"]) == truth), None)

        def num(pred: sqlite3.Row | None, field: str, fmt: str = "{}") -> str:
            if pred is None or pred[field] is None:
                return ""
            return fmt.format(pred[field])

        out.append(
            {
                "row": {
                    "run_id": run_id,
                    "set": "testA",
                    "framework": str(run["framework"] or ""),
                    "benchmark": str(run["subset"] or ""),
                    "n_steps": str(run["n_steps"]),
                    "task": str(run["task_question"] or ""),
                    "true_agent": str(label["agent"] or ""),
                    "true_step": str(truth),
                    "true_failure_type": str(label["mode"] or ""),
                    "guilty_step_text": str(guilty["content"] or "") if guilty else "",
                    "cheap_agent": "" if cheap is None else str(cheap["agent"] or ""),
                    "cheap_step": num(cheap, "step"),
                    "cheap_confidence": num(cheap, "confidence", "{:.2f}"),
                    "cheap_abstained": "yes" if cheap is not None and cheap["abstain"] else "no",
                    "cheap_explanation": explanation(conn, run_id, CHEAP_ARM),
                    "strong_agent": "" if strong is None else str(strong["agent"] or ""),
                    "strong_step": num(strong, "step"),
                    "strong_confidence": num(strong, "confidence", "{:.2f}"),
                    "strong_explanation": explanation(conn, run_id, STRONG_ARM),
                    "strong_correct": "yes"
                    if strong is not None and strong["step"] == truth
                    else "no",
                    "reason_category": "",
                    "note": "",
                },
                "q": str(run["task_question"] or ""),
                "a": str(run["reference_answer"] or ""),
                # Who&When records no failure *type* for these runs (`labels.mode` is null on all
                # 30), but it does record its own sentence on what went wrong. The planted page
                # showed the type in the red box; here that sentence takes its place, because an
                # empty "Type:" tells the reader nothing.
                "why": str(label["reason"] or ""),
                "steps": [
                    [int(s["idx"]), str(s["agent"] or ""), str(s["kind"] or ""),
                     str(s["content"] or "")]
                    for s in steps
                ],
            }
        )
    return out


#: Each is (what must be there exactly once, what replaces it). The build fails if any count is not
#: 1, so the page cannot be half-converted and still be written out.
def edits(n_runs: int, longest: int) -> list[tuple[str, str]]:
    return [
        (
            "<title>AgentDoctor labelling page</title>",
            "<title>AgentDoctor labelling page — real errors</title>",
        ),
        (
            "<p>There are 31 failed runs. In each one the cheap model pointed at the wrong step."
            " For each run you choose one reason, then write one short sentence.</p>",
            f"<p><b>These are real mistakes, not planted ones.</b> There are {n_runs} failed runs"
            f" from Test A of Who&amp;When — {PER_SUBSET} Hand-Crafted and {PER_SUBSET}"
            f" Algorithm-Generated. In each one the cheap model pointed at the wrong step. For"
            f" each run you choose one reason, then write one short sentence. These runs are much"
            f" longer than the planted ones — up to {longest} steps — so use the jump buttons on"
            f" the right instead of scrolling.</p>",
        ),
        ('"agentdoctor-labels-"+me', '"agentdoctor-real-labels-"+me'),
        # Who&When's own sentence on the real mistake, where the planted page had the failure type.
        ('"Type: "+w.true_failure_type', '(r.why||"Type: "+w.true_failure_type)'),
        ('a.download="error_analysis_"+me+".csv"', 'a.download="error_analysis_real_"+me+".csv"'),
        # Step-jump row, under the two existing "go to" buttons.
        (
            "I.append(j);",
            "I.append(j);"
            'const u=el("p");u.append(el("span","","Jump to step: "));'
            "const last=r.steps.length?r.steps[r.steps.length-1][0]:0;"
            "r.steps.forEach(s=>{if(s[0]!=1&&s[0]!=last&&s[0]%10)return;"
            'const b=el("button","",s[0]);b.style.margin="0 4px 4px 0";'
            'b.onclick=()=>{const e=$("s"+s[0]);'
            "if(e)scrollTo({top:e.getBoundingClientRect().top+scrollY-75})};u.append(b)});"
            "if(last>3)I.append(u);",
        ),
    ]


def main() -> int:
    conn = connect()
    run_ids = choose_runs(conn)
    data = payload(conn, run_ids)
    conn.close()

    ROSTER.write_text(
        "# 30 Test A runs for the real-error analysis. Chosen by "
        f"scripts/build_labelling_page_real.py with seed {SELECTION_SEED}, from the Test A runs"
        f" where arm {CHEAP_ARM} at seed {SEED} named the wrong step. Committed before labelling.\n"
        + "".join(f"{run_id}\n" for run_id in run_ids),
        encoding="utf-8",
    )

    html = SOURCE.read_text(encoding="utf-8")
    start = html.index("const D=") + len("const D=")
    end = html.rindex("]", start, html.index("const C=")) + 1
    blob = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    html = html[:start] + blob + html[end:]

    longest = max(len(r["steps"]) for r in data)
    for old, new in edits(len(data), longest):
        if html.count(old) != 1:
            raise SystemExit(f"expected exactly one {old[:48]!r}, found {html.count(old)}")
        html = html.replace(old, new)

    TARGET.write_text(html, encoding="utf-8")
    steps = sorted(len(r["steps"]) for r in data)
    print(f"wrote {TARGET.relative_to(REPO).as_posix()} ({TARGET.stat().st_size // 1024} KB)")
    print(f"{len(data)} runs, {steps[0]}-{steps[-1]} steps, median {steps[len(steps) // 2]}")
    print(f"wrote {ROSTER.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
