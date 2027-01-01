"""RQ3's analysis, exactly as DEC-091 fixed it on 24 December 2026 — before any run existed.

DEC-091, restated so the code and the decision cannot drift apart:

* **Unit:** one injected trace. **Primary metric:** share of traces with `fix_pass >= 2` against
  the same for `control_pass >= 2`, **paired on the trace**.
* **Tests:** exact **McNemar** on the paired (fix >= 2, control >= 2) outcomes, plus a **Wilcoxon
  signed-rank** on the 0–3 pass counts. 95% **bootstrap CI over traces** (10,000 resamples, seed
  42) on the difference — the same convention as every other interval in this project.
* **Reported per fault type (F1–F7) and pooled**, as table T8.
* **Success rule:** positive only if the **lower bound of the 95% CI on (fix − control) is above
  0** on the pooled set **and** the regression side-condition below holds. *A positive McNemar p
  with a CI spanning zero is not a pass.*

That last sentence is the whole reason this module exists as code rather than as prose: the rule
reads the **interval**, not the p-value, so a null cannot be published as a win by quoting the
test that happens to be significant.

⛔ **DEC-112, 31 December 2026 — the regression side-condition is replaced, and only it.** DEC-091
said "the regression count <= 1 of 2 clean seeds per patch", and this module read that as
`max(regressions) <= 1`: **one** patch breaking **both** of its clean tasks failed the whole study.
A seed task is only *declared* stable — correct on 3 of 3 clean runs — and
`scripts/rq3_regression_rule.py` measures, from the stored trial calls, that a task which looked
stable on three agreeing runs fails a later run **10.8% [4.5, 20.0]** of the time at the most
generous reading of those calls. At 10.8% a patch breaks both of its clean tasks by luck with
probability 0.0116, so **over 100 patches the old rule fails a study in which no patch caused a
single regression 69.0% of the time** — it tested the harness, not the patches.

**The new side-condition: at most 5% of patches may break both of their clean tasks.** At the same
10.8% flake rate that fires on a clean study **0.12%** of the time. **The main rule is untouched**:
the lower bound of the 95% CI on (fix − control) must still be above 0 on the pooled set, and that
is still what decides the verdict. **Nothing else about DEC-091 moves**, and the new rule is in
force before any RQ3 data exists, which is the only time a rule like this may be changed.

⚠️ **The new rule is not unconditionally safe either**, and `MAX_SHARE_BREAKING_BOTH` is a ceiling
on a *count*, which scales with the flake rate: above a flake rate of about **16.3%** it too
false-alarms more than 5% of the time. The plan is to **measure the flake rate on the day, report
it beside the verdict, and say the regression arm is uninformative** if it is above that — not to
raise the ceiling again.

⛔ **DEC-114, 1 January 2027 — the interval resamples QUESTIONS, not traces.** One clean question
yields up to **six** injected traces, one per hard fault type, and they share a question, a
corpus, a reference answer and whatever makes that question easy or hard. Resampling traces treats
them as six independent observations and makes the interval too narrow — by about the square root
of the traces-per-question ratio. `_paired_bootstrap` therefore resamples **seed tasks** with
replacement and takes every trace of a drawn task, 10,000 resamples at seed 42, which is DEC-025's
convention applied at the right unit. **`n_questions` is reported beside `n`**, because `n` alone
invites exactly the reading this corrects, and **injection is spread over as many questions as
possible** so the two numbers stay as close as the data allows.

**McNemar and Wilcoxon are still reported and they still ignore this grouping.** Both are paired
tests over traces with no random effect for the question, so neither is corrected and neither is
what the verdict reads — DEC-091 already made the interval the decider. Saying so is the point:
a reader who sees `p < 0.001` next to a wide interval is entitled to know which of the two accounts
for the clustering. **Nothing else in DEC-091 or DEC-112 changes.**
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace

import numpy as np

from agentdoctor.researchdesk.verify import TraceOutcome

#: DEC-091 / DEC-025's shared convention.
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 42

#: Below this many pairs there is **no interval**, and the lower bound is reported as the whole
#: range of a paired difference rather than as the point estimate. See `_paired_bootstrap`.
MIN_PAIRS_FOR_AN_INTERVAL = 2

#: DEC-091's thresholds.
PASS_THRESHOLD = 2
#: How many of a patch's two clean seed tasks may fail before that patch is counted as having
#: "broken both". Kept at DEC-091's wording — a patch is a regression when it breaks *more* than
#: this many — but it is no longer a rule about the worst single patch (DEC-112).
MAX_REGRESSIONS = 1
#: DEC-112: the share of patches that may break **both** clean tasks before the side-condition
#: fails. Replaces `max(regressions) <= MAX_REGRESSIONS`, which one unlucky patch could fail.
MAX_SHARE_BREAKING_BOTH = 0.05
#: The flake rate above which the new rule also false-alarms more than 5% of the time, so the
#: regression arm has to be reported as uninformative rather than as a result.
#: `scripts/rq3_regression_rule.py` computes it; it is pinned here so the report and the code
#: cannot drift.
TOLERABLE_FLAKE_RATE = 0.163


@dataclass(frozen=True)
class Interval:
    point: float
    low: float
    high: float
    n: int
    #: DEC-114: how many **different questions** the `n` traces came from. `0` means no mapping was
    #: supplied, in which case the interval resampled traces and does not claim otherwise.
    n_questions: int = 0

    def as_percent(self) -> str:
        return f"{100 * self.point:.1f}% [{100 * self.low:.1f}, {100 * self.high:.1f}]"


@dataclass(frozen=True)
class RQ3Result:
    """One row of table T8 — a fault type, or the pooled set."""

    label: str
    n: int
    fix_rate: float
    control_rate: float
    difference: Interval
    mcnemar_p: float
    wilcoxon_p: float
    regressions: int
    #: DEC-112: how many patches broke **both** of their clean seed tasks, and what share of the
    #: traces that is. The side-condition reads the share, never the worst single patch.
    patches_breaking_both: int
    #: DEC-091's rule with DEC-112's side-condition, applied. Only meaningful on the pooled row.
    meets_success_rule: bool

    @property
    def ci_excludes_zero(self) -> bool:
        return self.difference.low > 0.0

    @property
    def n_questions(self) -> int:
        """DEC-114. `0` when no question mapping was supplied to `analyse`."""
        return self.difference.n_questions

    @property
    def traces_per_question(self) -> float:
        return self.n / self.n_questions if self.n_questions else float("nan")

    @property
    def share_breaking_both(self) -> float:
        """DEC-112's quantity. Zero traces reads as zero, which the verdict handles separately."""
        return self.patches_breaking_both / self.n if self.n else 0.0

    @property
    def meets_regression_rule(self) -> bool:
        """DEC-112: at most 5% of patches may break both of their clean tasks."""
        return self.share_breaking_both <= MAX_SHARE_BREAKING_BOTH


