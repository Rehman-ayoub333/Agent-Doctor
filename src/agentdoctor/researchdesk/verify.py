"""The re-run verifier (04 §4.3) and the RQ3 outcome it produces. Code, not an LLM.

04 §4.3's protocol, in order: replay the cached prefix to the **diagnosed** step − 1; **keep the
fault active**; fix arm = apply the patch and run 3×; control arm = no patch, 3× from the same
point; regression check = apply the patch to 2 clean seed tasks, 1 run each, and the fix must not
break them. Output per trace: `{fix_pass, control_pass, regressions}`.

**Two things here are the experiment rather than plumbing.**

* **The control is a plain resample, from the same point, with the same live fault.** That is the
  only comparison that separates a real repair from LLM sampling luck — the question
  arXiv:2608.25920 showed most repair work does not answer. A before/after rate would not.
* **The prefix is replayed to the *diagnosed* step minus 1, not the *true* one.** A wrong
  diagnosis therefore produces a re-run from the wrong place, and RQ3 measures the pipeline rather
  than an oracle. Using the true step would quietly hand the experiment the answer.

The success rule itself is DEC-091 and lives in `rq3.py`, so this module cannot be read as deciding
whether RQ3 passed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from agentdoctor.researchdesk.fixer import Patch
from agentdoctor.researchdesk.replay import FaultHook, ReplayResult, hook_for
from agentdoctor.researchdesk.trace import Trace

#: 04 §4.3: three runs per arm, two clean seeds for the regression check.
RUNS_PER_ARM = 3
REGRESSION_SEEDS = 2

#: ⛔ **Problem 3, 1 January 2027 (second round): the arms use seeds THE GATE NEVER USES.**
#:
#: The cache key is `model | messages | schema | params | seed` (`llm/cache.py`). The fault-2 gate
#: replays to `injected step − 1` with **no patch at seed 0**; on a correct diagnosis the control
#: arm's first attempt replays to **exactly the same point, with no patch, at seed 0**. Byte for
#: byte the same request — so the cache served the control arm the run that had been **kept because
#: it answered wrongly**. The control arm then had two real tries against the fix arm's three, and
#: a try that never happened is a try that could not have succeeded: the difference the success
#: rule reads leans towards the fix.
#:
#: The three ranges below are disjoint and none of them is 0, so no arm run can be served a cached
#: gate run, a cached clean run (seed sampling uses 0…`RUNS_FOR_STABILITY − 1`), or the other arm's.
GATE_SEED = 0
FIX_SEED_BASE = 1
CONTROL_SEED_BASE = FIX_SEED_BASE + RUNS_PER_ARM
REGRESSION_SEED_BASE = CONTROL_SEED_BASE + RUNS_PER_ARM

#: A run of the app from a replayed prefix. Returns whether the final answer was correct.
#: `patch` is None for the control arm. Supplied by the caller so this module makes no model call.
RunFn = Callable[[Trace, int, Patch | None, int], ReplayResult]


@dataclass(frozen=True)
class TraceOutcome:
    """04 §4.3's per-trace output, plus what it took to produce it."""

    run_id: str
    fault: str | None
    diagnosed_step: int
    fix_pass: int
    control_pass: int
    regressions: int
    #: Every arm run must have had the fault active. Recorded per run so a zero is visible.
    fault_fired: tuple[int, ...] = ()

    @property
    def fix_repaired(self) -> bool:
        """DEC-091's per-trace outcome: at least 2 of 3."""
        return self.fix_pass >= 2

    @property
    def control_repaired(self) -> bool:
        return self.control_pass >= 2


class FaultWasDisabled(RuntimeError):
    """An arm run completed without the fault firing. The comparison would be meaningless."""


class ArmTechnicalFailure(RuntimeError):
    """A run in one arm could never be obtained. DEC-091 §3: neither a pass nor a fail.

    ⛔ **Problem 5, 1 January 2027 (second round).** `desk._technical_failure_guard` looked for the
    app's marker **inside the final answer text**, and in the live path there is no such text:
    `run_app` returns `final_answer = None` on a technical failure, so the guard never fired once
    and the run was scored as a wrong answer. It is raised here instead, from the flag
    `ReplayResult` now carries, and it names **which arm** broke and **what the other one scored** —
    because a drop that cannot say which side is missing cannot be put back by the sensitivity
    analysis either.
    """

    def __init__(
        self,
        arm: str,
        *,
        fix_pass: int | None = None,
        control_pass: int | None = None,
        attempt: int | None = None,
        run_id: str | None = None,
    ) -> None:
        super().__init__(
            f"TECHNICAL_FAILURE in the {arm} arm"
            + (f" of {run_id!r}" if run_id else "")
            + (f" on attempt {attempt}" if attempt is not None else "")
            + ": a turn could never be obtained, so this pair is neither a pass nor a fail"
        )
        self.arm = arm
        self.fix_pass = fix_pass
        self.control_pass = control_pass
        self.attempt = attempt


