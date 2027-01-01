"""The **second** round of RQ3 faults, each reproduced against a real run. $0, no network.

⛔ **Why this file exists and `test_rq3_pipeline_faults.py` was not enough.** That file drives the
five steps on a **mocked desk**: the injector, the gate, the diagnoser, the Fixer and the arms are
plain functions that return what the test wants. Eight further faults survived it, and every one of
them is a fault in what the seams actually *do* — which prompt reached the provider, which seed the
cache was keyed on, whether a live turn was made at all. A mocked desk cannot see any of that, so
every test here drives **`agentdoctor researchdesk …`** or **`Desk.live()`** with
`tests/fake_provider.ScriptedProvider` injected below `LlmClient`, and asserts on
`provider.calls` — the prompts that really left the harness.

The eight, in the order Rehman listed them:

1. the **regression arm was empty** — `verify_trace` replayed the clean task to its own last step,
   so no model call was made and the patch was never applied;
2. the **wrong trace was stored** — `cmd_inject` saved the candidate, whose tail is the *clean*
   run's steps and correct answer, not the replayed failing run 03 §3.4 needs;
3. **control attempt 0 was the cached gate run** — same prefix, same seed, same prompt, so the
   cache returned the run that was kept *because* it was wrong;
4. **too few questions** — every fault type went on the same question, the opposite of DEC-114;
5. **technical failures counted as wrong answers** — `AppResult.technical_failure` was dropped on
   the floor, so `_technical_failure_guard` never fired in the live path;
6. a **budget stop was saved as dropped pairs** — `except Exception` swallowed `BudgetExceeded`,
   `SpendFrozen` and `MissingApiKey` and exited 0;
7. **counts were lost** — the second `inject` call reset tried/rejected/inadmissible to zero;
8. **nothing was left to repair** — a fault in the last step leaves no live turn, so neither arm
   can ever pass (**DEC-115**).
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.fake_provider import Reply, ScriptedProvider
from tests.test_rq3_live_end_to_end import route, wire

from agentdoctor import cli
from agentdoctor.data import db
from agentdoctor.llm.budget import BudgetExceeded
from agentdoctor.llm.providers import MissingApiKey
from agentdoctor.llm.spend_freeze import SpendFrozen
from agentdoctor.researchdesk import desk, inject, replay, seeds, verify
from agentdoctor.researchdesk.fixer import Patch
from agentdoctor.researchdesk.trace import HARD_FAULTS, FaultType


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    """A temporary RQ3 directory, split, report path and database. Nothing touches the repo.

    The same fixture as `test_rq3_live_end_to_end.py`'s, repeated rather than imported: importing a
    fixture is a redefinition at the call site, and a shared one here would couple two files that
    have to be able to fail independently.
    """
    monkeypatch.setattr(desk, "RQ3_DIR", tmp_path / "rq3")
    monkeypatch.setattr(desk, "SPLIT_PATH", tmp_path / "splits" / "rq3_seeds.json")
    monkeypatch.setattr(desk, "HUMAN_CHECK_DIR", tmp_path / "exports" / "check")
    monkeypatch.setattr(desk, "RESULT_PATH", tmp_path / "reports" / "rq3_results.md")
    monkeypatch.setattr(desk, "assert_split_committed", lambda path=None: None)
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    connection = db.connect(tmp_path / "rq3.db")
    yield connection
    connection.close()


#: A patch that makes the fake app answer **wrongly** on a clean task: it puts a second body number
#: in front of whichever agent it is prepended to, and `answer_of` reads contradictory evidence as
#: `unknown`. A patch that breaks a working task is exactly what the regression arm exists to catch.
HARMFUL_PATCH = "Always cross-check your finding against Body 9 before you state it."


def run(*args: str) -> int:
    return cli.main(["researchdesk", *args])


def day_to_inject(
    monkeypatch: pytest.MonkeyPatch,
    connection: Any,
    provider: ScriptedProvider,
    *,
    per_fault: str = "2",
) -> None:
    """`seeds` then both halves of `inject`, through the real command line."""
    wire(monkeypatch, connection, provider)
    assert run("seeds", "--limit", "8") == 0
    assert run("inject", "--limit", per_fault) == 0
    assert run("inject", "--limit", per_fault, "--human-check-done") == 0


def injected_traces() -> list[tuple[Path, dict[str, Any]]]:
    return [
        (path, json.loads(path.read_text(encoding="utf-8")))
        for path in sorted((desk.RQ3_DIR / "injected").rglob("*.json"))
    ]


# ------------------------------------------------------------------ 1. the regression arm


def test_the_regression_arm_re_runs_the_clean_task_live_with_the_patch(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 1.** `verify_trace` called `run(seed, seed.n_steps, patch, 0)`.

    `upto = seed.n_steps` replays **every** turn of the clean trace from storage, so `PrefixClient`
    answers all of them, the live client is never reached, the patch is never applied and the final
    answer is the stored correct one. `regressions` was therefore 0 for every patch, including a
    patch that destroys the app — and DEC-112's side-condition reads that count.

    Three things are asserted, which is what "re-run it live with the patch" means: the provider
    was called, the patch text reached a prompt of the **clean** task, and a harmful patch is
    counted as a regression.
    """
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)

    split, _payload = desk.read_split()
    pool = desk.load_clean_traces(split)
    _path, payload = injected_traces()[0]
    subject = desk.trace_from_dict(payload)
    assert subject.injection is not None

    seams = desk.Desk.live()
    patch = Patch(
        target="agent_prompt", agent="Researcher", patch_text=HARMFUL_PATCH, rationale="r"
    )
    clean_seeds = desk.regression_seeds_for(subject, pool, seed=desk.SELECTION_SEED)
    assert len(clean_seeds) == verify.REGRESSION_SEEDS

    before = len(provider.calls)
    outcome = verify.verify_trace(
        subject, patch, subject.injection.step, seams.replay_run, clean_seeds=clean_seeds
    )
    made = provider.calls[before:]

    assert made, "the arms and the regression check must reach the provider at all"
    for seed_trace in clean_seeds:
        assert any(
            HARMFUL_PATCH in prompt and seed_trace.question in prompt for _model, prompt in made
        ), f"the patch never reached a prompt of the clean task {seed_trace.seed_task_id!r}"
    assert outcome.regressions == len(clean_seeds), (
        "a patch that makes every clean task answer wrongly must be counted as a regression on "
        f"both of its clean tasks, not {outcome.regressions}"
    )


