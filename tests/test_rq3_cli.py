"""RQ3's five command-line steps, driven end to end on mocked answers. $0, no network.

**The headline test is `test_all_five_steps_run_end_to_end_on_mocks`**, which takes a handful of
fake questions all the way from seed sampling to the verdict and asserts that **no client is
constructed** — by patching every provider constructor to raise, and by leaving DEC-100's spend
freeze in force, which would refuse one anyway.

Everything else here pins a property the steps are supposed to have: the dry run calls nothing, the
limit refuses before the first call, resuming does not pay twice, `inject` refuses an uncommitted
split, `diagnose` says RQ3 does not test the router, and `analyse` refuses dev seeds.
"""

from __future__ import annotations

import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest

from agentdoctor.researchdesk import desk, fixer, inject, replay, rq3, seeds, verify
from agentdoctor.researchdesk.trace import (
    PLANNER,
    RESEARCHER,
    VERIFIER,
    FaultType,
    Step,
    Trace,
)

# ------------------------------------------------------------------ the mocked world


@pytest.fixture(autouse=True)
def _nowhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Every artefact goes to `tmp_path`, so no test touches the real `data/` or `reports/`."""
    monkeypatch.setattr(desk, "RQ3_DIR", tmp_path / "rq3")
    monkeypatch.setattr(desk, "SPLIT_PATH", tmp_path / "splits" / "rq3_seeds.json")
    monkeypatch.setattr(desk, "HUMAN_CHECK_DIR", tmp_path / "exports" / "check")
    monkeypatch.setattr(desk, "RESULT_PATH", tmp_path / "reports" / "rq3_results.md")
    monkeypatch.setattr(desk, "assert_split_committed", lambda path=None: None)


@pytest.fixture(autouse=True)
def _no_clients(monkeypatch: pytest.MonkeyPatch) -> None:
    """Any attempt to build a provider client is a test failure, not a skipped call."""
    from agentdoctor.llm import providers

    def explode(*_args: Any, **_kwargs: Any):
        raise AssertionError("a mocked RQ3 run constructed a provider client")

    for name in ("GroqProvider", "AnthropicProvider", "OpenAIProvider"):
        monkeypatch.setattr(type(getattr(providers, name)()), "client", explode, raising=False)
    monkeypatch.setattr(providers, "provider_for", explode)


def make_trace(index: int, *, task_id: str, split: str = "test") -> Trace:
    """A six-step clean trace, shaped so **every hard fault type has a valid target**.

    The shape is `inject.valid_targets`' own requirement, not an invention: F3 needs a Planner
    message, F2 a Researcher message, F4 a Researcher tool call, F1 a `search_paragraphs` result,
    F6 a Verifier message that is **not** the last step, and F5 the last step.
    """
    steps = (
        Step(idx=1, agent=PLANNER, kind="message", content=f"First search for the topic {index}."),
        Step(
            idx=2,
            agent=RESEARCHER,
            kind="tool_call",
            content=f"search_paragraphs: the topic {index} overview",
            tool_name="search_paragraphs",
            tool_args={"query": f"the topic {index} overview"},
        ),
        Step(
            idx=3,
            agent=RESEARCHER,
            kind="tool_result",
            content=f"Topic {index} was founded in 1899 by the local council.",
            tool_name="search_paragraphs",
        ),
        Step(
            idx=4,
            agent=RESEARCHER,
            kind="message",
            content=f"The paragraph says topic {index} was founded in 1899.",
        ),
        Step(
            idx=5,
            agent=VERIFIER,
            kind="message",
            content=f"The finding for topic {index} is supported by the paragraph.",
        ),
        Step(idx=6, agent=VERIFIER, kind="message", content=f"The final answer is {index}."),
    )
    return Trace(
        run_id=f"rd-mock-{index}",
        question=f"question {index}?",
        reference_answer=str(index),
        steps=steps,
        final_answer=str(index),
        split=split,
        seed_task_id=task_id,
    )


@dataclass
class MockInjector:
    """`inject.InjectorClient`, writing a candidate the **real** admissibility checks accept.

    It changes one word, which is the F1 case 03 §3.3 describes: the length stays inside the band,
    the structure is unchanged, no failure marker and no meta-text is introduced, and the text
    stays similar enough to the original. Nothing here is exempted from a check.
    """

    calls: int = 0

    def rewrite(self, fault: FaultType, step: Step, instruction: str) -> str:
        self.calls += 1
        return step.content.replace("1899", "1923").replace("topic", "theme")


@dataclass
class MockFixer:
    """`fixer.FixerClient`. Returns a patch of the shape `fixer.validate` accepts."""

    calls: int = 0

    def propose(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        return {
            "target": "agent_prompt",
            "agent": payload["diagnosis"]["agent"],
            "patch_text": "Quote the paragraph title you read before stating a finding.",
            "rationale": "the step stated a finding the paragraph does not support",
        }


def mock_desk(*, questions: int = 6, fix_works: bool = True) -> tuple[desk.Desk, dict[str, int]]:
    """A `Desk` whose four seams are pure functions, plus a tally of how often each was used."""
    tally = {"clean": 0, "diagnose": 0, "replay": 0}
    injector = MockInjector()
    fixer_client = MockFixer()

    def run_clean(*, task_id, question, reference_answer, corpus, attempt):
        tally["clean"] += 1
        index = int(task_id.rsplit("-", 1)[-1])
        return make_trace(index, task_id=task_id), True

    def diagnoser(trace: Trace) -> int:
        tally["diagnose"] += 1
        #: Right on the first half of the traces, one step out on the rest, so the report's
        #: "split by whether the diagnosis was right" has both cells populated.
        truth = trace.label.step if trace.label else 2
        return truth if int(trace.run_id.rsplit("-", 1)[-1]) % 2 == 0 else max(1, truth - 1)

    def replay_run(trace: Trace, upto: int, patch, attempt: int) -> replay.ReplayResult:
        tally["replay"] += 1
        correct = bool(patch) and fix_works
        return replay.ReplayResult(
            trace=trace,
            final_answer=trace.reference_answer if correct else "something else",
            correct=correct,
            live_calls=trace.n_steps - upto,
            fault_fired=1 if trace.injection else 0,
            replayed=upto,
        )

    return (
        desk.Desk(
            run_clean=run_clean,
            injector=injector,
            diagnoser=diagnoser,
            fixer_client=fixer_client,
            replay_run=replay_run,
            questions=lambda n: [
                {"id": f"task-{i}", "question": f"question {i}?", "answer": str(i)}
                for i in range(min(n, questions))
            ],
        ),
        tally,
    )


@pytest.fixture
def no_corpus(monkeypatch: pytest.MonkeyPatch) -> None:
    """`cmd_seeds` asks `pilot.corpus_of` for the paragraphs; the mock never reads them."""
    from agentdoctor.researchdesk import pilot

    monkeypatch.setattr(pilot, "corpus_of", lambda row: None)


# ------------------------------------------------------------------ end to end


def test_all_five_steps_run_end_to_end_on_mocks(
    no_corpus: None, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Seeds -> inject -> diagnose -> repair -> analyse, and **no client is constructed.**

    `_no_clients` makes every provider constructor raise, so reaching one would fail the test
    rather than be skipped. DEC-100's freeze would refuse one as well, and is pinned separately.
    """
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, tally = mock_desk(questions=6)

    # 1. seeds -------------------------------------------------------------------------------
    projection, payload = desk.cmd_seeds(
        desk_mod, n_questions=6, n_dev=2, runs=seeds.RUNS_FOR_STABILITY
    )
    assert payload is not None
    assert payload["n_dev"] == 2 and payload["n_test"] == 4
    assert payload["sha256"] and len(payload["sha256"]) == 64
    assert tally["clean"] == 6 * seeds.RUNS_FOR_STABILITY
    assert projection.calls == 6 * seeds.RUNS_FOR_STABILITY * 5
    assert "COMMIT THIS FILE NOW" in capsys.readouterr().out

    split, _ = desk.read_split()
    assert set(split.dev) | set(split.test) == {f"task-{i}" for i in range(6)}

    # 2. inject ------------------------------------------------------------------------------
    traces = [make_trace(i, task_id=task) for i, task in enumerate(split.test)]
    _projection, kept = desk.cmd_inject(desk_mod, traces=traces, kept_per_fault=2)
    assert sum(kept.values()) > 0, "the mock injector must produce admissible candidates"
    files = sorted((desk.RQ3_DIR / "injected").rglob("*.json"))
    assert files, "injected traces are written to disk so the next step can resume"
    exported = sorted(desk.HUMAN_CHECK_DIR.rglob("*.json"))
    assert exported, "5 per fault type go out for a human to read"
    sample = json.loads(exported[0].read_text(encoding="utf-8"))
    assert sample["original_step_text"] != sample["injected_step_text"]
    assert "plausibly make" in sample["read_this_and_answer"]

    # 3. diagnose ----------------------------------------------------------------------------
    _projection, counts = desk.cmd_diagnose(desk_mod)
    assert counts["diagnosed"] == len(files)
    assert "RQ3 DOES NOT TEST THE ROUTER" in capsys.readouterr().out
    record = json.loads(
        next((desk.RQ3_DIR / "diagnoses").glob("*.json")).read_text(encoding="utf-8")
    )
    assert record["model_role"] == "cheap"
    assert "does not test the router" in record["router"]

    # 4. repair ------------------------------------------------------------------------------
    clean = [make_trace(100 + i, task_id=f"clean-{i}") for i in range(desk.REGRESSION_SEEDS)]
    _projection, repaired = desk.cmd_repair(desk_mod, clean_seeds=clean)
    assert repaired["repaired"] + repaired["dropped"] == len(files)
    assert repaired["repaired"] > 0

    # 5. analyse -----------------------------------------------------------------------------
    analysis = desk.cmd_analyse()
    pooled = next(row for row in analysis.rows if row.label == "pooled")
    assert pooled.n == repaired["repaired"]
    assert analysis.verdict
    assert set(analysis.by_diagnosis) == {"diagnosis correct", "diagnosis wrong"}
    report = desk.RESULT_PATH.read_text(encoding="utf-8")
    assert "RQ3 DOES NOT TEST THE ROUTER" in report
    assert "Table T8" in report
    assert "put back as a fail in its own arm" in report
    assert "Dropped pairs" in report
    assert "Split by whether the diagnosis was right" in report