def verify_trace(
    trace: Trace,
    patch: Patch,
    diagnosed_step: int,
    run: RunFn,
    *,
    clean_seeds: Sequence[Trace] = (),
    runs_per_arm: int = RUNS_PER_ARM,
) -> TraceOutcome:
    """Run both arms from the diagnosed step − 1 and count passes.

    Raises `FaultWasDisabled` if any arm run finishes without the injection hook firing, which is
    the failure mode 04 §4.3 warns about and the one that would silently invert the result, and
    `ArmTechnicalFailure` if a turn in either arm — or in the regression check — could never be
    obtained at all.
    """
    if trace.injection is None:
        raise ValueError(f"{trace.run_id!r} carries no injection; there is nothing to verify")
    upto = max(diagnosed_step - 1, 0)

    fired: list[int] = []

    injected_step = trace.injection.step
    scored: dict[str, int] = {}

    def arm(active_patch: Patch | None, *, name: str, seed_base: int) -> int:
        passes = 0
        for attempt in range(runs_per_arm):
            result = run(trace, upto, active_patch, seed_base + attempt)
            fired.append(result.fault_fired)
            #: ⛔ **Problem 5.** Checked **before** the fault guard and before scoring: a run the
            #: harness never obtained cannot be asked whether the fault fired in it, and it is not
            #: a failed repair. The arm that already finished keeps its real count.
            if result.technical_failure:
                raise ArmTechnicalFailure(
                    name,
                    fix_pass=scored.get("fix"),
                    control_pass=scored.get("control"),
                    attempt=attempt,
                    run_id=trace.run_id,
                )
            #: The guard has to cover the **continuation**, not just the replayed prefix. 04 §4.3
            #: replays to the *diagnosed* step minus 1, which on a correct diagnosis stops one
            #: step BEFORE the injected one - so in the normal case the fault fires while the run
            #: continues, not while it replays. An earlier version of this check only looked at
            #: the prefix and therefore passed every real run without testing anything.
            reached = result.trace.n_steps >= injected_step
            if reached and result.fault_fired == 0:
                raise FaultWasDisabled(
                    f"{trace.run_id!r}: the run reached step {result.trace.n_steps} >= the "
                    f"injected step {injected_step} (replayed to {upto}) but the fault never "
                    f"fired on attempt {attempt}; this arm would be a clean run"
                )
            passes += int(result.correct)
        return passes

    fix_pass = arm(patch, name="fix", seed_base=FIX_SEED_BASE)
    scored["fix"] = fix_pass
    control_pass = arm(None, name="control", seed_base=CONTROL_SEED_BASE)
    scored["control"] = control_pass

    #: ⛔ **Problem 1, 1 January 2027 (second round): `upto` is 0, not `seed.n_steps`.**
    #:
    #: `run(seed, seed.n_steps, patch, 0)` replayed **every** turn of the clean trace out of
    #: storage. `PrefixClient` answered all of them, the live client was never reached, the patch
    #: was therefore never applied to anything, and the final answer was the stored correct one —
    #: so `regressions` was 0 for every patch, including a patch that destroys the app. A nonsense
    #: patch passed, and DEC-112's side-condition reads exactly this count.
    #:
    #: The clean task is re-run **live from the start** with the patch in force, which is what 04
    #: §4.3's "apply the patch to 2 clean seed tasks, 1 run each" says. The seeds are
    #: `REGRESSION_SEED_BASE` onwards so nothing is served from a cached clean run either.
    regressions = 0
    for position, seed in enumerate(list(clean_seeds)[:REGRESSION_SEEDS]):
        outcome = run(seed, 0, patch, REGRESSION_SEED_BASE + position)
        if outcome.technical_failure:
            raise ArmTechnicalFailure(
                "regression",
                fix_pass=fix_pass,
                control_pass=control_pass,
                attempt=position,
                run_id=seed.run_id,
            )
        regressions += int(not outcome.correct)

    return TraceOutcome(
        run_id=trace.run_id,
        fault=str(trace.injection.fault),
        diagnosed_step=diagnosed_step,
        fix_pass=fix_pass,
        control_pass=control_pass,
        regressions=regressions,
        fault_fired=tuple(fired),
    )


def clean_hook(trace: Trace) -> FaultHook | None:
    """A hook with the fault switched **off**, for the regression check only.

    Named and separate so that disabling the fault is always an explicit, greppable act. Nothing
    in the fix or control arm may use it.
    """
    hook = hook_for(trace)
    if hook is None:
        return None
    return FaultHook(step=hook.step, content=hook.content, active=False)
