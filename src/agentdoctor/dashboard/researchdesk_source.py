"""The Agent room's ResearchDesk source, rebuilt from the stored calls (05b §5.2). $0, read-only.

**The rule this module is written under:** rebuild what the ledger holds, and **name what it does
not**. Nothing here is invented, reconstructed from a prompt that was not stored, or filled in from
a file the ledger does not point at. 05b §7 — "Missing data is named" — and §4 — never "a chart
that shows no real data" — are the two lines that decide every choice below.

**What `llm_calls` actually holds for `purpose = 'researchdesk'`.** One row per model reply:
`run_id` (`rd-<HotpotQA question id>-<run number>`), `created_at`, `status`, the token counts, the
list price, and `response_json`, which for this app is the reply **text**. **The prompt is not
stored.** Neither is the corpus, the gold answer or the question.

So this is rebuildable, and is:

* the agent's words, in order, with the time of each;
* **which agent spoke**, from fixed text rules on the reply itself — the first reply of a sitting
  is the Planner's sub-questions, `SEARCH:`/`READ:`/`FOUND:` is the Researcher, `ANSWER:`/`REWORK:`
  is the Verifier-Writer. 05b §5.2 asks for exactly that: "Actions come from fixed text rules,
  never from a model";
* what it searched for or read, from the text after `SEARCH:` / `READ:`;
* the app's own final answer;
* **before and after the search fix**, because the two sittings are on different dates and the
  ledger has both.

And this is **not** in the ledger, so it is named on the page instead of being filled in:

* the **question** — only the Planner's restatement of it was stored, never the original;
* the **ten paragraphs** — the corpus is HotpotQA, read from `data/raw/` at run time and never
  written to the ledger;
* the **correct answer** — never stored beside the run;
* **which paragraph a step opened** — `READ:` names a title, but with no paragraph list there is
  nothing for a title to be an index into.
"""

from __future__ import annotations

import collections
import re
import sqlite3
from typing import Any

from agentdoctor.logging_setup import get_logger

log = get_logger("dashboard.researchdesk")

PURPOSE = "researchdesk"

#: How many questions the Agent room offers. 05b §5.2 says ten.
N_QUESTIONS = 10

#: The date the evidence gate and the title list went in (DEC-095 / 25 Dec 2026). A sitting before
#: it is "before our fix"; on or after it, "after". Read off `created_at`, which is the only thing
#: in the ledger that distinguishes them.
FIX_DATE = "2026-12-25"

#: The fixed text rules 05b §5.2 asks for. First match wins, in this order.
_RULES: tuple[tuple[re.Pattern[str], str, str], ...] = (
    (re.compile(r"^\s*SEARCH:\s*(.*)", re.S), "Researcher", "ask"),
    (re.compile(r"^\s*READ:\s*(.*)", re.S), "Researcher", "ask"),
    (re.compile(r"^\s*FOUND:\s*(.*)", re.S), "Researcher", "say"),
    (re.compile(r"^\s*ANSWER:\s*(.*)", re.S), "Verifier-Writer", "say"),
    (re.compile(r"^\s*REWORK:\s*(.*)", re.S), "Verifier-Writer", "say"),
    (re.compile(r"^\s*NO-EVIDENCE\b(.*)", re.S), "Verifier-Writer", "say"),
)


def _who(text: str, index: int) -> tuple[str, str]:
    """`(agent, kind)` for one reply, from its own text. Never from a model."""
    for pattern, agent, kind in _RULES:
        if pattern.match(text):
            return agent, kind
    # No marker: the first reply of a sitting is the Planner's list of sub-questions, and a later
    # unmarked reply is a paragraph coming back from a tool.
    return ("Planner", "say") if index == 0 else ("Researcher", "got")


def _sittings(conn: sqlite3.Connection) -> dict[tuple[str, str], list[sqlite3.Row]]:
    """Every run's replies, grouped by `(run id, date)` — one sitting per run per day."""
    rows = conn.execute(
        "SELECT run_id, created_at, response_json, input_tokens, output_tokens, list_price_usd "
        "FROM llm_calls WHERE purpose = ? AND status = 'ok' "
        "ORDER BY created_at, rowid",
        (PURPOSE,),
    ).fetchall()
    grouped: dict[tuple[str, str], list[sqlite3.Row]] = collections.defaultdict(list)
    for row in rows:
        grouped[(str(row["run_id"]), str(row["created_at"])[:10])].append(row)
    return grouped