# ------------------------------------------------------------------ 2. which trace is stored


def test_the_stored_injected_trace_is_the_replayed_failing_run(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 2.** `cmd_inject` stored `candidate.trace`.

    A candidate is the clean trace with **one step rewritten**: everything after the injected step
    is still the clean run's, and `final_answer` is still the correct one. 03 §3.4 needs the
    **replayed** failing run — the injected step followed by what the live agents then did — and
    that is the trace the diagnoser and the Fixer have to read. Storing the candidate showed them a
    run that ends correctly and asks them to explain a failure that is not in it.
    """
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)

    stored = injected_traces()
    assert stored, "the day produced no injected traces at all"
    for path, payload in stored:
        trace = desk.trace_from_dict(payload)
        assert payload["final_answer"] == payload["replayed_final_answer"], (
            f"{path.name} stores the candidate's final answer, not the replayed one"
        )
        assert payload["final_answer"] != trace.reference_answer, (
            f"{path.name} stores a run that still answers correctly; the gate kept it as broken"
        )
        tail = [s["content"] for s in payload["steps"] if s["idx"] > payload["injection"]["step"]]
        assert f"ANSWER: {trace.reference_answer}" not in "\n".join(tail), (
            f"{path.name} still carries the clean run's correct ending after the injected step"
        )

    before = len(provider.calls)
    assert run("diagnose") == 0
    prompts = [prompt for _model, prompt in provider.calls[before:]]
    assert prompts, "diagnose made no call"
    for _path, payload in stored:
        ending = f"ANSWER: {desk.trace_from_dict(payload).reference_answer}"
        assert not any(ending in prompt for prompt in prompts), (
            "the diagnoser was shown a trace that ends with the original correct answer"
        )


# ------------------------------------------------------------------ 3. the cached gate run


def test_both_arms_make_three_fresh_provider_runs(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 3.** The gate and control attempt 0 sent byte-identical requests.

    The gate replays to `injected step − 1` with no patch at seed 0; on a correct diagnosis the
    control arm's first attempt replays to exactly the same point, with no patch, at seed 0. The
    cache key is `model | messages | schema | params | seed`, so the cache served the control arm
    the very run that had been **kept because it was wrong**. The control arm then had two real
    tries against the fix arm's three, and every missing try is a try that could not have
    succeeded — the comparison leans towards the fix.
    """
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)

    _path, payload = injected_traces()[0]
    subject = desk.trace_from_dict(payload)
    assert subject.injection is not None
    seams = desk.Desk.live()
    patch = Patch(
        target="agent_prompt", agent="Researcher", patch_text="Cite the title.", rationale="r"
    )

    per_run: list[int] = []

    def counting(trace: Any, upto: int, active: Any, attempt: int) -> replay.ReplayResult:
        before = len(provider.calls)
        result = seams.replay_run(trace, upto, active, attempt)
        per_run.append(len(provider.calls) - before)
        return result

    split, _ = desk.read_split()
    pool = desk.load_clean_traces(split)
    verify.verify_trace(
        subject,
        patch,
        subject.injection.step,
        counting,
        clean_seeds=desk.regression_seeds_for(subject, pool, seed=desk.SELECTION_SEED),
    )

    fix_runs, control_runs = per_run[:3], per_run[3:6]
    assert all(n > 0 for n in fix_runs), f"the fix arm replayed a cached run: {fix_runs}"
    assert all(n > 0 for n in control_runs), (
        f"the control arm replayed a cached run: {control_runs}. Attempt 0 is the gate's own run, "
        "which was kept BECAUSE it answered wrongly, so the control arm has only two real tries."
    )


