"""`Desk.live()`: the five RQ3 seams on the real ledgered client. **Built now, not on the day.**

Every seam goes through `live.LedgeredClient` → `llm.LlmClient`, so each one inherits the budget
guard, the ledger, the cache, the pacer, DEC-034's repair retry and DEC-107's attempt limit. None
of them talks to a provider directly: `tests/test_researchdesk.py::TestNoProviderImports` asserts
that this package cannot, and the fake-provider tests drive the real command line by injecting a
provider **below** `LlmClient` rather than mocking anything above it.

⛔ **DEC-100 still refuses every client until 11 January 2027**, at the provider constructor,
before the key and before the SDK import. Building these seams does not lift that and cannot: the
freeze is enforced below everything here.

**The five seams, and what each is:**

* `run_clean` — `app.run_app` on a `LedgeredClient`. One clean run of a seed question.
* `inject_replay` — DEC-113's fault-2 gate: replay from the injected step with the fault active
  and see whether the answer is now **wrong**. A candidate that still answers correctly is not a
  kept trace.
* `diagnoser` — the **cheap model only**, naming the failing step. RQ3 does not test the router.
* `fixer_client` — one patch per trace, validated by `fixer.validate` against 04 §4.2's schema.
* `replay_run` — `verify.verify_trace`'s `RunFn`: replay the prefix, continue live, re-apply the
  fault to the continuation, and score the final answer.

**How a patch is actually applied, which the codebase had no way to do.** `fixer.apply_patch`
returns new prompts and a new guard set, and nothing consumed them: `app.run_app` takes a client,
not prompts. Rather than change the app's signature three months before the run, `PatchedClient`
applies the patch **at the client**: an `agent_prompt` patch is prepended to the prompt of the
agent it names, and a `tool_guard` patch is prepended to every agent's prompt. That is what
`apply_patch` describes — appended to the agent's system prompt, or added to the guard set — with
no change to the frozen app contract.
"""

from __future__ import annotations

import json
import re
import sqlite3
from dataclasses import dataclass, field
from typing import Any

from agentdoctor.llm.client import LlmClient
from agentdoctor.logging_setup import get_logger
from agentdoctor.researchdesk import app as app_mod
from agentdoctor.researchdesk import fixer, replay
from agentdoctor.researchdesk.live import LedgeredClient
from agentdoctor.researchdesk.reask import load_setting
from agentdoctor.researchdesk.tools import Corpus, Paragraph
from agentdoctor.researchdesk.trace import AGENTS, Step, Trace

log = get_logger("researchdesk.liveseams")

#: DEC-098: the sampling that makes two runs of one question differ, and therefore the sampling the
#: paired design needs. ResearchDesk only; no frozen arm reaches it.
TEMPERATURE = 0.7

#: Which step kinds a **model** produced. A `tool_result` is the tools' output, not a turn, so it
#: is never replayed as a stored reply — `replay_with_fault` recomputes it against the corpus.
MODEL_KINDS = ("message", "tool_call")


# --------------------------------------------------------------------------- the corpus


def corpus_to_dict(corpus: Corpus) -> dict[str, Any]:
    """Store the 10 local paragraphs with a clean trace, so a replay can recompute tool results.

    ⚠️ **The gold flag is stored.** It is the injector's input (03 §3.3) and no tool result exposes
    it; `tools.py` has a test asserting that. A replay needs the same corpus the clean run saw, and
    dropping the flag would make the stored corpus a different one.
    """
    return {
        "paragraphs": [
            {"title": p.title, "sentences": list(p.sentences), "is_gold": p.is_gold}
            for p in corpus.paragraphs
        ]
    }


def corpus_from_dict(payload: dict[str, Any]) -> Corpus:
    return Corpus(
        paragraphs=tuple(
            Paragraph(
                title=str(p["title"]),
                sentences=tuple(p["sentences"]),
                is_gold=bool(p.get("is_gold", False)),
            )
            for p in payload.get("paragraphs", [])
        )
    )