def _steps(rows: list[sqlite3.Row]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for index, row in enumerate(rows):
        text = str(row["response_json"] or "").strip()
        if not text:
            # An empty reply is a real event — it is how the first pilot lost 49 of 120 runs — so
            # it is shown rather than dropped, and said in plain words rather than left blank.
            out.append(
                {"a": "Researcher", "k": "got", "t": "(the model returned an empty reply)", "h": []}
            )
            continue
        agent, kind = _who(text, index)
        out.append({"a": agent, "k": kind, "t": text, "h": []})
    return out


def _answer(rows: list[sqlite3.Row]) -> str | None:
    for row in reversed(rows):
        text = str(row["response_json"] or "").strip()
        match = re.match(r"^\s*ANSWER:\s*(.+)", text, re.S)
        if match:
            return match.group(1).strip()
    return None


def search_rate(conn: sqlite3.Connection) -> dict[str, dict[str, int]]:
    """How many sittings asked for a paragraph, before and after the fix.

    This is the Agent room's before/after ring (05b §5.2), and it is counted here rather than
    carried as a constant: `reports/researchdesk_search_audit.md`'s figures were counted the same
    way, from the ledger, and a number the page recomputes cannot drift from one the report
    quotes.
    """
    counts = {
        "before": {"searched": 0, "total": 0},
        "after": {"searched": 0, "total": 0},
    }
    for (_run_id, day), rows in _sittings(conn).items():
        bucket = counts["after" if day >= FIX_DATE else "before"]
        bucket["total"] += 1
        if any(
            re.match(r"^\s*(SEARCH|READ):", str(r["response_json"] or "")) for r in rows
        ):
            bucket["searched"] += 1
    return counts


def build(conn: sqlite3.Connection, *, limit: int = N_QUESTIONS) -> tuple[list[dict], list[str]]:
    """`(desk entries, gaps)`. The gaps are sentences the page shows, not log lines.

    One entry per question, using its **latest** sitting — which is the one after the search fix,
    so the room shows the app as it now stands. The earlier sitting is what the before/after ring
    counts, and both come from the same rows.
    """
    grouped = _sittings(conn)
    if not grouped:
        return [], [
            "No ResearchDesk run is stored in this database, so the Agent room has only the "
            "real failed runs. Nothing here is a placeholder: the source is hidden rather than "
            "shown empty."
        ]

    # Latest sitting per question, newest first, then the ones that actually reached an answer.
    latest: dict[str, list[sqlite3.Row]] = {}
    for (run_id, _day), rows in sorted(grouped.items(), key=lambda kv: kv[0][1]):
        latest[run_id] = rows
    with_answer = [(rid, rows) for rid, rows in latest.items() if _answer(rows)]
    chosen = with_answer[:limit] if len(with_answer) >= limit else list(latest.items())[:limit]

    entries: list[dict[str, Any]] = []
    for run_id, rows in chosen:
        steps = _steps(rows)
        entries.append(
            {
                # The question is NOT in the ledger. The Planner's first reply is its restatement
                # of it, which is a different thing and is labelled as one.
                "q": "The question itself was not stored. The Planner's restatement of it opens "
                "the run below.",
                "c": None,
                "a": _answer(rows),
                # No paragraphs: the corpus never reached the ledger. An empty list is what makes
                # the page hide the shelf rather than draw ten blank cards.
                "p": [],
                "s": steps,
                "id": run_id,
                "day": str(rows[0]["created_at"])[:10],
                "usd": round(sum(float(r["list_price_usd"] or 0) for r in rows), 6),
            }
        )

    gaps = [
        "This room is rebuilt from the calls the ledger kept, and three things were never in it.",
        "The question: only the Planner's restatement of it was stored, so that is what is shown "
        "and it is labelled as a restatement.",
        "The ten paragraphs: the corpus is read from disk at run time and never written to the "
        "ledger, so there is no shelf to draw and none is drawn.",
        "The correct answer: never stored beside the run, so the app's answer is shown on its own "
        "rather than beside something to compare it with.",
    ]
    return entries, gaps
