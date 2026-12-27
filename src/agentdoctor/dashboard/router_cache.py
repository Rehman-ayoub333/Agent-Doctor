"""Build the dashboard's router-value cache (05b §7, DEC-102). $0, no API call.

**Why this file exists at all.** 05b §7 says the router value must come "via existing code in
`router/`" and must "never be re-implemented in JavaScript". The existing code is
`eval.m4.load_set` plus `eval.m4.load_frozen_policy` — the same path that produced the paper's Test
A and Test B numbers. That path refits the scorer's feature builder on the train split and re-runs
the frozen booster, which was **measured at 198 seconds for Test A on this laptop**. The spec also
asks for a first view under 3 seconds. Both can be true only if the value is computed once,
offline, and read from disk by the page.

So this is a cache in the strict sense: a deterministic function of the frozen booster, the frozen
coefficients and the trace, written to a git-ignored file. Deleting it costs time and nothing else.
It reads no label — `p̂` is a function of the signals, and the signals are label-free.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from agentdoctor.dashboard.data import ROUTER_CACHE_PATH
from agentdoctor.logging_setup import get_logger

log = get_logger("dashboard.router_cache")

#: Only sets the dashboard actually lists. Adding one here is a minutes-long computation, so it is
#: an explicit list rather than "every split".
CACHED_SETS: tuple[str, ...] = ("testA",)


def build(sets: tuple[str, ...] = CACHED_SETS, *, path: Path | None = None) -> Path:
    """Compute `p̂` for every run of every named set and write the cache. Returns the path."""
    from agentdoctor.eval.m4 import load_frozen_policy, load_set

    policy = load_frozen_policy()
    blob: dict[str, Any] = {
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "freeze_id": "policy-freeze-v1",
        "tau": policy.tau,
        "cascade": policy.cascade,
        "signals": list(policy.signals),
        "rule": policy.rule,
        "note": (
            "p-hat from configs/frozen.yaml's policy block and "
            "reports/escalation_thresholds.json, through eval.m4.load_frozen_policy. "
            "Label-free: the signals this is computed from read no label. Regenerate with "
            "`uv run agentdoctor dashboard cache`."
        ),
        "sets": {},
    }
    for set_name in sets:
        log.info("computing p-hat for %s (this is the slow part)", set_name)
        data = load_set(set_name, 0)
        frame = data.signal_frame
        if not policy.signals:
            # tau = 0.00 escalates nothing and stores no coefficients (DEC-082). Recorded rather
            # than written as a zero, because a zero would read as "the policy was confident".
            blob["sets"][set_name] = {"p_hat": {}, "note": "tau = 0.00: no coefficients to apply"}
            continue
        matrix = frame[list(policy.signals)].to_numpy(dtype=float)
        probabilities = policy.probability(matrix)
        run_ids = [str(r) for r in frame["run_id"].tolist()]
        blob["sets"][set_name] = {
            "n_runs": len(run_ids),
            "escalation_rate": round(
                sum(1 for p in probabilities if p < policy.tau) / len(run_ids), 4
            ),
            "p_hat": {
                rid: round(float(p), 6)
                for rid, p in zip(run_ids, probabilities, strict=True)
            },
        }

    target = path or ROUTER_CACHE_PATH
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(blob, indent=1) + "\n", encoding="utf-8", newline="\n")
    return target


def main() -> int:
    """`agentdoctor dashboard cache`."""
    path = build()
    blob = json.loads(path.read_text(encoding="utf-8"))
    print(f"wrote {path}")
    print(f"policy {blob['freeze_id']}, tau = {blob['tau']:.2f}, cascade = {blob['cascade']}")
    for name, entry in blob["sets"].items():
        if entry.get("p_hat"):
            print(
                f"  {name}: {entry['n_runs']} runs, "
                f"escalation rate {entry['escalation_rate'] * 100:.1f}%"
            )
        else:
            print(f"  {name}: {entry.get('note', 'no values')}")
    return 0
