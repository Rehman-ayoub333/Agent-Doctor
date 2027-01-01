"""How many clean traces have an eligible injection target, per fault type? **DEC-115's cost.**

**$0, no API call, no network.** Reads the stored ResearchDesk trial calls out of the ledger and
nothing else.

**The question this answers.** DEC-115 says a trace is eligible for a fault type only if **at least
one live model turn follows the injected step** — otherwise the continuation is empty, the final
answer *is* the injected one, and neither arm can ever pass. That rule costs supply, and the two
fault types it costs are the Verifier's: **F5** (ignored input) and **F6** (incorrect verification)
both need a Verifier message **that is not the last step**, which on this app means the Verifier
must have **sent the work back once** (03 §3.1's single rework). If that is rare, 24 traces per
fault type is not reachable and the plan has to say so rather than quietly producing two thin rows.

**How a trace is reconstructed, and what that rests on.** The trial's traces were never stored — the
ledger has the calls, one row per agent turn, with the reply in `response_json`. The app's turn
order is **deterministic** (Planner, then Researcher turns, with one Verifier turn after each
accepted finding), so the step list is replayed from the replies by the app's **own** helpers:
`app._parse_tool_call` decides what is a tool call, `app._reject_reason` decides which findings the
app would have refused, and `app.MAX_REWORK` / `app.MAX_STEPS` bound the loop exactly as `run_app`
does. Nothing about the shape is re-implemented here.

⚠️ **The one assumption.** A tool call is taken to have returned evidence. The ledger stores no tool
results — they are computed from the corpus, which is not in it — so `evidence_seen` cannot be read
back. It is the benign direction for the two fault types in question: assuming evidence was returned
lets *more* findings be accepted, which produces *more* Verifier turns, so the F5 and F6 supply
reported here is an **upper** bound on what a stricter reading would give.

⚠️ **And the shape is all this measures.** Whether a run was *correct* is not recoverable offline
(the ledger holds no reference answer), so these are counts over the trial's runs as a sample of
trace shapes, not over a set of declared-stable seed tasks. The rates are what transfer to the real
run; the absolute counts are 40 questions' worth.

Usage: `uv run python scripts/rq3_eligible_targets.py [--json]`
"""

from __future__ import annotations

import argparse
import json
import math
import sqlite3
import sys
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import rq3_regression_rule as flake  # noqa: E402 - the sibling script owns the stability proxy

from agentdoctor.researchdesk import app as app_mod  # noqa: E402
from agentdoctor.researchdesk import cost, inject  # noqa: E402
from agentdoctor.researchdesk.trace import (  # noqa: E402
    HARD_FAULTS,
    PLANNER,
    RESEARCHER,
    VERIFIER,
    Step,
    Trace,
)

DB = REPO / "data" / "agentdoctor.db"
PURPOSE = "researchdesk"
#: The trial of record (DEC-098, 25 Dec 2026): 40 questions x 5 runs at temperature 0.7.
TRIAL_DAY = "2026-12-25"

#: DEC-091's balanced plan as quoted on 1 Jan 2027, and the day it has to fit inside.
QUOTED_PER_FAULT = 24
RQ3_DAY_USD = 3.30