def _paired_bootstrap(
    fix: np.ndarray,
    control: np.ndarray,
    *,
    seed: int = BOOTSTRAP_SEED,
    groups: Sequence[str] | None = None,
) -> Interval:
    """Percentile bootstrap of the paired difference.

    **DEC-114: when `groups` is given it is the seed task of each trace, and the resampling unit is
    the task** — a drawn task contributes every one of its traces. Without it the unit is the trace,
    which is correct only when each question contributed one.
    """
    difference = fix.astype(float) - control.astype(float)
    point = float(difference.mean()) if difference.size else float("nan")
    unique = sorted(set(groups)) if groups is not None else []
    if difference.size < MIN_PAIRS_FOR_AN_INTERVAL:
        #: ⛔ **Found 1 January 2027 by TASK 2's review, and it is the ninth "good-looking result
        #: from nothing".** This returned `low = high = point`, so **one** trace whose fix arm
        #: passed and whose control arm failed came out as
        #: *"PASS … difference 100.0% [100.0, 100.0], lower bound above 0"*. A zero-width interval
        #: on a single observation is not a narrow interval, it is **no interval**, and DEC-091's
        #: rule reads exactly that lower bound. It is reachable: a `repair` step stopped by a
        #: refusal leaves a handful of outcomes on disk and `analyse` reads whatever is there.
        #:
        #: The honest bound on a paired difference of two indicators is its whole range, **[−1,
        #: +1]**, which excludes nothing and therefore passes nothing. The point estimate is kept,
        #: because one pair does estimate something; what it does not do is bound it.
        return Interval(
            point=point,
            low=-1.0,
            high=1.0,
            n=int(difference.size),
            n_questions=len(unique),
        )

    rng = np.random.default_rng(seed)
    if groups is None:
        idx = rng.integers(0, difference.size, size=(BOOTSTRAP_RESAMPLES, difference.size))
        means = difference[idx].mean(axis=1)
    else:
        if len(groups) != difference.size:
            raise ValueError(
                f"{len(groups)} group label(s) for {difference.size} trace(s); every trace needs "
                "the question it came from, or the interval would be computed on the wrong unit"
            )
        #: Index the traces by task once, then draw tasks. A drawn task brings all of its traces,
        #: so a resample has a varying number of traces — which is the point: the information in
        #: the sample is bounded by the number of questions, not by the number of injections.
        by_task: dict[str, list[int]] = {}
        for position, task in enumerate(groups):
            by_task.setdefault(task, []).append(position)
        buckets = [np.asarray(by_task[task], dtype=int) for task in unique]
        draws = rng.integers(0, len(buckets), size=(BOOTSTRAP_RESAMPLES, len(buckets)))
        sizes = {len(bucket) for bucket in buckets}
        if len(sizes) == 1:
            #: **Every question contributed the same number of traces**, which since 1 January 2027
            #: is the design — `injection_schedule` gives each question one fault type before any
            #: gets a second, so in the quoted plan every bucket holds exactly one trace. Drawing
            #: `G` equal-sized buckets and concatenating them is the same thing as indexing a
            #: (G, k) matrix with the same draws, so this is **bit-identical** to the loop below,
            #: on the same RNG stream, and `test_rq3_null_study.py` asserts that rather than
            #: assuming it. It is 170x faster, which is what makes a thousand simulated studies a
            #: test one can actually run.
            matrix = np.stack(buckets)
            means = difference[matrix[draws]].mean(axis=(1, 2))
        else:
            means = np.empty(BOOTSTRAP_RESAMPLES, dtype=float)
            for row in range(BOOTSTRAP_RESAMPLES):
                picked = np.concatenate([buckets[i] for i in draws[row]])
                means[row] = difference[picked].mean()

    return Interval(
        point=point,
        low=float(np.quantile(means, 0.025)),
        high=float(np.quantile(means, 0.975)),
        n=int(difference.size),
        n_questions=len(unique),
    )