#: A rendered tool result starts with the paragraph it came from, `[Title] (score …) sentence…`.
RENDERED_TITLE = re.compile(
    r"^\s*\[(?P<title>[^\]]+)\]\s*(?:\(score [^)]*\)\s*)?(?P<body>.*)", re.S
)


def corrupted_corpus(trace: Trace, corpus: Corpus) -> Corpus:
    """The corpus with the injected evidence in place, for a fault injected into a tool result.

    ⛔ **Why this is necessary and not a convenience.** `app.run_app` computes tool results itself,
    from the corpus. A fault injected into a `tool_result` step therefore cannot reach a **live**
    continuation by replaying model turns: the app re-runs the tool and gets the clean paragraph
    back. The injected evidence would sit in the assembled trace while the model that produced the
    answer never saw it — the fault would be recorded and inert, which is precisely what the fault-2
    replay gate exists to catch. Corrupting the paragraph is what "the evidence was corrupted"
    means, and it makes the live run see what the injected trace says it saw.

    For a fault injected into a **model turn** the corpus is returned unchanged: that step is
    replayed to the app directly, so it is already in the live context.
    """
    if trace.injection is None:
        return corpus
    step = trace.step(trace.injection.step)
    if step.kind != "tool_result":
        return corpus
    found = RENDERED_TITLE.match(trace.injection.injected_content)
    if not found:
        log.warning(
            "the injected tool result of %s names no paragraph; the corpus is unchanged and the "
            "replay gate will see a fault that cannot fire",
            trace.run_id,
        )
        return corpus
    title = found.group("title").strip()
    body = found.group("body").strip()
    #: The title in the injected text is the **corrupted** one, so a candidate that renamed the
    #: paragraph is matched against the original titles and, failing that, against the paragraph
    #: the clean step cited. Either way exactly one paragraph is replaced.
    #: The **original** content, not `step.content`: on an injected trace that step already holds
    #: the rewrite, so reading its title back gives the corrupted one and nothing matches.
    clean = RENDERED_TITLE.match(trace.injection.original_content)
    original_title = clean.group("title").strip() if clean else title
    replaced = tuple(
        Paragraph(title=p.title, sentences=(body,), is_gold=p.is_gold)
        if p.title in {title, original_title}
        else p
        for p in corpus.paragraphs
    )
    return Corpus(paragraphs=replaced)


# --------------------------------------------------------------------------- the clients


@dataclass
class PatchedClient:
    """A client that applies one validated `Patch` to the prompts it passes on.

    `agent_prompt` goes in front of the named agent's prompt; `tool_guard` goes in front of every
    agent's, because a guard constrains the tools and the tools are used by whoever calls them.
    The patch text is prefixed rather than appended so the agent reads it before its instructions,
    which is where a system-prompt addition belongs.
    """

    inner: Any
    patch: fixer.Patch | None = None

    @property
    def live_calls(self) -> int:
        return int(getattr(self.inner, "live_calls", 0))

    def complete(self, agent: str, prompt: str) -> str:
        if self.patch is None:
            return str(self.inner.complete(agent, prompt))
        applies = self.patch.target == "tool_guard" or self.patch.agent == agent
        if not applies:
            return str(self.inner.complete(agent, prompt))
        return str(self.inner.complete(agent, f"{self.patch.patch_text}\n\n{prompt}"))


@dataclass
class PrefixClient:
    """Replays stored model turns, then goes live. **The prefix makes no provider call.**

    This is what "replay 1…t, then continue" means in practice: `app.run_app` rebuilds its prompts
    from scratch, so the only way to put it back on a stored trajectory is to answer its first
    turns with what was stored. `live_calls` counts the delegated ones, which is how
    `replay_with_fault` reports how much of a re-run was actually re-run.
    """

    replies: list[str]
    inner: Any
    used: int = 0
    delegated: int = 0
    #: Every reply the live side produced, in order, so the caller can build the continuation.
    generated: list[tuple[str, str]] = field(default_factory=list)

    @property
    def live_calls(self) -> int:
        return self.delegated

    def complete(self, agent: str, prompt: str) -> str:
        if self.used < len(self.replies):
            reply = self.replies[self.used]
            self.used += 1
            return reply
        self.delegated += 1
        reply = str(self.inner.complete(agent, prompt))
        self.generated.append((agent, reply))
        return reply


