"""The Router page's numbers, parsed out of `reports/m4_exploratory.md` (05b §5.3d). $0.

05b §5.3d: *"All numbers are the stored ones in `reports/m4_exploratory.md`, sections (d) and (g),
and a test compares them."*

The prototype carried them as two hand-copied arrays. They were right — checked, every one — but a
hand-copied constant is a thing that can drift from the report without anybody noticing, and the
spec asks for a test precisely because of that. So they are **read out of the report** here, and
the test compares what this returns with what the report says. A changed report moves the page; a
page that disagrees with the report fails the build.

**What comes from where.** Section (d)'s single table gives, per τ, the accuracy, the escalation
rate and the cost per run on both test sets. Section (g)'s two per-set tables give the
rate-matched random control at the same τ. Both are sampled at every tenth τ, which is the grid
the page's draggable gate moves on.

**The frozen point is τ = 0.80**, and the page says so at that value and warns at every other one
— that is 05b §5.3d's own wording and it is not this module's business, but the index of the
frozen point is reported here so the page does not have to hard-code 8.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from agentdoctor.paths import REPO_ROOT

REPORT_PATH = REPO_ROOT / "reports" / "m4_exploratory.md"
RESULTS_PATH = REPO_ROOT / "reports" / "m4_results.md"

#: The τ values the page's gate stops on: 0.00 to 1.00 in tenths, which is what section (d)'s
#: "every tenth tau" table lists.
TAUS: tuple[float, ...] = tuple(round(i / 10, 2) for i in range(11))

#: The pre-registered operating point (DEC-082, `policy-freeze-v1`), as an index into `TAUS`.
FROZEN_INDEX = 8

#: The two sets the page offers, with the label 05b §5.3d uses for each.
SETS: tuple[tuple[str, str, int], ...] = (
    ("testB", "Planted errors (Test B)", 120),
    ("testA", "Real errors (Test A)", 184),
)


class ReportMismatch(RuntimeError):
    """The report does not have the rows the page needs, so nothing is drawn from memory."""


def _sweep_table(text: str) -> dict[float, dict[str, float]]:
    """Section (d)'s every-tenth-τ table: accuracy, escalation and cost on both sets."""
    start = text.index("## (d) The full tau sweep")
    end = text.index("## (f)", start)
    rows: dict[float, dict[str, float]] = {}
    pattern = re.compile(
        r"^\|\s*(\d\.\d\d)\s*(?:\*\*\(frozen\)\*\*)?\s*\|"
        r"\s*(\d+\.\d)%\s*\|\s*(\d+\.\d)%\s*\|\s*\$(\d\.\d+)\s*\|"
        r"\s*(\d+\.\d)%\s*\|\s*(\d+\.\d)%\s*\|\s*\$(\d\.\d+)\s*\|",
        re.MULTILINE,
    )
    for match in pattern.finditer(text[start:end]):
        tau = round(float(match.group(1)), 2)
        rows[tau] = {
            "testA_acc": float(match.group(2)),
            "testA_rate": float(match.group(3)),
            "testA_usd": float(match.group(4)),
            "testB_acc": float(match.group(5)),
            "testB_rate": float(match.group(6)),
            "testB_usd": float(match.group(7)),
        }
    return rows


def _control_table(text: str, set_name: str) -> dict[float, float]:
    """Section (g)'s frozen-policy table for one set: the random control at the same rate."""
    anchor = text.index("## (g) Rate-matched random escalation")
    head = text.index(f"### {set_name} (n = ", anchor)
    # Bounded by the NEXT heading, not by a character count. A fixed window read Test A's section
    # and then ran on into Test B's, and because the rows are keyed by tau the second set
    # overwrote the first — silently, and with figures that looked plausible.
    nxt = text.find("\n### ", head + 1)
    block = text[head : nxt if nxt != -1 else len(text)]
    rows: dict[float, float] = {}
    pattern = re.compile(
        r"^\|\s*AD-cascade \(frozen\)\s*\|\s*(\d\.\d\d)\s*\|\s*\d+\.\d%\s*\|"
        r"\s*\d+\.\d%\s*\[[^\]]*\]\s*\|\s*(\d+\.\d)%\s*\[",
        re.MULTILINE,
    )
    for match in pattern.finditer(block):
        rows[round(float(match.group(1)), 2)] = float(match.group(2))
    return rows


def _strong_cost(set_name: str) -> float:
    """Always-strong's cost per run, from `reports/m4_results.md`'s own line."""
    text = RESULTS_PATH.read_text(encoding="utf-8")
    label = "Test A" if set_name == "testA" else "Test B"
    # The report states each set's arm costs on a line of its own, above that set's table.
    for block in text.split("###"):
        if label.lower() in block.lower() or set_name in block:
            match = re.search(r"strong arm \(A4\) \$(\d\.\d+)/run", block)
            if match:
                return float(match.group(1))
    matches = re.findall(r"strong arm \(A4\) \$(\d\.\d+)/run", text)
    if len(matches) == 2:
        # The report gives Test A first, then Test B.
        return float(matches[0] if set_name == "testA" else matches[1])
    raise ReportMismatch(f"no always-strong cost for {set_name} in {RESULTS_PATH.name}")


def build() -> list[dict[str, Any]]:
    """The Router page's `GT`, in the prototype's own key names, read from the reports."""
    text = REPORT_PATH.read_text(encoding="utf-8")
    sweep = _sweep_table(text)
    missing = [tau for tau in TAUS if tau not in sweep]
    if missing:
        raise ReportMismatch(f"section (d) has no row for tau {missing} in {REPORT_PATH.name}")

    out: list[dict[str, Any]] = []
    for set_name, label, n_runs in SETS:
        control = _control_table(text, set_name)
        absent = [tau for tau in TAUS if tau not in control]
        if absent:
            raise ReportMismatch(
                f"section (g)'s {set_name} table has no row for tau {absent}"
            )
        rates = [sweep[tau][f"{set_name}_rate"] for tau in TAUS]
        out.append(
            {
                "set": set_name,
                "label": label,
                "n": n_runs,
                "sc": _strong_cost(set_name),
                # Runs escalated at or below each τ, as a cumulative count — which is what the
                # page's balls are. Rounded from the report's own percentage, because the report
                # publishes the rate and not the count.
                "cum": [round(rate / 100 * n_runs) for rate in rates],
                "acc": [sweep[tau][f"{set_name}_acc"] for tau in TAUS],
                "rnd": [control[tau] for tau in TAUS],
                "usd": [sweep[tau][f"{set_name}_usd"] for tau in TAUS],
                "frozen": FROZEN_INDEX,
            }
        )
    return out