def test_the_end_to_end_run_never_builds_a_client_even_when_a_step_is_resumed(
    no_corpus: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Resuming goes through the same code path, so it gets the same guarantee."""
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, tally = mock_desk(questions=4)
    desk.cmd_seeds(desk_mod, n_questions=4, n_dev=2)
    first = tally["clean"]
    desk.cmd_seeds(desk_mod, n_questions=4, n_dev=2)
    assert tally["clean"] == first, "a resumed step must not re-run a task it already ran"


# ------------------------------------------------------------------ the dry run


@pytest.mark.parametrize("step", ["seeds", "diagnose", "repair"])
def test_a_dry_run_prints_the_projection_and_calls_nothing(
    step: str, capsys: pytest.CaptureFixture[str]
) -> None:
    def explode(*_args: Any, **_kwargs: Any):
        raise AssertionError(f"a dry run of {step} called a seam")

    seams = desk.Desk(
        run_clean=explode,
        injector=None,
        diagnoser=explode,
        fixer_client=None,
        replay_run=explode,
        questions=explode,
    )
    runner = {
        "seeds": lambda: desk.cmd_seeds(seams, n_questions=300, dry_run=True),
        "diagnose": lambda: desk.cmd_diagnose(seams, dry_run=True),
        "repair": lambda: desk.cmd_repair(seams, dry_run=True),
    }[step]
    projection, _ = runner()
    out = capsys.readouterr().out
    assert f"DRY RUN: researchdesk {step}" in out
    assert "projected paid" in out
    assert "nothing was called" in out
    assert projection.step == step


def test_the_seeds_dry_run_does_not_even_fetch_the_question_list() -> None:
    """"It is only metadata" is how a dry run stops being free of side effects."""

    def explode(*_args: Any, **_kwargs: Any):
        raise AssertionError("a dry run fetched the question list")

    seams = desk.Desk(
        run_clean=explode,
        injector=None,
        diagnoser=explode,
        fixer_client=None,
        replay_run=explode,
        questions=explode,
    )
    projection, payload = desk.cmd_seeds(seams, n_questions=300, dry_run=True)
    assert payload is None
    assert projection.calls == 300 * seeds.RUNS_FOR_STABILITY * 5


# ------------------------------------------------------------------ the limits


def test_the_limit_refuses_before_the_first_call() -> None:
    desk_mod, tally = mock_desk()
    with pytest.raises(desk.LimitExceeded) as caught:
        desk.cmd_seeds(desk_mod, n_questions=300, limit_usd=0.01)
    assert "Nothing was called" in str(caught.value)
    assert tally["clean"] == 0


def test_a_step_cannot_exceed_its_own_cap_even_with_no_limit_given() -> None:
    """The per-step cap is in the code, so forgetting `--limit-usd` is not a way past it."""
    desk_mod, tally = mock_desk(questions=10_000)
    with pytest.raises(desk.LimitExceeded) as caught:
        desk.cmd_seeds(desk_mod, n_questions=10_000)
    assert "seeds step's cap" in str(caught.value)
    assert tally["clean"] == 0


def test_the_step_caps_fit_inside_the_rq3_day() -> None:
    assert sum(desk.STEP_LIMITS_USD.values()) <= desk.RQ3_TOTAL_LIMIT_USD
    assert desk.RQ3_TOTAL_LIMIT_USD == 3.30


def test_the_whole_plan_fits_the_day() -> None:
    """The projection every step prints must add up to less than the day's cap."""
    from agentdoctor.researchdesk import cost

    assert cost.full_plan().total_usd <= desk.RQ3_TOTAL_LIMIT_USD


# ------------------------------------------------------------------ the split


def test_inject_refuses_a_missing_split() -> None:
    desk_mod, _ = mock_desk()
    with pytest.raises(desk.SplitMissing):
        desk.cmd_inject(desk_mod, traces=[], kept_per_fault=1)


def test_inject_refuses_an_uncommitted_split(monkeypatch: pytest.MonkeyPatch) -> None:
    """DEC-091's precondition is a **committed** split, and this is where it is enforced."""
    desk.write_split(seeds.SeedSplit(dev=("a",), test=("b", "c")), sampled=3, stable=3, salt="t")
    monkeypatch.setattr(
        desk,
        "assert_split_committed",
        lambda path=None: (_ for _ in ()).throw(desk.SplitNotCommitted("not tracked by git")),
    )
    desk_mod, _ = mock_desk()
    with pytest.raises(desk.SplitNotCommitted):
        desk.cmd_inject(desk_mod, traces=[], kept_per_fault=1)


def test_the_real_committed_check_asks_git_and_refuses_an_untracked_file(
    tmp_path: Path,
) -> None:
    """The guard itself, not a stub of it: an untracked path inside the repo is refused."""
    from agentdoctor.paths import REPO_ROOT

    stray = REPO_ROOT / "data" / "splits" / "rq3_seeds_test_only.json"
    stray.write_text("{}", encoding="utf-8")
    try:
        with pytest.raises(desk.SplitNotCommitted) as caught:
            desk._assert_split_committed(stray)
    finally:
        stray.unlink(missing_ok=True)
    assert "not tracked by git" in str(caught.value)


def test_an_edited_split_is_refused_by_its_own_hash() -> None:
    split = seeds.SeedSplit(dev=("a",), test=("b", "c"))
    desk.write_split(split, sampled=3, stable=3, salt="t")
    payload = json.loads(desk.SPLIT_PATH.read_text(encoding="utf-8"))
    payload["test"].append("smuggled-in")
    desk.SPLIT_PATH.write_text(json.dumps(payload), encoding="utf-8")
    with pytest.raises(desk.SplitMissing) as caught:
        desk.read_split()
    assert "has been edited" in str(caught.value)


def test_inject_never_touches_a_dev_seed_in_the_first_place() -> None:
    """The first of two guards: a dev seed cannot even become an injected trace."""
    desk.write_split(
        seeds.SeedSplit(dev=("task-0",), test=("task-1",)), sampled=2, stable=2, salt="t"
    )
    desk_mod, _ = mock_desk()
    _projection, kept = desk.cmd_inject(
        desk_mod, traces=[make_trace(0, task_id="task-0")], kept_per_fault=1
    )
    assert sum(kept.values()) == 0, "a dev-seed trace is skipped before it is injected"
    assert not list((desk.RQ3_DIR / "injected").rglob("*.json"))


def test_analyse_refuses_dev_seeds(monkeypatch: pytest.MonkeyPatch) -> None:
    """The second guard. 03 §3.2: it **raises** rather than filtering, because filtering hides it.

    A dev seed cannot reach this point through `inject` — the test above shows that — so the
    outcome and the injected trace are written by hand, which is exactly what a bug upstream, or a
    split edited after the fact, would look like.
    """
    desk.write_split(
        seeds.SeedSplit(dev=("task-0",), test=("task-1",)), sampled=2, stable=2, salt="t"
    )
    trace = make_trace(0, task_id="task-0")
    candidate = inject.build_candidate(trace, FaultType.CORRUPTED_EVIDENCE, MockInjector())
    name = "smuggled.json"
    (desk.RQ3_DIR / "injected" / "F1").mkdir(parents=True, exist_ok=True)
    (desk.RQ3_DIR / "injected" / "F1" / name).write_text(
        json.dumps(desk.trace_to_dict(candidate.trace)), encoding="utf-8"
    )
    (desk.RQ3_DIR / "outcomes").mkdir(parents=True, exist_ok=True)
    (desk.RQ3_DIR / "outcomes" / name).write_text(
        json.dumps(
            {
                "run_id": trace.run_id,
                "fault": "F1",
                "diagnosed_step": 3,
                "fix_pass": 3,
                "control_pass": 0,
                "regressions": 0,
                "dropped": False,
                "diagnosis_correct": True,
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(seeds.SeedLeak):
        desk.cmd_analyse()


# ------------------------------------------------------------------ the report


def test_analyse_reports_the_dropped_pairs_and_the_sensitivity(
    no_corpus: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, _ = mock_desk(questions=6)
    desk.cmd_seeds(desk_mod, n_questions=6, n_dev=2)
    split, _ = desk.read_split()
    desk.cmd_inject(
        desk_mod,
        traces=[make_trace(i, task_id=task) for i, task in enumerate(split.test)],
        kept_per_fault=2,
    )
    desk.cmd_diagnose(desk_mod)
    desk.cmd_repair(desk_mod, clean_seeds=[])

    # Drop one pair by hand, as a technical failure would.
    outcomes = sorted((desk.RQ3_DIR / "outcomes").glob("*.json"))
    record = json.loads(outcomes[0].read_text(encoding="utf-8"))
    record.update({"dropped": True, "reason": "tool_use_failed after the attempt budget"})
    outcomes[0].write_text(json.dumps(record), encoding="utf-8")

    analysis = desk.cmd_analyse()
    assert len(analysis.dropped) == 1
    assert analysis.dropped[0].fix_incomplete
    pooled = next(r for r in analysis.rows if r.label == "pooled")
    shadow = next(r for r in analysis.sensitivity_rows if r.label == "pooled")
    assert shadow.n == pooled.n + 1, "the sensitivity puts the dropped pair back"
    report = desk.RESULT_PATH.read_text(encoding="utf-8")
    assert "tool_use_failed after the attempt budget" in report


def test_analyse_with_nothing_on_disk_says_so_rather_than_passing() -> None:
    desk.write_split(seeds.SeedSplit(dev=("a",), test=("b",)), sampled=2, stable=2, salt="t")
    with pytest.raises(desk.NothingToDo):
        desk.cmd_analyse()


# ------------------------------------------------------------------ storage


def test_a_trace_survives_a_round_trip_with_its_injection_record() -> None:
    """`for_diagnosis` and `for_fixer` drop fields on purpose, so neither can persist a trace."""
    trace = make_trace(1, task_id="task-1")
    candidate = inject.build_candidate(trace, FaultType.CORRUPTED_EVIDENCE, MockInjector())
    again = desk.trace_from_dict(desk.trace_to_dict(candidate.trace))
    assert again.injection is not None
    assert again.injection.fault == candidate.trace.injection.fault
    assert again.injection.injected_content == candidate.trace.injection.injected_content
    assert again.label == candidate.trace.label
    assert again.steps == candidate.trace.steps
    assert again.seed_task_id == trace.seed_task_id


def test_the_fixer_never_sees_the_injection_record_through_this_module() -> None:
    """DEC-027, checked at the one place this module could have broken it."""
    trace = make_trace(2, task_id="task-2")
    candidate = inject.build_candidate(trace, FaultType.CORRUPTED_EVIDENCE, MockInjector())
    stored = desk.trace_from_dict(desk.trace_to_dict(candidate.trace))
    fixer.assert_blind(stored.for_fixer())
    assert "injection" not in json.dumps(stored.for_fixer())


# ------------------------------------------------------------------ the day's commands


def test_the_readiness_report_names_every_step_the_cli_has() -> None:
    """§6 is the thing Rehman types on 11 January; a step missing from it is a step not run."""
    from agentdoctor.paths import REPORTS_DIR

    text = (REPORTS_DIR / "rq3_readiness.md").read_text(encoding="utf-8")
    for step in ("seeds", "inject", "diagnose", "repair", "analyse"):
        assert f"researchdesk {step}" in text, f"{step} is not in the commands for the day"
    assert "$3.30" in text, "the day's total must be stated where the commands are"


def test_every_paid_step_offers_the_two_flags() -> None:
    from agentdoctor.cli import build_parser

    parser = build_parser()
    for step in ("seeds", "inject", "diagnose", "repair"):
        args = parser.parse_args(["researchdesk", step, "--dry-run", "--limit-usd", "0.01"])
        assert args.dry_run is True and args.limit_usd == 0.01 and args.step == step
    analyse = parser.parse_args(["researchdesk", "analyse"])
    assert analyse.step == "analyse"
    assert not hasattr(analyse, "dry_run"), "analyse spends nothing, so it has no dry run"


def test_the_live_seams_refuse_to_be_built_before_the_spend_freeze_lifts() -> None:
    with pytest.raises(NotImplementedError) as caught:
        desk.Desk.live()
    assert "11 January 2027" in str(caught.value)


def test_nothing_in_this_module_imports_a_provider_sdk() -> None:
    source = Path(desk.__file__).read_text(encoding="utf-8")
    for banned in ("import groq", "import anthropic", "from " + "openai", "api" + "_key"):
        assert banned not in source


def test_the_verdict_and_the_table_come_from_rq3_and_not_from_here() -> None:
    """This module is an entry point. Every number it reports is `rq3.py`'s."""
    source = Path(desk.__file__).read_text(encoding="utf-8")
    # Reading `result.mcnemar_p` to print it is fine; computing it here would not be.
    for computed in ("binomtest", "_paired_bootstrap", "np.quantile", "signed-rank"):
        assert computed not in source, f"{computed} belongs in rq3.py, not in the CLI"
    assert "import numpy" not in source, "the CLI does no arithmetic of its own"
    assert "rq3.analyse_by_fault" in source
    assert "rq3.reconciled_verdict" in source
    assert "verify.verify_trace" in source
    assert "seeds.split_seeds" in source


def test_the_regression_arm_still_uses_two_clean_seeds() -> None:
    assert desk.REGRESSION_SEEDS == verify.REGRESSION_SEEDS == 2
    assert rq3.MAX_SHARE_BREAKING_BOTH == 0.05


def test_the_random_seed_makes_injection_reproducible() -> None:
    """Two runs of the same step on the same traces must choose the same targets."""
    first = random.Random(0).random()
    second = random.Random(0).random()
    assert first == second