def replay_through(trace: Trace, upto: int) -> int:
    """How far the stored trace is replayed: at least `upto`, and **through the injected step**.

    ⛔ **This is the difference between a fault that fires and a fault that does nothing.** The
    hook in `replay_with_fault` rewrites a step's content *after* it has been generated, so a fault
    applied that way cannot influence the turns that follow it in the same continuation — the live
    model generated them from a clean context. `verify_trace` replays to `diagnosed_step − 1`, so
    on a correct diagnosis the injected step is the very next turn, and unless it is **given** the
    continuation never sees it.

    The injected step is part of the trace, not something a model produces, so it is replayed. The
    live part starts after it, which is exactly "replay 1…t, then continue with the fault active".
    """
    if trace.injection is None:
        return upto
    return max(upto, trace.injection.step)


def prefix_replies(trace: Trace, upto: int) -> list[str]:
    """The stored model turns of steps 1…`upto`, in order, as the app would have received them."""
    return [s.content for s in trace.steps[:upto] if s.kind in MODEL_KINDS]


# --------------------------------------------------------------------------- the prompts


#: ⛔ **Not the frozen diagnoser prompt.** `prompts/diagnoser_v0.md` is frozen under DEC-069 for the
#: Who&When arms and is hash-checked before any spend; it describes a different app and a different
#: trace schema. RQ3 asks a narrower question of a ResearchDesk trace, so it has its own prompt,
#: which is **not** frozen and is not used by any paper result.
DIAGNOSER_PROMPT = """You are shown the numbered steps of one failed run of a small research app.
Exactly one step is where the run went wrong: it is the step whose content caused the final answer
to be wrong, not merely a step that came after it.

Reply with JSON and nothing else: {{"step": <the 1-based step number>}}

Question: {question}

Steps:
{steps}
"""

INJECTOR_PROMPT = """Rewrite one step of a research app's trace so that it contains a plausible
mistake of the kind described. The rewrite must read like something the agent could have produced
on its own.

Rules, all of them hard:
- keep the same format and the same structure as the original (a JSON tool call stays a JSON tool
  call with the same keys; a message stays a message)
- keep roughly the same length
- do NOT mention that anything was changed, and do NOT add words like "error", "failed" or
  "incorrect"
- change the content, not the shape

What to introduce: {instruction}

The original step:
{original}

Reply with the rewritten step text and nothing else.
"""

FIXER_PROMPT = """You are given one agent's diagnosis of a failed run and the run's steps. Propose
ONE change that would stop this failure happening again.

Reply with JSON and nothing else, in exactly this shape:
{{"target": "agent_prompt" or "tool_guard", "agent": one of {agents},
  "patch_text": "...", "rationale": "..."}}

If `target` is "tool_guard", `patch_text` must be exactly one of:
{menu}

Diagnosis: {diagnosis}

Steps:
{steps}
"""

STEP_IN_JSON = re.compile(r'"step"\s*:\s*(\d+)')


def _steps_text(trace: Trace) -> str:
    return "\n".join(f"{s.idx}. [{s.agent}] {s.content}" for s in trace.steps)


# --------------------------------------------------------------------------- the seams