def _mcnemar_exact(fix: np.ndarray, control: np.ndarray) -> float:
    """Exact two-sided McNemar on the discordant pairs. 1.0 when there are none."""
    from scipy.stats import binomtest

    b = int(np.sum((fix == 1) & (control == 0)))
    c = int(np.sum((fix == 0) & (control == 1)))
    if b + c == 0:
        return 1.0
    return float(binomtest(b, b + c, 0.5, alternative="two-sided").pvalue)


def _wilcoxon(fix_counts: np.ndarray, control_counts: np.ndarray) -> float:
    """Wilcoxon signed-rank on the 0-3 pass counts. 1.0 when every pair is tied."""
    from scipy.stats import wilcoxon

    difference = fix_counts.astype(float) - control_counts.astype(float)
    if difference.size == 0 or not np.any(difference != 0):
        return 1.0
    return float(wilcoxon(fix_counts, control_counts, zero_method="wilcox").pvalue)


def analyse(
    outcomes: Sequence[TraceOutcome],
    *,
    label: str = "pooled",
    question_of: Mapping[str, str] | None = None,
) -> RQ3Result:
    """One T8 row from a set of per-trace outcomes.

    `question_of` maps a trace's `run_id` to its **seed task** (DEC-114). Supplying it moves the
    bootstrap's resampling unit from the trace to the question, which is the unit the traces are
    actually independent at. Omitting it resamples traces and reports `n_questions = 0` rather than
    claiming a count it cannot support.
    """
    fix = np.array([int(o.fix_repaired) for o in outcomes], dtype=int)
    control = np.array([int(o.control_repaired) for o in outcomes], dtype=int)
    fix_counts = np.array([o.fix_pass for o in outcomes], dtype=int)
    control_counts = np.array([o.control_pass for o in outcomes], dtype=int)
    regressions = sum(o.regressions for o in outcomes)
    # DEC-112. A patch "breaks both" when it fails more than MAX_REGRESSIONS of its clean tasks,
    # which with two clean tasks per patch means both of them. Counted rather than maximised: one
    # unlucky patch out of a hundred is a property of a flaky seed task, not of the Fixer.
    breaking_both = sum(1 for o in outcomes if o.regressions > MAX_REGRESSIONS)

    groups = (
        [question_of.get(o.run_id, o.run_id) for o in outcomes] if question_of is not None else None
    )
    difference = _paired_bootstrap(fix, control, groups=groups)
    result = RQ3Result(
        label=label,
        n=len(outcomes),
        fix_rate=float(fix.mean()) if fix.size else float("nan"),
        control_rate=float(control.mean()) if control.size else float("nan"),
        difference=difference,
        mcnemar_p=_mcnemar_exact(fix, control),
        wilcoxon_p=_wilcoxon(fix_counts, control_counts),
        regressions=regressions,
        patches_breaking_both=breaking_both,
        meets_success_rule=False,
    )
    return replace(
        result,
        meets_success_rule=bool(difference.low > 0.0) and result.meets_regression_rule,
    )


