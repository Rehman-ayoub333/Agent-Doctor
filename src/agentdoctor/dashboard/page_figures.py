"""The Overview's and the Lab's figures, from the reports and the database (05b §5.1, §5.6). $0.

The prototype carried both as hand-written constants. They were right, but 05b §7 says the page's
headline numbers come from the same place the reports do and a test fails if they differ — so they
are read out of the reports here, exactly as the Router page's are (`router_figures.py`).

* **The Overview** (05b §5.1) needs, per test set and per policy, how many runs were escalated,
  how many came out right, the accuracy and the cost per run, plus the rate-matched random
  control. Test A and Test B come from `reports/m4_results.md`; the third dataset from
  `reports/third_dataset.md`.
* **The Lab's "Was it worth it"** (05b §5.6) needs the frozen policy's own failure breakdown on
  the third dataset, which `reports/third_dataset.md` publishes as a table.
* **The Lab's "Where the scorer looked"** (05b §5.6) says in so many words: *"Its top suspect was
  the real mistake in 11 of 181 runs (recompute from the database)."* So that one is recomputed,
  from `step_scores` and `labels`, rather than read from anywhere.
"""

from __future__ import annotations

import re
import sqlite3
from typing import Any

from agentdoctor.paths import REPO_ROOT

M4_PATH = REPO_ROOT / "reports" / "m4_results.md"
THIRD_PATH = REPO_ROOT / "reports" / "third_dataset.md"


class ReportMismatch(RuntimeError):
    """A report does not have the rows the page needs, so nothing is drawn from memory."""


def _m4_block(text: str, set_name: str) -> str:
    """The part of `m4_results.md` that belongs to one test set."""
    marker = f"## {'Test A' if set_name == 'testA' else 'Test B'}"
    start = text.find(marker)
    if start < 0:
        # The report heads its sections with the split name in some revisions.
        start = text.find(set_name)
    if start < 0:
        raise ReportMismatch(f"no section for {set_name} in {M4_PATH.name}")
    nxt = text.find("\n## ", start + 1)
    return text[start : nxt if nxt != -1 else len(text)]


def _row(block: str, label: str) -> tuple[float, float, float] | None:
    """`(accuracy %, $/run, escalation %)` from one row of an m4 results table."""
    match = re.search(
        rf"^\|\s*{re.escape(label)}[^|]*\|\s*(\d+\.\d)\s*\[[^\]]*\]\s*\|"
        rf"\s*\$(\d\.\d+)\s*\|\s*(\d+)%\s*\|",
        block,
        re.MULTILINE,
    )
    if not match:
        return None
    return float(match.group(1)), float(match.group(2)), float(match.group(3))


def _precise_rate(set_name: str) -> float:
    """The frozen policy's escalation rate to one decimal, from the tau sweep."""
    from agentdoctor.dashboard import router_figures

    for entry in router_figures.build():
        if entry["set"] == set_name:
            return entry["cum"][router_figures.FROZEN_INDEX] / entry["n"] * 100
    raise ReportMismatch(f"no sweep row for {set_name}")


def overview_sets() -> list[dict[str, Any]]:
    """The Overview's three cards, with the real per-policy figures behind each."""
    m4 = M4_PATH.read_text(encoding="utf-8")
    third = THIRD_PATH.read_text(encoding="utf-8")
    out: list[dict[str, Any]] = []

    for set_name, title, subtitle, n_runs, control in (
        ("testB", "Planted errors", "put in on purpose", 120, 76.7),
        ("testA", "Real errors", "Who&When dataset", 184, 34.6),
    ):
        block = _m4_block(m4, set_name)
        # The escalation rate comes from the tau sweep rather than from this table, because the
        # results table rounds it to whole percent: 90% of 184 is 166 runs where the sweep's
        # 89.7% is 165, and the run count is what the Overview draws as dots.
        precise_rate = _precise_rate(set_name)
        rows = {
            "router": _row(block, "AD-cascade (frozen, tau=0.80)"),
            "cheap": _row(block, "B2a always-cheap"),
            "strong": _row(block, "B2b always-strong"),
        }
        missing = [key for key, value in rows.items() if value is None]
        if missing:
            raise ReportMismatch(f"{M4_PATH.name}: no {missing} row for {set_name}")
        out.append(
            {
                "t": title,
                "s": subtitle,
                "n": n_runs,
                "rnd": control,
                "p": {
                    key: [
                        round((precise_rate if key == "router" else rate) / 100 * n_runs),
                        round(accuracy / 100 * n_runs),
                        accuracy,
                        usd,
                    ]
                    for key, (accuracy, usd, rate) in rows.items()
                },
            }
        )

    # The third dataset's own report publishes one table, in the same four columns.
    third_rows: dict[str, list[float]] = {}
    for key, label in (
        ("router", r"\*\*Test 1\*\* — frozen policy, applied unchanged"),
        ("cheap", "always-cheap"),
        ("strong", "always-strong"),
    ):
        match = re.search(
            rf"^\|\s*{label}\s*\|\s*(\d+\.\d)%\s*\|\s*(\d+\.\d)%\s*\|\s*\$(\d\.\d+)\s*\|",
            third,
            re.MULTILINE,
        )
        if not match:
            raise ReportMismatch(f"{THIRD_PATH.name}: no {key} row")
        rate, accuracy, usd = (float(match.group(i)) for i in (1, 2, 3))
        third_rows[key] = [round(rate / 100 * 280), round(accuracy / 100 * 280), accuracy, usd]
    out.append(
        {
            "t": "New real errors",
            "s": "TrajErrBench dataset",
            "n": 280,
            # The report gives the routing value as +0.29 against the rate-matched control, so the
            # control is the router's accuracy minus that. Derived, and said so, because the
            # report publishes the difference rather than the control.
            "rnd": round(third_rows["router"][2] - 0.29, 1),
            "p": third_rows,
        }
    )
    return out


