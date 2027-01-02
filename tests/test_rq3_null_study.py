"""Would RQ3 report a win when the fix does nothing? **Simulated studies, $0, no network.**

This is TASK 2's question, asked of the whole path rather than of one function: *could this give a
good-looking result when the fix does nothing?* The eight faults of the second round were each a
place where the answer was yes —

* the **regression arm** scored 0 for a patch that destroys the app, so DEC-112's side-condition
  passed on nothing (problem 1);
* the **control arm's first attempt was the cached gate run**, which had been kept *because* it was
  wrong, leaving the control two real tries against the fix's three (problem 3);
* a **technical failure** was scored as a wrong answer in whichever arm hit it (problem 5);
* a **fault in the last step** contributed a guaranteed 0 to both arms for ever (problem 8).

None of those is a statistical question, and none is what this file tests. What is left once they
are fixed is: **given two arms that differ only by a patch, how often does the success rule fire
when the patch changes nothing?** DEC-091 reads the lower bound of a 95% percentile bootstrap, so
the answer should be **2.5% or less** — one-sided, because the rule only fires upwards.

**What is real here and what is simulated.** The `RunFn` is a coin flip: it ignores the trace, the
prefix and the patch text, and returns `correct` with a fixed probability. **Everything above it is
the production code** — `verify.verify_trace` runs both arms and the regression check with the real
seed ranges and the real pass thresholds, and `rq3.analyse_by_fault`, `rq3.sensitivity` and
`rq3.verdict` are the functions the report is written from, at DEC-025's 10,000 resamples and seed
42, resampling questions per DEC-114.

**What this deliberately does not test**, because `test_rq3_live_faults_round2.py` does it against a
real provider: whether the two arms really make independent draws. A coin flip cannot notice a cache
hit. The one structural property that the arms' independence rests on — that the gate's seed is in
neither arm's range — is asserted here as well, from the seeds `verify_trace` actually passes.

⏱️ **This file takes about seven minutes**, which is most of the test suite's running time and is
deliberate: six of its cases are a thousand whole studies each, at DEC-025's 10,000 bootstrap
resamples, and a cheaper version would be a different measurement.

🐢 **It carries the `slow` marker, so a bare `uv run pytest` skips it** (2 January 2027). It is
still the test that licenses spending the RQ3 budget, so it is **not** optional where that matters:
CI runs `-m "not live"`, which selects it, and every freeze / FINISH check runs the same command.
The marker exists so that seven minutes is not charged to every unrelated edit; run it here with
`uv run pytest -m slow` or `uv run pytest -m "not live"`.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
import pytest

from agentdoctor.researchdesk import desk, replay, rq3, verify
from agentdoctor.researchdesk.fixer import Patch
from agentdoctor.researchdesk.trace import Injection, Label, Step, Trace

# Seven minutes of simulated studies: deselected by `pyproject.toml`'s addopts, selected by CI and
# by every freeze check, both of which run `-m "not live"`. See this file's docstring.
pytestmark = pytest.mark.slow

#: DEC-115's design: 96 RQ3 traces over four fault types, one question each.
N_TRACES = 96
#: Enough studies to tell 2.5% from 5% (at a true 2.5% the standard error is 0.49 points), and few
#: enough that the file runs in well under a minute.
N_STUDIES = 1_000
#: DEC-112's measured flake rate: a task that looked stable on three agreeing runs fails a later
#: one 10.8% of the time. The regression arm is simulated at that rate, so the side-condition is
#: exercised by the thing it was sized against rather than by a clean harness.
FLAKE = 0.108

PATCH = Patch(
    target="agent_prompt", agent="Researcher", patch_text="Cite the title.", rationale="r"
)


def injected_trace(index: int) -> Trace:
    """A three-step injected trace. Only its shape is read: the arms are a coin flip."""
    steps = (
        Step(idx=1, agent="Planner", kind="message", content=f"plan {index}"),
        Step(idx=2, agent="Researcher", kind="message", content=f"FOUND: [P] finding {index}"),
        Step(idx=3, agent="Verifier-Writer", kind="message", content=f"ANSWER: {index}"),
    )
    return Trace(
        run_id=f"sim-{index}",
        question=f"question {index}?",
        reference_answer=str(index),
        steps=steps,
        final_answer=str(index),
        label=Label(agent="Researcher", step=2, mode="F1"),
        injection=Injection(
            fault=desk.RQ3_FAULT_TYPES[index % len(desk.RQ3_FAULT_TYPES)],
            step=2,
            original_content="clean",
            injected_content=f"FOUND: [P] finding {index}",
        ),
        seed_task_id=f"task-{index}",
    )


CLEAN_SEEDS = tuple(
    Trace(
        run_id=f"clean-{i}",
        question=f"clean question {i}?",
        reference_answer=str(i),
        steps=(Step(idx=1, agent="Planner", kind="message", content="plan"),),
        final_answer=str(i),
        seed_task_id=f"clean-task-{i}",
    )
    for i in range(verify.REGRESSION_SEEDS)
)


@dataclass
class CoinFlip:
    """A `verify.RunFn` whose answer is a coin flip. The patch changes only which coin.

    `seeds_seen` records every seed `verify_trace` passed, which is how the arms' independence is
    checked without a provider: the gate's seed must appear in neither arm.
    """

    rng: np.random.Generator
    p_fix: float
    p_control: float
    p_regression_break: float

    def __post_init__(self) -> None:
        self.seeds_seen: list[tuple[str, int]] = []

    def __call__(
        self, trace: Trace, upto: int, patch: Patch | None, attempt: int
    ) -> replay.ReplayResult:
        if trace.injection is None:  # the regression check, on a clean task
            self.seeds_seen.append(("regression", attempt))
            correct = self.rng.random() >= self.p_regression_break
        else:
            self.seeds_seen.append(("fix" if patch is not None else "control", attempt))
            p = self.p_fix if patch is not None else self.p_control
            correct = self.rng.random() < p
        return replay.ReplayResult(
            trace=trace,
            final_answer=trace.reference_answer if correct else "something else",
            correct=correct,
            live_calls=1,
            #: The injected step is inside every simulated run, so the fault guard expects it to
            #: have fired; a clean task carries no injection and no hook.
            fault_fired=1 if trace.injection else 0,
            replayed=upto,
        )


def one_study(
    rng: np.random.Generator, *, p_fix: float, p_control: float, n_traces: int = N_TRACES
) -> tuple[bool, float, CoinFlip]:
    """One whole study, through the **real** arms and the **real** analysis. Returns (PASS, Δ)."""
    run = CoinFlip(rng=rng, p_fix=p_fix, p_control=p_control, p_regression_break=FLAKE)
    outcomes = [
        verify.verify_trace(
            injected_trace(i), PATCH, 2, run, clean_seeds=CLEAN_SEEDS
        )
        for i in range(n_traces)
    ]
    #: DEC-114: one trace per question, which is what `injection_schedule` now produces.
    questions = {o.run_id: f"task-{i}" for i, o in enumerate(outcomes)}
    #: **The pooled row, not the whole of T8.** DEC-091's success rule reads the pooled row and
    #: nothing else, and `analyse_by_fault` builds that row by calling exactly this — so this is the
    #: same function on the same input, five times cheaper, which is the difference between a
    #: thousand simulated studies and five thousand bootstraps nobody reads.
    #: `test_the_pooled_row_is_the_same_whichever_way_it_is_asked_for` pins the equivalence.
    pooled = rq3.analyse(outcomes, label="pooled", question_of=questions)
    assert pooled.n == n_traces and pooled.n_questions == n_traces
    return pooled.meets_success_rule, pooled.difference.point, run


def test_the_pooled_row_is_the_same_whichever_way_it_is_asked_for() -> None:
    """`analyse_by_fault(...)`'s pooled row **is** `analyse(..., label="pooled")`.

    The simulations below call the second because it is five times cheaper; this is why that is a
    shortcut and not a different test.
    """
    rng = np.random.default_rng(11)
    run = CoinFlip(rng=rng, p_fix=0.4, p_control=0.3, p_regression_break=FLAKE)
    outcomes = [
        verify.verify_trace(injected_trace(i), PATCH, 2, run, clean_seeds=CLEAN_SEEDS)
        for i in range(N_TRACES)
    ]
    questions = {o.run_id: f"task-{i}" for i, o in enumerate(outcomes)}
    rows = rq3.analyse_by_fault(outcomes, question_of=questions)
    assert [row.label for row in rows[:-1]] == sorted(str(f) for f in desk.RQ3_FAULT_TYPES)
    assert rows[-1] == rq3.analyse(outcomes, label="pooled", question_of=questions)


# ------------------------------------------------------------------ the null


@pytest.mark.parametrize("p", [0.20, 0.35, 0.50])
def test_the_pass_rate_under_the_null_is_at_most_two_and_a_half_percent(p: float) -> None:
    """**The null test.** The patch does nothing; both arms succeed by chance at the same rate.

    Swept over three per-run success rates rather than one, because the rule's behaviour depends on
    where the pass-count distribution sits: RQ3 has never run, so the control arm's per-run success
    rate is not known, and a false-positive rate quoted at one value of it would be a number about
    the value, not about the rule.

    The bound is **one-sided**: DEC-091's rule fires only when the lower bound of the 95% interval
    is above 0, so the rate to compare against is 2.5%, not 5%. A small allowance is added for the
    simulation's own noise — at a true 2.5% over 1,000 studies the standard error is 0.49 points —
    and the measured rate is printed either way, because the number is the point of the test.
    """
    rng = np.random.default_rng(20270101)
    passes = 0
    for _ in range(N_STUDIES):
        verdict_passes, _difference, _run = one_study(rng, p_fix=p, p_control=p)
        passes += int(verdict_passes)
    rate = passes / N_STUDIES
    print(f"NULL at p={p:.2f}: PASS in {passes} of {N_STUDIES} simulated studies = {rate:.2%}")
    #: 2.5% plus three standard errors of the simulation itself (0.49 points each).
    assert rate <= 0.025 + 3 * math.sqrt(0.025 * 0.975 / N_STUDIES), (
        f"the success rule fired on {rate:.2%} of studies in which the patch did nothing; "
        "DEC-091 reads a one-sided 2.5% lower bound, so anything materially above that means the "
        "interval is too narrow for the unit it is computed on"
    )


def test_the_null_also_holds_when_the_analysis_resamples_traces_rather_than_questions() -> None:
    """The same null with no question mapping, which is the reading DEC-114 corrected.

    Included so the two are comparable: with **one trace per question** the two resampling units
    coincide, and this shows it — the penalty DEC-114 pays is zero when injection is spread, and it
    is only a concentrated design that the trace-level interval flatters.
    """
    rng = np.random.default_rng(20270101)
    passes = 0
    for _ in range(N_STUDIES):
        run = CoinFlip(rng=rng, p_fix=0.35, p_control=0.35, p_regression_break=FLAKE)
        outcomes = [
            verify.verify_trace(injected_trace(i), PATCH, 2, run, clean_seeds=CLEAN_SEEDS)
            for i in range(N_TRACES)
        ]
        pooled = rq3.analyse(outcomes, label="pooled")
        assert pooled.n_questions == 0, "no mapping was supplied, and the row must say so"
        passes += int(pooled.meets_success_rule)
    rate = passes / N_STUDIES
    print(f"NULL, trace-level interval: PASS in {passes} of {N_STUDIES} = {rate:.2%}")
    assert rate <= 0.025 + 3 * math.sqrt(0.025 * 0.975 / N_STUDIES)


# ------------------------------------------------------------------ and when the fix works


def test_a_fix_that_really_helps_is_found() -> None:
    """**The power test.** A null test alone is passed by a rule that never fires at all.

    The effect is 34 points on the primary metric — a per-run success rate of 0.50 in the fix arm
    against 0.25 in the control gives 50.0% against 15.6% of traces repaired on DEC-091's 2-of-3
    rule — which is comfortably above the design's extrapolated 15.1-point smallest detectable
    effect, so a study of 96 traces should find it nearly every time.
    """
    rng = np.random.default_rng(20270102)
    passes = 0
    differences: list[float] = []
    for _ in range(N_STUDIES):
        verdict_passes, difference, _run = one_study(rng, p_fix=0.50, p_control=0.25)
        passes += int(verdict_passes)
        differences.append(difference)
    rate = passes / N_STUDIES
    print(
        f"REAL EFFECT (p_fix 0.50 vs control 0.25): PASS in {passes} of {N_STUDIES} = {rate:.2%}, "
        f"mean difference {np.mean(differences):.1%}"
    )
    assert rate >= 0.95, (
        f"a 34-point effect was found in only {rate:.2%} of studies; the design claims a smallest "
        "detectable effect of 15.1 points at 80% power, so this is not a power problem but a rule "
        "that does not fire"
    )
    #: And the thing it finds is the thing that is there, not merely *something*.
    assert 0.30 <= float(np.mean(differences)) <= 0.38


def test_an_effect_at_the_claimed_detection_floor_is_found_about_as_often_as_claimed() -> None:
    """At ~15 points the design claims ~80% power. This checks the claim is not wildly wrong.

    ⚠️ **The 15.1-point figure is an extrapolation of DEC-091's pre-registered power table at
    ψ = 0.3**, which has never been measured — so this asserts a **band**, not a value. Its job is
    to catch a floor that is out by a factor, not to re-derive the table.
    """
    rng = np.random.default_rng(20270103)
    #: 0.42 against 0.30 per run is 15.1 points of repaired traces on the 2-of-3 rule.
    passes = sum(
        int(one_study(rng, p_fix=0.42, p_control=0.30)[0]) for _ in range(N_STUDIES // 2)
    )
    rate = passes / (N_STUDIES // 2)
    print(f"AT THE FLOOR (~15 points): PASS in {passes} of {N_STUDIES // 2} = {rate:.2%}")
    assert 0.35 <= rate <= 0.95, (
        f"power at the claimed floor is {rate:.2%}; the pre-registered table says about 80%, and a "
        "figure far outside this band means the floor in the plan is not the floor in the code"
    )


# ------------------------------------------------------------------ the structural properties


def test_the_arms_use_seeds_the_gate_never_uses() -> None:
    """Problem 3's fix, asserted from the seeds `verify_trace` really passes.

    A coin flip cannot see a cache hit, so this is the part of the arms' independence that is
    checkable here: the gate replays at `GATE_SEED`, and if either arm's first attempt also used it
    the cache would serve that arm the run the gate kept **because it answered wrongly**.
    """
    rng = np.random.default_rng(7)
    run = CoinFlip(rng=rng, p_fix=0.4, p_control=0.4, p_regression_break=FLAKE)
    verify.verify_trace(injected_trace(0), PATCH, 2, run, clean_seeds=CLEAN_SEEDS)

    by_arm: dict[str, list[int]] = {}
    for arm, seed in run.seeds_seen:
        by_arm.setdefault(arm, []).append(seed)
    assert by_arm["fix"] == [1, 2, 3]
    assert by_arm["control"] == [4, 5, 6]
    assert by_arm["regression"] == [7, 8]
    for arm, seeds in by_arm.items():
        assert verify.GATE_SEED not in seeds, f"the {arm} arm reuses the gate's seed"
    assert len({seed for seeds in by_arm.values() for seed in seeds}) == 8, (
        "every run of the day must be a different sample, or two of them are one run counted twice"
    )


def test_one_lucky_pair_is_not_a_pass() -> None:
    """⛔ **The ninth "good-looking result from nothing", found by this review.**

    `_paired_bootstrap` returned `low = high = point` for fewer than two pairs, so **one** trace
    whose fix arm passed and whose control arm failed came out as *"PASS … difference 100.0%
    [100.0, 100.0], lower bound above 0"* — DEC-091's rule reads exactly that lower bound. A
    zero-width interval on a single observation is not a narrow interval, it is no interval.

    It is reachable rather than theoretical: a `repair` step stopped by a refusal leaves a handful
    of outcomes on disk and `analyse` reads whatever is there.
    """
    one = [
        verify.TraceOutcome(
            run_id="r", fault="F1", diagnosed_step=2, fix_pass=3, control_pass=0, regressions=0
        )
    ]
    row = rq3.analyse(one, question_of={"r": "q"})
    assert row.difference.low == -1.0 and row.difference.high == 1.0
    assert row.ci_excludes_zero is False
    assert row.meets_success_rule is False
    verdict = rq3.verdict([row])
    assert verdict.startswith("TOO FEW PAIRS"), verdict
    assert "not a null and it is not a pass" in verdict

    #: Two pairs is where an interval starts, and it had better not exclude zero on two either.
    two = [*one, replace(one[0], run_id="r2", fix_pass=0, control_pass=3)]
    row2 = rq3.analyse(two, question_of={"r": "q", "r2": "q2"})
    assert row2.n == 2 and row2.ci_excludes_zero is False


def test_the_question_bootstrap_is_bit_identical_to_the_loop_it_replaced() -> None:
    """`_paired_bootstrap`'s equal-bucket fast path, proved rather than assumed.

    Drawing `G` equal-sized buckets and concatenating them is the same operation as indexing a
    `(G, k)` matrix with the same draws, on the same RNG stream — so the vectorised path must give
    **the same floats**, not merely the same distribution. It is 170x faster, which is what makes a
    thousand simulated studies runnable; a speed-up that moved the number would not be one.
    """
    rng = np.random.default_rng(3)
    fix = rng.integers(0, 2, size=60)
    control = rng.integers(0, 2, size=60)
    difference = fix.astype(float) - control.astype(float)

    for per_question in (1, 2, 3):
        groups = [f"q{i // per_question}" for i in range(60)]
        fast = rq3._paired_bootstrap(fix, control, groups=groups)

        by_task: dict[str, list[int]] = {}
        for position, task in enumerate(groups):
            by_task.setdefault(task, []).append(position)
        unique = sorted(set(groups))
        buckets = [np.asarray(by_task[task], dtype=int) for task in unique]
        loop_rng = np.random.default_rng(rq3.BOOTSTRAP_SEED)
        draws = loop_rng.integers(0, len(buckets), size=(rq3.BOOTSTRAP_RESAMPLES, len(buckets)))
        means = np.empty(rq3.BOOTSTRAP_RESAMPLES, dtype=float)
        for row in range(rq3.BOOTSTRAP_RESAMPLES):
            means[row] = difference[np.concatenate([buckets[i] for i in draws[row]])].mean()

        assert fast.low == float(np.quantile(means, 0.025))
        assert fast.high == float(np.quantile(means, 0.975))
        assert fast.n_questions == 60 // per_question
