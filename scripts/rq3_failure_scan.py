"""Which ResearchDesk turns the provider refused, and which agent was speaking. $0, no API call.

Reads the stored `researchdesk` calls and nothing else. It makes no call, re-runs nothing, and
changes no file; the output is a table for `reports/rq3_readiness.md`.

**How a refused call is attributed to an agent, and why it is an estimate.** The ledger stores the
reply text for a successful call and the provider's error for a refused one — it does not store the
prompt, so the agent is not written down anywhere. What *is* recoverable: a refused turn is asked
again immediately, so **the next successful reply in the same pass is that turn's reply**, and the
reply's first word says which agent produced it (`SEARCH:`/`READ:`/`FOUND:`/`NO-EVIDENCE` is the
Researcher, `ANSWER:`/`REWORK:` the Verifier-Writer, anything else the Planner).

**"In the same pass" is doing real work there.** 25 December ran the app three times — a smoke
test, the trial, and the regeneration the trial's own note describes — and all three wrote to the
same `run_id`s. Calls are therefore segmented on a gap of more than `GAP_SECONDS`, and attribution
never crosses a segment. A turn with no later success in its segment is reported as *abandoned*
rather than guessed at, and the residue is reported as `unknown`.

Usage: `uv run python scripts/rq3_failure_scan.py`
"""

from __future__ import annotations

import collections
import datetime as dt
import re
import sqlite3
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

DB = REPO / "data" / "agentdoctor.db"
PURPOSE = "researchdesk"

#: A pass boundary. The app's own turns follow one another in seconds; a new pass is minutes or
#: hours later. One minute is comfortably between the two and is not a tuned number: the gaps in
#: this ledger are either under 20 seconds or over 10 minutes.
GAP_SECONDS = 60

#: The first word of a reply, by the agent that writes it (`app.py`'s own contract).
RESEARCHER = re.compile(r"^\s*(SEARCH|READ|FOUND|FINDING|NO-EVIDENCE)\b", re.MULTILINE)
VERIFIER = re.compile(r"^\s*(ANSWER|REWORK)\b", re.MULTILINE)

#: The provider's code, which it puts inside the error message rather than in a field of its own.
CODE = re.compile(r"'code': '([a-z_]+)'")


def _when(stamp: str) -> dt.datetime:
    return dt.datetime.strptime(stamp, "%Y-%m-%dT%H:%M:%SZ")


def speaker(reply: str | None) -> str:
    text = reply or ""
    if VERIFIER.search(text):
        return "Verifier-Writer"
    if RESEARCHER.search(text):
        return "Researcher"
    return "Planner"


def code_of(response_json: str | None) -> str:
    found = CODE.search(response_json or "")
    return found.group(1) if found else "other"


def passes(rows: list[sqlite3.Row]) -> list[list[sqlite3.Row]]:
    """One run's calls, split into the passes that wrote them."""
    out: list[list[sqlite3.Row]] = [[]]
    for index, row in enumerate(rows):
        gap = (
            (_when(row["created_at"]) - _when(rows[index - 1]["created_at"])).total_seconds()
            if index
            else 0.0
        )
        if gap > GAP_SECONDS:
            out.append([])
        out[-1].append(row)
    return out


def scan(db_path: Path | None = None) -> dict[str, dict]:
    """`{day: {...}}` — refusals by code, by agent, and the per-call refusal rate."""
    path = db_path or DB
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    rows = list(
        conn.execute(
            "SELECT run_id, status, created_at, response_json FROM llm_calls "
            "WHERE purpose = ? ORDER BY run_id, created_at, call_id",
            (PURPOSE,),
        )
    )
    conn.close()

    by_run: dict[str, list[sqlite3.Row]] = collections.defaultdict(list)
    for row in rows:
        by_run[str(row["run_id"])].append(row)

    days: dict[str, dict] = {}
    for row in rows:
        day = str(row["created_at"])[:10]
        bucket = days.setdefault(
            day,
            {
                "ok": 0,
                "refused": 0,
                "codes": collections.Counter(),
                "agents": collections.Counter(),
            },
        )
        bucket["ok" if row["status"] == "ok" else "refused"] += 1

    for run_rows in by_run.values():
        for segment in passes(run_rows):
            for index, row in enumerate(segment):
                if row["status"] == "ok":
                    continue
                bucket = days[str(row["created_at"])[:10]]
                bucket["codes"][code_of(row["response_json"])] += 1
                if index == 0:
                    bucket["agents"]["Planner"] += 1
                    continue
                later = next((r for r in segment[index + 1 :] if r["status"] == "ok"), None)
                earlier = next((r for r in reversed(segment[:index]) if r["status"] == "ok"), None)
                if later is not None:
                    bucket["agents"][speaker(later["response_json"])] += 1
                elif earlier is not None:
                    bucket["agents"][f"abandoned after {speaker(earlier['response_json'])}"] += 1
                else:
                    bucket["agents"]["unknown"] += 1
    return days


def main() -> int:
    if not DB.exists():
        print(f"no database at {DB}; nothing to scan", file=sys.stderr)
        return 2
    days = scan()
    for day in sorted(days):
        bucket = days[day]
        total = bucket["ok"] + bucket["refused"]
        print(
            f"\n== {day}: {bucket['refused']} refused of {total} calls "
            f"({bucket['refused'] / total:.2%} per call)"
        )
        print("   codes: " + ", ".join(f"{k} {v}" for k, v in bucket["codes"].most_common()))
        for name, count in bucket["agents"].most_common():
            share = count / bucket["refused"] if bucket["refused"] else 0
            print(f"   {count:>5}  {share:>6.1%}  {name}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