def worth_it() -> list[dict[str, Any]]:
    """05b §5.6's "Was it worth it": the frozen policy's breakdown on the third dataset."""
    third = THIRD_PATH.read_text(encoding="utf-8")
    wanted = (
        ("escalated and it helped", "It fixed the cheap answer", "sage"),
        ("both wrong", "Both models were wrong", "rose"),
        ("wasted escalation", "The cheap answer was already right", "sand"),
        ("made worse", "It broke a right answer", "rose"),
    )
    out: list[dict[str, Any]] = []
    escalated = 0
    for key, label, colour in wanted:
        match = re.search(
            rf"^\|\s*{re.escape(key)}[^|]*\|\s*(\d+)\s*\|", third, re.MULTILINE
        )
        if not match:
            raise ReportMismatch(f"{THIRD_PATH.name}: no '{key}' row")
        count = int(match.group(1))
        escalated += count
        out.append({"label": label, "n": count, "c": colour})

    # "Kept the cheap answer" is everything the router did NOT escalate, which is three rows and
    # not two: "missed help" is a not-escalated category — the strong model would have fixed the
    # run and was never called. Leaving it out gave 23 where the report's own arithmetic gives 28,
    # and 28 is what 05b §5.6 quotes. Summed from the rows rather than taken as 280 minus the
    # rest, so a changed table cannot leave a silently wrong remainder.
    kept = 0
    for key in (
        "missed help",
        "not escalated, cheap right",
        "not escalated, both wrong",
    ):
        match = re.search(rf"^\|\s*{re.escape(key)}[^|]*\|\s*(\d+)\s*\|", third, re.MULTILINE)
        if not match:
            raise ReportMismatch(f"{THIRD_PATH.name}: no '{key}' row")
        kept += int(match.group(1))
    out.insert(0, {"label": "Kept the cheap answer", "n": kept, "c": "sage"})

    # One sentence per bar, built from the counts just read. The prototype wrote them by hand with
    # the numbers inside, which is the same constant twice and one more thing to drift.
    total = sum(entry["n"] for entry in out)
    escalated = total - kept
    says = {
        "Kept the cheap answer": f"The router kept {kept} cheap answers and never paid for a "
        f"second opinion on them.",
        "It fixed the cheap answer": f"Only {out[1]['n']} of {escalated} calls turned a wrong "
        f"answer into a right one.",
        "Both models were wrong": f"For {out[2]['n']} of {escalated} calls the cheap and the "
        f"strong model were both wrong. That money bought nothing.",
        "The cheap answer was already right": f"{out[3]['n']} calls paid for an answer the cheap "
        f"model already had.",
        "It broke a right answer": f"{out[4]['n']} calls replaced a right answer with a wrong "
        f"one.",
    }
    for entry in out:
        entry["say"] = says[entry["label"]]
    return out


def scorer_top1(conn: sqlite3.Connection, set_name: str = "testA") -> dict[str, int]:
    """05b §5.6: "Its top suspect was the real mistake in 11 of 181 runs (recompute from the
    database)." So it is recomputed, here, from `step_scores` and `labels`.

    Counted over runs that have **both** a scored step list and a usable label — which is what the
    "of 181" denominator is, and why it is reported alongside rather than assumed.
    """
    from agentdoctor.data.splits import read_split

    ids = read_split(set_name)
    marks = ",".join("?" * len(ids))
    top: dict[str, int] = {}
    for row in conn.execute(
        f"SELECT run_id, idx FROM step_scores WHERE scorer_version = 'v1' "  # noqa: S608
        f"AND rank = 1 AND run_id IN ({marks})",
        ids,
    ):
        top[str(row["run_id"])] = int(row["idx"])
    labels = {
        str(row["run_id"]): int(row["step"])
        for row in conn.execute(
            f"SELECT run_id, step FROM labels WHERE step_valid = 1 AND step IS NOT NULL "  # noqa: S608
            f"AND run_id IN ({marks})",
            ids,
        )
    }
    both = [run_id for run_id in ids if run_id in top and run_id in labels]
    hits = sum(1 for run_id in both if top[run_id] == labels[run_id])
    return {"hits": hits, "runs": len(both), "set": set_name}