def analyse_by_fault(
    outcomes: Sequence[TraceOutcome], *, question_of: Mapping[str, str] | None = None
) -> list[RQ3Result]:
    """Table T8: one row per fault type that has traces, then the pooled row last."""
    by_fault: dict[str, list[TraceOutcome]] = {}
    for outcome in outcomes:
        by_fault.setdefault(outcome.fault or "unknown", []).append(outcome)
    rows = [
        analyse(group, label=fault, question_of=question_of)
        for fault, group in sorted(by_fault.items())
    ]
    rows.append(analyse(outcomes, label="pooled", question_of=question_of))
    return rows


@dataclass(frozen=True)
class DroppedPair:
    """A trace whose pair DEC-091 §3 drops, because one arm never finished.

    **Dropping is the main rule** and it is not in question: a technical failure is neither a pass
    nor a fail, and keeping one side would bias McNemar towards whichever arm failed less often.
    This record exists so that the drop is *visible* and so the sensitivity analysis below has
    something to put back.

    `fix_pass` / `control_pass` are what the arm that *did* finish achieved, or `None` where it
    never ran either. The arm that failed technically is the one named by `fix_incomplete` or
    `control_incomplete`.
    """

    run_id: str
    fault: str | None
    reason: str
    fix_incomplete: bool = False
    control_incomplete: bool = False
    fix_pass: int | None = None
    control_pass: int | None = None
    regressions: int = 0

    def __post_init__(self) -> None:
        if not (self.fix_incomplete or self.control_incomplete):
            raise ValueError("a dropped pair must name the arm that could not complete")

    @property
    def broken_arm(self) -> str:
        if self.fix_incomplete and self.control_incomplete:
            return "both"
        return "fix" if self.fix_incomplete else "control"


def as_failed_outcome(dropped: DroppedPair) -> TraceOutcome:
    """DEC-107's sensitivity: count a technical failure as a **fail in its own arm**.

    The arm that could not complete scores 0 of 3; the arm that did keeps what it measured, and 0
    where it never ran. This is deliberately the *least* favourable reading of a drop that is still
    coherent, which is the point of a sensitivity analysis — it asks whether the verdict survives
    the worst honest treatment of the runs we do not have.
    """
    return TraceOutcome(
        run_id=dropped.run_id,
        fault=dropped.fault,
        diagnosed_step=-1,
        fix_pass=0 if dropped.fix_incomplete else (dropped.fix_pass or 0),
        control_pass=0 if dropped.control_incomplete else (dropped.control_pass or 0),
        regressions=dropped.regressions,
    )


def sensitivity(
    outcomes: Sequence[TraceOutcome],
    dropped: Sequence[DroppedPair],
    *,
    question_of: Mapping[str, str] | None = None,
) -> list[RQ3Result]:
    """Table T8 again, with every dropped pair put back as a fail in the arm that broke."""
    return analyse_by_fault(
        [*outcomes, *(as_failed_outcome(d) for d in dropped)], question_of=question_of
    )