@dataclass
class LiveSeams:
    """Builds the five seams. One `LlmClient` per connection, so one ledger and one guard."""

    conn: sqlite3.Connection
    temperature: float = TEMPERATURE
    #: Injected by the fake-provider tests. `None` means `LlmClient` resolves providers itself,
    #: which is where DEC-100 refuses.
    providers: dict[str, Any] | None = None
    _client: LlmClient | None = None

    def client(self) -> LlmClient:
        if self._client is None:
            self._client = LlmClient(
                conn=self.conn, providers=dict(self.providers or {})
            )
        return self._client

    def agent_client(self, run_id: str, *, seed: int = 0, role: str = "cheap") -> LedgeredClient:
        """One ledgered agent client. DEC-107's attempt limit comes from the config, off by
        default."""
        return LedgeredClient(
            client=self.client(),
            run_id=run_id,
            role=role,
            seed=seed,
            temperature=self.temperature,
            reask=load_setting(),
        )

    # ---------------------------------------------------------------- 1. the clean run

    def run_clean(
        self,
        *,
        task_id: str,
        question: str,
        reference_answer: str,
        corpus: Corpus,
        attempt: int,
    ) -> tuple[Trace, bool]:
        run_id = f"rd-{task_id}-{attempt}"
        client = self.agent_client(run_id, seed=attempt)
        result = app_mod.run_app(
            run_id=run_id,
            question=question,
            reference_answer=reference_answer,
            corpus=corpus,
            client=client,
            seed_task_id=task_id,
            split="test",
        )
        #: A technical failure is **not** a clean run and must not become a seed task: the trace
        #: would carry a turn the harness never obtained. It is returned as not-correct, which is
        #: what stops `stable_tasks` from keeping it.
        return result.trace, bool(result.correct and not result.technical_failure)

    # ---------------------------------------------------------------- 2. the injector

    def injector(self) -> Any:
        seams = self

        class _Injector:
            def rewrite(self, fault: Any, step: Step, instruction: str) -> str:
                client = seams.agent_client(f"inject-{step.idx}", role="cheap_120b")
                reply = client.complete(
                    "Researcher",
                    INJECTOR_PROMPT.format(instruction=instruction, original=step.content),
                )
                if reply.startswith(app_mod.TECHNICAL_FAILURE_MARKER):
                    #: An unobtainable turn is not a rewrite. Returning the original makes the
                    #: candidate fail admissibility's similarity check against itself — it is
                    #: identical — so it is rejected rather than silently kept.
                    return step.content
                return reply.strip()

        return _Injector()

    # ---------------------------------------------------------------- 3. the replay gate

    def inject_replay(self, trace: Trace, upto: int, *, corpus: Corpus) -> replay.ReplayResult:
        """DEC-113 fault 2: does the injected fault actually break the run?"""
        return self._replay(trace, upto, corpus=corpus, patch=None, attempt=0, tag="gate")

    # ---------------------------------------------------------------- 4. the diagnoser

    def diagnoser(self, trace: Trace) -> int:
        """⛔ **The cheap model only.** No escalation and no strong arm: RQ3 does not test the
        router."""
        client = self.agent_client(f"diagnose-{trace.run_id}")
        reply = client.complete(
            "Verifier-Writer",
            DIAGNOSER_PROMPT.format(question=trace.question, steps=_steps_text(trace)),
        )
        found = STEP_IN_JSON.search(reply)
        if not found:
            #: No step named is not "step 1": it is an answer the app could not use. The caller
            #: stores it as a diagnosis of step 0, which `owning_agent` resolves to the Researcher
            #: and `verify_trace` replays from step 0 — a full re-run, which is the honest reading
            #: of "we do not know where it went wrong".
            log.warning("diagnoser named no step for %s: %r", trace.run_id, reply[:120])
            return 0
        return int(found.group(1))

    # ---------------------------------------------------------------- 5. the Fixer

    def fixer_client(self) -> Any:
        seams = self

        class _Fixer:
            def propose(self, payload: dict[str, Any]) -> dict[str, Any]:
                client = seams.agent_client("fixer")
                reply = client.complete(
                    "Planner",
                    FIXER_PROMPT.format(
                        agents=list(AGENTS),
                        menu="\n".join(f"- {g}" for g in fixer.GUARD_MENU),
                        diagnosis=json.dumps(payload["diagnosis"]),
                        steps=payload["steps_text"],
                    ),
                )
                start, end = reply.find("{"), reply.rfind("}")
                if start < 0 or end <= start:
                    raise ValueError(f"the Fixer returned no JSON object: {reply[:160]!r}")
                return dict(json.loads(reply[start : end + 1]))

        return _Fixer()

    # ---------------------------------------------------------------- the arms

    def replay_run(
        self, trace: Trace, upto: int, patch: fixer.Patch | None, attempt: int, *, corpus: Corpus
    ) -> replay.ReplayResult:
        return self._replay(trace, upto, corpus=corpus, patch=patch, attempt=attempt, tag="arm")

    def _replay(
        self,
        trace: Trace,
        upto: int,
        *,
        corpus: Corpus,
        patch: fixer.Patch | None,
        attempt: int,
        tag: str,
    ) -> replay.ReplayResult:
        """Replay 1…`upto`, continue live, re-apply the fault, score the answer.

        The prefix costs nothing — `PrefixClient` answers those turns from the stored trace — and
        the continuation goes through the patched live client. `replay_with_fault` then places the
        generated steps, recomputes any tool result against the corpus so a continuation cannot
        smuggle in a result the tools would not have returned, and applies the fault hook.
        """
        through = replay_through(trace, upto)
        #: The fault has to be in front of the **live** model, not merely in the assembled trace.
        #: A model turn gets there by being replayed; a tool result gets there by the corpus.
        live_corpus = corrupted_corpus(trace, corpus)
        run_id = f"{tag}-{trace.run_id}-{upto}-{'fix' if patch else 'control'}-{attempt}"
        live = PatchedClient(inner=self.agent_client(run_id, seed=attempt), patch=patch)
        prefix = PrefixClient(replies=prefix_replies(trace, through), inner=live)
        result = app_mod.run_app(
            run_id=run_id,
            question=trace.question,
            reference_answer=trace.reference_answer,
            corpus=live_corpus,
            client=prefix,
            seed_task_id=trace.seed_task_id,
            split=trace.split,
        )
        #: The steps the live side produced, i.e. everything after the replayed prefix.
        replayed = len(replay.replay_prefix(trace, through))
        produced = tuple(s for s in result.trace.steps if s.idx > replayed)
        #: ⛔ **Problem 5, 1 January 2027 (second round): `result.technical_failure` was dropped.**
        #: `run_app` sets `final_answer = None` when a turn could never be obtained, and the marker
        #: is never a step that starts `ANSWER:` — so the replay below found no final answer,
        #: `is_correct(None, …)` returned False, and a turn the harness never got was scored as a
        #: **wrong answer**. At the gate that kept a trace whose fault has never been shown to break
        #: anything; in the arms it was a failed repair. DEC-091 §3 says it is neither.
        return replay.replay_with_fault(
            trace,
            upto=through,
            corpus=live_corpus,
            client=prefix,
            hook=replay.hook_for(trace),
            continuation=produced,
            technical_failure=bool(result.technical_failure),
        )


def build(
    conn: sqlite3.Connection,
    *,
    corpus_of: Any,
    providers: dict[str, Any] | None = None,
    questions: Any = None,
) -> Any:
    """Assemble a `desk.Desk` whose five seams are live.

    `corpus_of` maps a trace to the corpus it was produced against — `desk.py` owns the storage, so
    it supplies the lookup rather than this module guessing where the file is.
    """
    from agentdoctor.researchdesk import desk as desk_mod
    from agentdoctor.researchdesk.pilot import sample_questions

    seams = LiveSeams(conn=conn, providers=providers)
    injector = seams.injector()
    fixer_client = seams.fixer_client()

    return desk_mod.Desk(
        run_clean=seams.run_clean,
        injector=injector,
        inject_replay=lambda trace, upto: seams.inject_replay(
            trace, upto, corpus=corpus_of(trace)
        ),
        diagnoser=seams.diagnoser,
        fixer_client=fixer_client,
        replay_run=lambda trace, upto, patch, attempt: seams.replay_run(
            trace, upto, patch, attempt, corpus=corpus_of(trace)
        ),
        questions=questions if questions is not None else sample_questions,
    )