def replies_by_run(db: Path = DB) -> dict[str, list[str]]:
    """Every successful reply of the trial, per run id, in the order the app received them."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT run_id, call_id, created_at, status, response_json FROM llm_calls "
        "WHERE purpose = ? AND created_at LIKE ? ORDER BY created_at, call_id",
        (PURPOSE, f"{TRIAL_DAY}%"),
    ).fetchall()
    conn.close()

    out: dict[str, list[str]] = {}
    for row in rows:
        out.setdefault(row["run_id"], [])
        if row["status"] != "ok":
            continue
        text = str(row["response_json"] or "").strip()
        if text:
            out[row["run_id"]].append(text)
    return out


def rebuild(run_id: str, replies: list[str]) -> Trace:
    """The trace `run_app` would have produced from these replies, using its own helpers.

    The control flow is `app.run_app`'s, step for step: the Planner answers once; the Researcher
    then either calls a tool (which adds a `tool_call` **and** its `tool_result`) or states a
    finding; an unacceptable finding costs a call and adds no step; an accepted finding is followed
    by one Verifier turn, which either sends the work back once or ends the run.
    """
    steps: list[Step] = []

    def add(agent: str, kind: str, content: str, **extra: object) -> None:
        steps.append(Step(idx=len(steps) + 1, agent=agent, kind=kind, content=content, **extra))  # type: ignore[arg-type]

    position = 0
    evidence_seen = False
    rejected = 0
    rework_used = 0

    if replies:
        add(PLANNER, "message", replies[0])
        position = 1

    while position < len(replies) and len(steps) < app_mod.MAX_STEPS:
        reply = replies[position]
        position += 1
        parsed = app_mod._parse_tool_call(reply)
        if parsed is not None:
            name, args = parsed
            add(RESEARCHER, "tool_call", reply, tool_name=name, tool_args=dict(args))
            if len(steps) >= app_mod.MAX_STEPS:
                break
            #: ⚠️ The assumption named in the module docstring: the result is not in the ledger, so
            #: its *text* is a placeholder and the tool is taken to have returned evidence.
            add(RESEARCHER, "tool_result", "<tool result not stored in the ledger>", tool_name=name)
            evidence_seen = evidence_seen or name in {"search_paragraphs", "read_paragraph"}
            continue

        if app_mod._reject_reason(reply, evidence_seen=evidence_seen) is not None:
            rejected += 1
            if rejected >= app_mod.MAX_FOUND_REJECTIONS:
                break
            continue

        add(RESEARCHER, "message", reply)
        if len(steps) >= app_mod.MAX_STEPS or position >= len(replies):
            break
        verdict = replies[position]
        position += 1
        add(VERIFIER, "message", verdict)
        if verdict.strip().upper().startswith("REWORK") and rework_used < app_mod.MAX_REWORK:
            rework_used += 1
            continue
        break

    return Trace(
        run_id=run_id,
        question=run_id.rsplit("-", 1)[0],
        reference_answer="",
        steps=tuple(steps),
        seed_task_id=run_id.rsplit("-", 1)[0],
    )


def survey(traces: list[Trace]) -> dict[str, object]:
    """Per fault type: how many traces, and how many questions, have at least one target."""
    per_fault: dict[str, dict[str, object]] = {}
    for fault in HARD_FAULTS:
        with_target = [t for t in traces if inject.valid_targets(t, fault)]
        questions = {str(t.seed_task_id) for t in with_target}
        per_fault[str(fault)] = {
            "traces_with_a_target": len(with_target),
            "share_of_traces": len(with_target) / len(traces) if traces else 0.0,
            "questions_with_a_target": len(questions),
            "targets_per_trace": (
                sum(len(inject.valid_targets(t, fault)) for t in with_target) / len(with_target)
                if with_target
                else 0.0
            ),
        }
    shapes = Counter(
        "rework" if sum(1 for s in t.steps if s.agent == VERIFIER) > 1 else "no rework"
        for t in traces
    )
    return {
        "n_traces": len(traces),
        "n_questions": len({str(t.seed_task_id) for t in traces}),
        "verifier_turns": dict(shapes),
        "per_fault": per_fault,
    }


def clopper_pearson(successes: int, trials: int) -> tuple[float, float]:
    """An exact 95% interval on a share. Used where the count is tiny and a normal one would lie."""
    from scipy.stats import beta

    low = 0.0 if successes == 0 else float(beta.ppf(0.025, successes, trials - successes + 1))
    high = 1.0 if successes == trials else float(beta.ppf(0.975, successes + 1, trials - successes))
    return low, high


def stable_questions() -> dict[str, int]:
    """How many of the trial's questions would have been **declared stable**, both ways.

    The method and both of its assumptions are `scripts/rq3_regression_rule.py`'s, imported rather
    than repeated: a run "passes" when its answer agrees with its question's modal answer, and the
    answer-less runs are treated **both** as excluded and as failures, which brackets the truth
    because the ledger cannot say which of them were technical failures.

    A seed task is declared stable on `seeds.RUNS_FOR_STABILITY` agreeing runs, so this counts the
    questions whose first three usable runs agree.
    """
    outcomes = flake.load_trial()
    out: dict[str, int] = {}
    for mode in ("exclude", "fail"):
        grouped = flake.by_question(outcomes, answerless=mode)
        out[mode] = sum(
            1
            for answers in grouped.values()
            if len(answers) >= flake.RUNS_FOR_STABILITY
            and len(set(answers[: flake.RUNS_FOR_STABILITY])) == 1
        )
        out[f"{mode}_of"] = len(grouped)
    return out


def reachable(
    result: dict[str, object], *, questions: int, stable_share: float, n_dev: int = 20
) -> dict[str, object]:
    """How many kept traces per fault type `questions` **sampled** questions can supply.

    Four multipliers, in the order the real run applies them, and each named so it can be argued
    with rather than trusted:

    1. `stable_share` — how many sampled questions are **declared stable** (correct on 3 of 3 clean
       runs). Measured from the trial by `stable_questions`, and bracketed, because the ledger
       cannot say which answer-less runs were technical failures.
    2. `n_dev` — 03 §3.2's 20 dev seeds, which build the Fixer and the injector prompts and **never
       reach a reported number**, so they are subtracted before anything else.
    3. the share of clean traces with an eligible target for this fault type (measured here).
    4. 03 §3.4 step 5's **~50% gate survival** — the share of admissible candidates whose fault
       actually breaks the run. ⚠️ Never measured: the gate did not exist until 1 January 2027, so
       this is the spec's own figure and the one number here that is an assumption rather than a
       measurement.
    """
    gate = 0.5
    stable = math.floor(questions * stable_share)
    test_questions = max(0, stable - n_dev)
    out: dict[str, object] = {"stable": stable, "test_questions": test_questions}
    per_fault: dict[str, object] = {}
    for fault, row in result["per_fault"].items():  # type: ignore[union-attr]
        share = float(row["share_of_traces"])  # type: ignore[index]
        per_fault[fault] = {
            "share_of_traces": share,
            "eligible_questions": math.floor(test_questions * share),
            "kept_at_50pc_gate": math.floor(test_questions * share * gate),
        }
    out["per_fault"] = per_fault
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    parser.add_argument(
        "--questions",
        type=int,
        default=300,
        help="how many clean seed questions the real run would sample (03 §3.2: 300)",
    )
    args = parser.parse_args(argv)

    if not DB.is_file():
        print(f"no ledger at {DB}; nothing to read", file=sys.stderr)
        return 1

    traces = [rebuild(run_id, replies) for run_id, replies in sorted(replies_by_run().items())]
    traces = [t for t in traces if t.n_steps]
    result = survey(traces)
    plan = cost.largest_plan_that_fits(RQ3_DAY_USD)
    stable = stable_questions()
    #: Both ends of the stability bracket, because which one holds decides whether the scarcest
    #: eligible fault type reaches the plan's own target.
    supply = {
        mode: reachable(
            result, questions=args.questions, stable_share=stable[mode] / stable[f"{mode}_of"]
        )
        for mode in ("exclude", "fail")
    }
    intervals = {
        fault: clopper_pearson(int(row["traces_with_a_target"]), int(result["n_traces"]))  # type: ignore[index,arg-type]
        for fault, row in result["per_fault"].items()  # type: ignore[union-attr]
    }
    #: The same money and the same number of traces, over four fault types instead of six: the cost
    #: depends on `kept_per_fault x fault_types` and on the trace count, not on the number of rows.
    four = cost.build_plan(
        name="four fault types, 36 kept each",
        seed_questions=288,
        stability_runs=3,
        kept_per_fault=36,
        fault_types=4,
        attribution_cap=144,
        rq3_traces=96,
        retries=cost.paid_call_factor(),
    )
    payload = {
        **result,
        "eligibility_intervals": {f: [round(lo, 5), round(hi, 5)] for f, (lo, hi) in
                                  intervals.items()},
        "stable_questions": stable,
        "supply_at_n_questions": {"questions": args.questions, **supply},
        "quoted_plan": {
            "per_fault": plan.kept_per_fault,
            "rq3_traces": plan.rq3_traces,
            "total_usd": round(plan.total_usd, 4),
            "mde_points": round(plan.mde_points, 1),
        },
        "four_fault_type_plan": {
            "per_fault": 36,
            "rq3_traces": 96,
            "total_usd": round(four.total_usd, 4),
            "mde_points": round(cost.mde_points(96), 1),
        },
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print(f"ResearchDesk trial of {TRIAL_DAY}: {result['n_traces']} runs rebuilt from the ledger, "
          f"{result['n_questions']} questions")
    print(f"Verifier turns per run: {result['verifier_turns']}")
    print(
        f"Questions that would be declared stable: {stable['exclude']} of {stable['exclude_of']} "
        f"with the answer-less runs excluded, {stable['fail']} with them counted as failures"
    )
    print()
    print("DEC-115 eligibility — at least one live MODEL turn after the injected step")
    print(f"{'fault':>6} | {'with a target':>13} | {'share (95% CI)':>24} | {'targets/trace':>13}")
    print("-" * 68)
    for fault, row in result["per_fault"].items():  # type: ignore[union-attr]
        low, high = intervals[fault]
        share = f"{float(row['share_of_traces']):.1%} [{low:.1%}, {high:.1%}]"  # type: ignore[index]
        print(
            f"{fault:>6} | {row['traces_with_a_target']:>13} | "  # type: ignore[index]
            f"{share:>24} | {float(row['targets_per_trace']):>13.2f}"  # type: ignore[index]
        )
    print()
    for mode, label in (("exclude", "answer-less runs EXCLUDED"), ("fail", "counted as FAILURES")):
        block = supply[mode]
        print(
            f"What {args.questions} SAMPLED questions would supply with the {label}: "
            f"{block['stable']} stable, {block['test_questions']} after 03 §3.2's 20 dev seeds, "
            "then this fault type's eligible share and 03 §3.4's ~50% gate survival:"
        )
        for fault, row in block["per_fault"].items():  # type: ignore[union-attr]
            kept = int(row["kept_at_50pc_gate"])  # type: ignore[index]
            print(
                f"  {fault:>4} | eligible questions {row['eligible_questions']:>4} | "  # type: ignore[index]
                f"kept traces {kept:>4} | "
                f"{'reaches' if kept >= QUOTED_PER_FAULT else 'SHORT OF'} {QUOTED_PER_FAULT}, "
                f"{'reaches' if kept >= 36 else 'SHORT OF'} 36"
            )
        print()
    print(
        f"The quoted plan is {plan.kept_per_fault} per fault type over 6 types, "
        f"{plan.rq3_traces} traces, ${plan.total_usd:.4f}, MDE {plan.mde_points:.1f} points."
    )
    print(
        f"Over FOUR fault types at 36 each: 144 kept, 144 diagnosed, 96 traces, "
        f"${four.total_usd:.4f}, MDE {cost.mde_points(96):.1f} points — the same money, the same "
        "traces and the same power, because the cost depends on kept x types and on the trace "
        "count, not on how many rows table T8 has."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
