"""Mocked seams for the RQ3 pipeline, shared by the CLI tests and the fault tests.

**Nothing here can reach a provider.** The injector, the diagnoser, the Fixer and the replay are
plain functions, and the clean run returns a trace built in this file. The tests that use them
also patch every provider constructor to raise, so a path that tried to build a client would fail
rather than be skipped.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from agentdoctor.researchdesk import desk, replay, seeds
from agentdoctor.researchdesk.trace import (
    PLANNER,
    RESEARCHER,
    VERIFIER,
    FaultType,
    Step,
    Trace,
)

#: The app's own marker for a turn that could never be obtained (`live.TECHNICAL_FAILURE`).
TECHNICAL_FAILURE = "<<TECHNICAL_FAILURE: the model returned no text twice>>"


def make_trace(index: int, *, task_id: str, split: str = "test") -> Trace:
    """A six-step clean trace, shaped so **every hard fault type has a valid target**.

    The shape is `inject.valid_targets`' own requirement: F3 needs a Planner message, F2 a
    Researcher message, F4 a Researcher tool call, F1 a `search_paragraphs` result, F6 a Verifier
    message that is **not** the last step, and F5 the last step.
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


def seed_split(n: int = 4, n_dev: int = 1) -> seeds.SeedSplit:
    """A split whose dev side is small and whose test side holds the rest."""
    tasks = [f"task-{i}" for i in range(n)]
    return seeds.SeedSplit(dev=tuple(tasks[:n_dev]), test=tuple(tasks[n_dev:]))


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
    raises: Exception | None = None

    def propose(self, payload: dict[str, Any]) -> dict[str, Any]:
        self.calls += 1
        if self.raises is not None:
            raise self.raises
        return {
            "target": "agent_prompt",
            "agent": payload["diagnosis"]["agent"],
            "patch_text": "Quote the paragraph title you read before stating a finding.",
            "rationale": "the step stated a finding the paragraph does not support",
        }


@dataclass
class Tally:
    clean: int = 0
    diagnose: int = 0
    replay: int = 0
    inject_replay: int = 0
    per_fault: dict[str, int] = field(default_factory=dict)

    def __getitem__(self, key: str) -> int:  # the tests read it like a dict
        return int(getattr(self, key))


def mock_desk(
    *,
    questions: int = 6,
    fix_works: bool = True,
    fault_breaks_run: bool = True,
    fixer_raises: Exception | None = None,
    replay_technical_failure: bool = False,
    diagnose_raises: Exception | None = None,
) -> tuple[desk.Desk, Tally]:
    """A `Desk` whose five seams are pure functions, plus a tally of how often each was used.

    `fault_breaks_run` drives the admissibility replay of fault 2: when it is false the injected
    trace still answers correctly, so the candidate must be **rejected** rather than kept.
    """
    tally = Tally()
    injector = MockInjector()
    fixer_client = MockFixer(raises=fixer_raises)

    def run_clean(*, task_id, question, reference_answer, corpus, attempt):
        tally.clean += 1
        index = int(task_id.rsplit("-", 1)[-1])
        return make_trace(index, task_id=task_id), True

    def diagnoser(trace: Trace) -> int:
        tally.diagnose += 1
        if diagnose_raises is not None:
            raise diagnose_raises
        #: Right on half the traces so the "split by whether the diagnosis was right" cut has both
        #: cells populated.
        truth = trace.label.step if trace.label else 2
        return truth if int(trace.run_id.rsplit("-", 1)[-1]) % 2 == 0 else max(1, truth - 1)

    def replay_run(trace: Trace, upto: int, patch, attempt: int) -> replay.ReplayResult:
        tally.replay += 1
        if replay_technical_failure:
            return replay.ReplayResult(
                trace=trace,
                final_answer=TECHNICAL_FAILURE,
                correct=False,
                live_calls=1,
                fault_fired=1 if trace.injection else 0,
            )
        correct = bool(patch) and fix_works
        return replay.ReplayResult(
            trace=trace,
            final_answer=trace.reference_answer if correct else "something else",
            correct=correct,
            live_calls=max(1, trace.n_steps - upto),
            fault_fired=1 if trace.injection else 0,
            replayed=upto,
        )

    def inject_replay(trace: Trace, upto: int) -> replay.ReplayResult:
        """Fault 2's gate: does the injected fault actually break the run?"""
        tally.inject_replay += 1
        key = str(trace.injection.fault) if trace.injection else "none"
        tally.per_fault[key] = tally.per_fault.get(key, 0) + 1
        broken = fault_breaks_run
        return replay.ReplayResult(
            trace=trace,
            final_answer="something else" if broken else trace.reference_answer,
            correct=not broken,
            live_calls=max(1, trace.n_steps - upto),
            fault_fired=1,
            replayed=upto,
        )

    return (
        desk.Desk(
            run_clean=run_clean,
            injector=injector,
            inject_replay=inject_replay,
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