def reconciled_verdict(
    rows: Sequence[RQ3Result], sensitivity_rows: Sequence[RQ3Result]
) -> str:
    """DEC-107's rule: **if the sensitivity analysis changes the verdict, report NOT ESTABLISHED.**

    A result that holds only when the runs the harness lost are excluded is a result about the
    harness. It is not downgraded to a null — the main analysis is still the main analysis and is
    printed beside this — but it may not be reported as a pass.
    """
    main = next((row for row in rows if row.label == "pooled"), None)
    shadow = next((row for row in sensitivity_rows if row.label == "pooled"), None)
    if main is None or shadow is None:
        return "NO DATA: RQ3 has no pooled row to reconcile."
    if main.n == shadow.n:
        return verdict(rows)
    if main.meets_success_rule == shadow.meets_success_rule:
        return verdict(rows) + (
            f" Sensitivity (DEC-107): putting back the {shadow.n - main.n} dropped pair(s) as a "
            f"fail in the arm that broke gives {shadow.difference.as_percent()} and the same "
            "verdict, so the result does not depend on the drops."
        )
    return (
        f"NOT ESTABLISHED (DEC-107's sensitivity rule): the main analysis says "
        f"{'PASS' if main.meets_success_rule else 'NULL'} on {main.n} pairs with "
        f"{main.difference.as_percent()}, but putting the {shadow.n - main.n} dropped pair(s) back "
        f"as a fail in the arm that broke gives {shadow.difference.as_percent()} and the opposite "
        "verdict. A result that holds only when the lost runs are excluded is a result about the "
        "harness, and is reported as not established rather than as a pass."
    )


def verdict(rows: Sequence[RQ3Result]) -> str:
    """DEC-091's rule in one sentence, read off the **pooled** row's interval.

    Deliberately blunt about the failure case: RQ3 is reported as a null, exactly as RQ2's
    out-of-domain result was, rather than rescued by quoting whichever test came out significant.
    """
    pooled = next((row for row in rows if row.label == "pooled"), None)
    if pooled is None or pooled.n == 0:
        return "NO DATA: RQ3 has no outcomes to analyse."
    if pooled.n < MIN_PAIRS_FOR_AN_INTERVAL:
        #: Said separately from NULL, because "we could not measure it" and "we measured it and it
        #: was zero" are different findings and only one of them is about the Fixer.
        return (
            f"TOO FEW PAIRS: {pooled.n} trace(s) cannot bound a paired difference, so DEC-091's "
            f"rule has nothing to read. The point estimate is {100 * pooled.difference.point:.1f} "
            "points and its interval is the whole range [-100.0, 100.0]. This is not a null and it "
            "is not a pass; it means the study did not finish."
        )
    unit = (
        f"{pooled.n} trace(s) from {pooled.n_questions} question(s)"
        if pooled.n_questions
        else f"{pooled.n} trace(s), with no question mapping, so the interval resampled traces"
    )
    note = (
        f"The 95% interval resamples QUESTIONS (DEC-114), {unit}. McNemar p = "
        f"{pooled.mcnemar_p:.4f} and Wilcoxon p = {pooled.wilcoxon_p:.4f} are reported but "
        "**ignore that grouping** — both are paired tests over traces with no random effect for "
        "the question — and DEC-091's rule reads the interval, not a p-value."
    )
    if pooled.meets_success_rule:
        return (
            f"PASS (DEC-091, regression rule DEC-112): fix {pooled.fix_rate:.1%} against control "
            f"{pooled.control_rate:.1%}, difference {pooled.difference.as_percent()}, lower bound "
            f"above 0, and {pooled.patches_breaking_both} of {pooled.n} patches "
            f"({pooled.share_breaking_both:.1%}) broke both clean seed tasks, within the "
            f"{MAX_SHARE_BREAKING_BOTH:.0%} ceiling. " + note
        )
    reason = (
        "the 95% interval on the difference spans zero"
        if not pooled.ci_excludes_zero
        else (
            f"{pooled.patches_breaking_both} of {pooled.n} patches "
            f"({pooled.share_breaking_both:.1%}) broke both clean seed tasks, over DEC-112's "
            f"{MAX_SHARE_BREAKING_BOTH:.0%} ceiling"
        )
    )
    return (
        f"NULL (DEC-091): fix {pooled.fix_rate:.1%} against control {pooled.control_rate:.1%}, "
        f"difference {pooled.difference.as_percent()} — {reason}. " + note
    )