# ------------------------------------------------------------------ 4. how many questions


def test_injection_uses_one_fault_type_per_question_while_questions_remain(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 4.** The fault loop sat **inside** the trace loop.

    `for trace in traces: for fault in HARD_FAULTS:` gives the first question all six fault types
    before the second question is touched, which is the concentration DEC-114 exists to prevent —
    the advisor's run produced 24 traces from 4 questions. With six test-split questions and two
    kept per fault type, the kept set must span all six questions, not two.
    """
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)

    stored = injected_traces()
    tasks = {payload["seed_task_id"] for _path, payload in stored}
    split, _payload = desk.read_split()
    assert len(tasks) == len(split.test), (
        f"{len(stored)} kept traces came from only {len(tasks)} question(s) of "
        f"{len(split.test)} available: {sorted(tasks)}"
    )

    #: And inside one question, no fault type may be repeated before every question has one.
    first_round: dict[str, str] = {}
    for _path, payload in stored:
        first_round.setdefault(str(payload["seed_task_id"]), str(payload["injection"]["fault"]))
    assert len(set(first_round.values())) > 1, "every question was given the same fault type"


# ------------------------------------------------------------------ 5. technical failures


def empty_then(prompt: str) -> Reply:
    """The route, but the Verifier's answer never arrives — two empties, a TECHNICAL_FAILURE."""
    if "ANSWER:" in prompt and "REWORK:" in prompt:
        return Reply(empty=True)
    return route(prompt)


def test_a_technical_failure_in_the_live_path_is_carried_not_scored_as_wrong(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 5.** `_replay` threw `AppResult.technical_failure` away.

    `run_app` sets `final_answer = None` on a technical failure, and the marker is never a step that
    starts `ANSWER:`, so `replay_with_fault` found no final answer, `is_correct(None, …)` returned
    False and the run was scored as a **wrong answer**. `_technical_failure_guard` looks for the
    marker *in the answer text* and therefore never fired once in the live path — the one path it
    was written for.
    """
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)
    _path, payload = injected_traces()[0]
    subject = desk.trace_from_dict(payload)
    assert subject.injection is not None

    broken = ScriptedProvider(fallback=empty_then)
    wire(monkeypatch, workspace, broken)
    seams = desk.Desk.live()
    result = seams.replay_run(subject, max(subject.injection.step - 1, 0), None, 9)

    assert result.technical_failure is True, (
        "a replay whose agent turn could never be obtained must say so; it is neither a pass nor "
        "a fail (DEC-091 §3)"
    )
    assert result.correct is False


def test_a_technical_failure_at_the_gate_is_a_failed_attempt_and_never_a_kept_trace(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 5, at the gate.** `result.correct` is False for a technical failure too.

    The gate keeps a candidate when the replayed answer is **wrong**. A turn the harness could not
    obtain is not a wrong answer, so a technical failure at the gate kept a trace whose fault has
    never been shown to break anything — and every later step, and every dollar, is spent on it.
    """
    provider = ScriptedProvider(fallback=route)
    wire(monkeypatch, workspace, provider)
    assert run("seeds", "--limit", "8") == 0

    broken = ScriptedProvider(fallback=empty_then)
    wire(monkeypatch, workspace, broken)
    assert run("inject", "--limit", "2", "--human-check-done") == 0

    counts = json.loads((desk.RQ3_DIR / "injection_counts.json").read_text(encoding="utf-8"))
    assert sum(counts["kept"].values()) == 0, (
        f"a gate run that could not obtain a turn kept {counts['kept']} trace(s)"
    )
    assert sum(counts.get("technical_failures", {}).values()) > 0, (
        "a technical failure at the gate must be counted as a failed attempt, not as nothing"
    )


def test_a_technical_failure_in_one_arm_drops_the_pair_with_the_other_arms_real_score(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 5, in the arms.** The drop must name the arm and keep what the other scored."""
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)
    _path, payload = injected_traces()[0]
    subject = desk.trace_from_dict(payload)
    assert subject.injection is not None
    seams = desk.Desk.live()
    patch = Patch(
        target="agent_prompt", agent="Researcher", patch_text="Cite the title.", rationale="r"
    )

    calls = {"n": 0}

    def fail_the_control(trace: Any, upto: int, active: Any, attempt: int) -> replay.ReplayResult:
        calls["n"] += 1
        result = seams.replay_run(trace, upto, active, attempt)
        if active is None and trace.injection is not None:
            return replay.ReplayResult(
                trace=result.trace,
                final_answer=None,
                correct=False,
                live_calls=result.live_calls,
                fault_fired=result.fault_fired,
                replayed=result.replayed,
                technical_failure=True,
            )
        return result

    split, _ = desk.read_split()
    pool = desk.load_clean_traces(split)
    with pytest.raises(verify.ArmTechnicalFailure) as caught:
        verify.verify_trace(
            subject,
            patch,
            subject.injection.step,
            fail_the_control,
            clean_seeds=desk.regression_seeds_for(subject, pool, seed=desk.SELECTION_SEED),
        )
    assert caught.value.arm == "control"
    assert caught.value.fix_pass is not None, "the fix arm finished; its real score is kept"
    assert caught.value.control_pass is None


# ------------------------------------------------------------------ 6. a budget stop


@pytest.mark.parametrize(
    "refusal",
    [
        SpendFrozen("paid call to 'groq' refused: the spend freeze runs until 2027-01-11"),
        BudgetExceeded("this call would take paid spend past the $20 cap"),
        MissingApiKey("GROQ_API_KEY is not in the environment"),
    ],
    ids=["spend-freeze", "budget", "missing-key"],
)
def test_a_refusal_of_ours_stops_the_step_writes_nothing_and_resumes_clean(
    workspace: Any, monkeypatch: pytest.MonkeyPatch, refusal: BaseException
) -> None:
    """⛔ **Problem 6.** `except Exception` in `cmd_repair` caught all three.

    Every remaining trace was written as a dropped pair, the step printed "repaired 0, dropped 40"
    and **exited 0**. The study would then have been analysed — as a table of dropped pairs — and
    the resume would have had nothing left to do, because the drops are artefacts on disk and a
    trace with an artefact is never re-run. A refusal of ours is a decision, not a failure of one
    trace: it stops the step, writes nothing for the traces it did not finish, and resumes.
    """
    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)
    assert run("diagnose") == 0

    stopper = ScriptedProvider(fallback=route, raise_at=1, raises=refusal)
    wire(monkeypatch, workspace, stopper)
    assert run("repair") != 0, "a refusal of ours must not exit 0"
    written = sorted((desk.RQ3_DIR / "outcomes").glob("*.json"))
    assert not written, (
        f"{len(written)} outcome(s) were written for traces that never ran: "
        f"{[p.name for p in written]}"
    )

    survivor = ScriptedProvider(fallback=route)
    wire(monkeypatch, workspace, survivor)
    assert run("repair") == 0, "the step must resume cleanly once the refusal is lifted"
    assert sorted((desk.RQ3_DIR / "outcomes").glob("*.json")), "the resumed step produced outcomes"


def test_a_rate_limit_is_resumable_rather_than_a_permanent_drop(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 6, the other half.** An exhausted 429 became a `TECHNICAL_FAILURE`.

    `LlmClient` retries a 429 eight times and then returns `(None, record)` with `status =
    error_429`; `LedgeredClient` sees a non-ok status and returns the marker; the trace is written
    as a dropped pair and is **never re-run**. Being throttled is not a turn the model refused —
    re-running it later gets it — so it stops the step and leaves the trace to be resumed.
    """
    from agentdoctor.llm.providers import RateLimited

    provider = ScriptedProvider(fallback=route)
    day_to_inject(monkeypatch, workspace, provider)
    assert run("diagnose") == 0

    throttled = ScriptedProvider(
        fallback=route, raise_at=1, raises=RateLimited("429 too many requests", retry_after=0.0)
    )
    wire(monkeypatch, workspace, throttled)
    monkeypatch.setattr("agentdoctor.llm.client.LlmClient.sleep", lambda self, *a, **k: None)
    assert run("repair") != 0, "an exhausted rate limit must not exit 0"
    assert not sorted((desk.RQ3_DIR / "outcomes").glob("*.json")), (
        "a rate limit wrote a permanent dropped pair for a trace that was never run"
    )


# ------------------------------------------------------------------ 7. the counts


def no_rewrite_for_plan_drift(prompt: str) -> Reply:
    """The route, except that F3's rewrite comes back unchanged.

    An unchanged step is a paid attempt that produces nothing: the gate replays it, the answer is
    still right, and the candidate is rejected. That is the case problem 7 made expensive — nothing
    recorded that it had happened, so the next call asked for the same rewrite again.
    """
    if "What to introduce:" in prompt and "sub-question at a wrong but similar entity" in prompt:
        original = prompt.split("The original step:", 1)[-1]
        return Reply(text=original.split("Reply with the rewritten", 1)[0].strip())
    return route(prompt)


def test_injection_counts_accumulate_and_a_rejected_candidate_is_not_paid_for_twice(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 7.** `tried`, `rejected` and `inadmissible` were rebuilt from zero each call.

    `kept` was recovered by counting the artefacts on disk; the other three were
    `dict.fromkeys(keys, 0)`, so the second call to `inject` reported only its own attempts and
    the report said "kept 12 of 12 tried" when 30 had been tried. Worse, nothing recorded that a
    candidate had already been **rejected**, so every resumed call paid the injector again for the
    same rewrite of the same step.
    """
    provider = ScriptedProvider(fallback=no_rewrite_for_plan_drift)
    wire(monkeypatch, workspace, provider)
    assert run("seeds", "--limit", "8") == 0

    assert run("inject", "--limit", "1") == 0
    first = json.loads((desk.RQ3_DIR / "injection_counts.json").read_text(encoding="utf-8"))
    wasted = sum(first["rejected"].values()) + sum(first["inadmissible"].values())
    assert wasted > 0, "the fixture produced no paid attempt that came to nothing"

    assert run("inject", "--limit", "3", "--human-check-done") == 0
    second = json.loads((desk.RQ3_DIR / "injection_counts.json").read_text(encoding="utf-8"))
    for field_name in ("tried", "inadmissible", "rejected"):
        for key in map(str, desk.RQ3_FAULT_TYPES):
            assert second[field_name][key] >= first[field_name][key], (
                f"{field_name}[{key}] fell from {first[field_name][key]} to "
                f"{second[field_name][key]}: the second call reset the count"
            )
    assert sum(second["tried"].values()) > sum(first["tried"].values()), (
        "the second call did more work, so the accumulated `tried` must have grown"
    )

    #: Everything that can be attempted has been attempted, so a third call must cost nothing.
    before = len(provider.calls)
    assert run("inject", "--limit", "3", "--human-check-done") == 0
    assert len(provider.calls) == before, (
        f"a third call re-asked the injector {len(provider.calls) - before} time(s) for candidates "
        "that were already rejected"
    )


# ------------------------------------------------------------------ 8. nothing left to repair


def test_a_fault_in_the_last_step_is_not_an_eligible_target(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """⛔ **Problem 8 / DEC-115.** F5 was *exempted* from the "leave a later step" rule.

    `valid_targets` skipped any step past `n_steps − 1` **unless the fault was F5**, so
    `IGNORED_INPUT` could be injected into the very last step of the trace. Nothing then follows it:
    `replay_through` replays the whole trace, the continuation is empty, the final answer **is** the
    injected one, and both arms answer wrongly on all three attempts for ever. The pair is not hard,
    it is impossible, and it enters T8 as a fault type the Fixer never had a turn to repair.
    """
    provider = ScriptedProvider(fallback=route)
    wire(monkeypatch, workspace, provider)
    assert run("seeds", "--limit", "8") == 0
    split, _payload = desk.read_split()
    clean = desk.load_clean_traces(split)[0]

    for fault in HARD_FAULTS:
        targets = inject.valid_targets(clean, fault)
        assert clean.n_steps not in targets, (
            f"{fault} may be injected into the last step of {clean.run_id!r}; no live model turn "
            "follows it, so neither arm can ever pass (DEC-115)"
        )
        for target in targets:
            assert any(
                step.kind in ("message", "tool_call") for step in clean.steps[target:]
            ), f"{fault} target {target} is followed by no live model turn (DEC-115)"


def test_dec_115s_design_is_the_same_money_traces_and_power_as_the_plan_it_replaces() -> None:
    """The arithmetic of `reports/rq3_eligible_targets.md` §5, pinned so the two cannot drift.

    Four fault types at 36 each is **144 kept, 144 diagnosed, 96 RQ3 traces** — exactly what six at
    24 each was — because the cost depends on `kept x types` and on the trace count, not on how many
    rows table T8 has. Nothing is being bought with the two dropped rows; they were never
    obtainable.
    """
    from agentdoctor.researchdesk import cost

    assert len(desk.RQ3_FAULT_TYPES) == 4
    assert set(desk.RQ3_UNREACHABLE_FAULTS) == {
        FaultType.IGNORED_INPUT,
        FaultType.INCORRECT_VERIFICATION,
    }
    assert desk.RQ3_KEPT_PER_FAULT * len(desk.RQ3_FAULT_TYPES) == 144

    withdrawn = cost.largest_plan_that_fits(desk.RQ3_TOTAL_LIMIT_USD)
    assert (withdrawn.kept_per_fault, withdrawn.rq3_traces) == (24, 96)

    proposed = cost.build_plan(
        name="DEC-115",
        seed_questions=288,
        stability_runs=3,
        kept_per_fault=desk.RQ3_KEPT_PER_FAULT,
        fault_types=len(desk.RQ3_FAULT_TYPES),
        attribution_cap=144,
        rq3_traces=96,
        retries=cost.paid_call_factor(),
    )
    assert proposed.total_usd == pytest.approx(withdrawn.total_usd, abs=1e-9)
    assert proposed.total_usd <= desk.RQ3_TOTAL_LIMIT_USD
    assert round(cost.mde_points(96), 1) == 15.1
    #: The pre-registered fallback if the scarcest type supplies only its pessimistic 29.
    assert round(cost.mde_points(77), 1) == 16.9


def test_an_ineligible_target_is_refused_rather_than_replayed_into_an_empty_continuation(
    workspace: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The same rule at the one seam that can show what it costs: the live gate.

    Asking for the last step by name used to build a candidate; the gate then replayed it and made
    **zero** live calls, because there was nothing left to run.
    """
    provider = ScriptedProvider(fallback=route)
    wire(monkeypatch, workspace, provider)
    assert run("seeds", "--limit", "8") == 0
    split, _payload = desk.read_split()
    clean = desk.load_clean_traces(split)[0]

    with pytest.raises(inject.NoValidTarget):
        inject.build_candidate(
            clean,
            FaultType.IGNORED_INPUT,
            desk.Desk.live().injector,
            step_idx=clean.n_steps,
        )


# ------------------------------------------------------------------ the inject projection


def test_the_inject_projection_prices_the_replay_as_well_as_the_injector(
    workspace: Any, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """⛔ **The "also".** `cmd_inject` priced `attempts` injector calls and nothing else.

    Every attempt now runs the admissibility replay that decides whether the fault broke the run,
    and a replay is ~5.865 **agent** calls. Pricing only the injector understates the step by more
    than three times, and it is `--limit-usd` and the day guard that read that number.
    """
    from agentdoctor.researchdesk import cost

    wire(monkeypatch, workspace, ScriptedProvider(fallback=route))
    assert run("seeds", "--limit", "8") == 0
    split, _payload = desk.read_split()
    traces = tuple(desk.load_clean_traces(split))

    seams, _tally = desk.Desk.live(), None
    projection, _report = desk.cmd_inject(
        seams, traces=traces, kept_per_fault=24, dry_run=True, human_check_done=True
    )
    attempts = 24 * len(desk.RQ3_FAULT_TYPES) * 2
    injector_only = cost.list_price(cost.INJECTOR_MODEL)
    injector_usd = (
        attempts
        * (
            cost.TOKENS_PER_INJECTOR_CALL_IN * injector_only[0]
            + cost.TOKENS_PER_INJECTOR_CALL_OUT * injector_only[1]
        )
        / 1_000_000
    )
    agent_in, agent_out = cost.list_price(cost.AGENT_MODEL)
    replay_usd = (
        attempts
        * cost.CALLS_PER_RUN
        * (cost.TOKENS_PER_AGENT_CALL_IN * agent_in + cost.TOKENS_PER_AGENT_CALL_OUT * agent_out)
        / 1_000_000
    )
    assert projection.paid_usd == pytest.approx(injector_usd + replay_usd, rel=1e-6), (
        f"the inject projection is ${projection.paid_usd:.4f}; the injector alone is "
        f"${injector_usd:.4f} and its replay is ${replay_usd:.4f}"
    )
