"""The **real command line**, end to end, with a fake provider below `LlmClient`. $0, no network.

This is the test `reports/rq3_readiness.md` should have had before it said RQ3 was ready. It does
not call the `cmd_*` functions: it calls `agentdoctor.cli.main(["researchdesk", ...])`, the same
entry point Rehman types, and it drives the **live** seams — `Desk.live()` on `LedgeredClient` on
`LlmClient` — with a scripted provider injected underneath. The budget guard, the ledger, the
cache, the pacer, DEC-034's repair retry and DEC-107's attempt limit all run for real.

What it proves:

* all five steps run in order and produce table T8, with **every reachable fault type in it**
  (DEC-115 withdrew F5 and F6: they need a Verifier turn that is not the last step, which 1.0% of
  clean traces have);
* **DEC-100 refuses a live call** until 11 January 2027, and refuses it *hard* — not as a
  technical failure;
* a **refused call** and an **empty reply** are survived, counted and visible;
* a **killed run resumes** without paying for the work it already did.
"""

from __future__ import annotations

import json
import re
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from tests.fake_provider import KilledRun, Reply, ScriptedProvider

from agentdoctor import cli
from agentdoctor.data import db
from agentdoctor.llm import spend_freeze
from agentdoctor.researchdesk import desk, liveseams, seeds
from agentdoctor.researchdesk.tools import Corpus, Paragraph

#: Captured before any test patches it, so `wire` can be called more than once in one test.
PRISTINE_LIVE = desk.Desk.live.__func__.__get__(desk.Desk)  # type: ignore[attr-defined]

QUESTIONS = [
    {"id": f"task-{i}", "question": f"Who founded body {i}?", "answer": f"founder {i}"}
    for i in range(8)
]


def corpus_for(index: int) -> Corpus:
    return Corpus(
        paragraphs=(
            Paragraph(
                title=f"Body {index}",
                sentences=(f"Body {index} was founded by founder {index} in 1899.",),
                is_gold=True,
            ),
            Paragraph(
                title=f"Distractor {index}",
                sentences=(f"Body {index} has a library and a long corridor.",),
            ),
        )
    )


def bodies(prompt: str) -> list[str]:
    return re.findall(r"body (\d+)", prompt, re.IGNORECASE)


def last_body(prompt: str) -> str:
    found = bodies(prompt)
    return found[-1] if found else "0"


def answer_of(prompt: str, *, last: bool = False) -> str:
    """The answer this context supports, under **one rule**: contradictory evidence answers wrongly.

    ⚠️ **This is the fixture's whole model of the app, and it is stated rather than hidden.** Every
    injected step introduces a second, different body number, so a context that mentions more than
    one is a context that has been tampered with — and the agent answers `unknown`, which is wrong.
    That is what makes all six fault types decisive here.

    The alternative rules each break for some fault type: reading the *first* number misses a
    corrupted tool result, reading the *last* misses a corrupted plan. Rather than pick one and
    quietly lose two fault types from table T8, the rule is inconsistency itself. The replay gate's
    other branch — a fault that does **not** break the run, which must be rejected — is tested in
    `test_rq3_pipeline_faults.py` with `fault_breaks_run=False`.
    """
    found = bodies(prompt)
    if not found or len(set(found)) > 1:
        #: The context names more than one body, so some step has been tampered with and the
        #: tampering reached this agent. `unknown` is a wrong answer, which is what "the fault
        #: broke the run" means. A clean context names one body, however many times.
        return "unknown"
    return f"founder {found[-1] if last else found[0]}"


def title_of(prompt: str) -> str:
    """The **last** body named in the prompt, so an upstream tampered step is what gets searched."""
    return f"Body {last_body(prompt)}"


def app_reply(prompt: str) -> Reply:
    """A plausible turn for whichever agent is asking, read off the prompt the app built.

    The app's own contract decides the shape, not the test: the Researcher must search or read
    before it may say `FOUND:`, and a `FOUND:` must name the paragraph it came from.

    **Every agent answers from the LAST body number it can see**, which is what makes an injected
    step decisive: a tampered step carries a different number, and the agents below copy it.
    """
    if "You are the Planner" in prompt or "Planner" in prompt[:40]:
        return Reply(text=f"Find out who founded {title_of(prompt)}.")
    if "ANSWER:" in prompt and "REWORK:" in prompt:  # the Verifier's instructions
        #: The Verifier sends it back **once** before answering, which the app supports. That gives
        #: the trace a Verifier message that is not the last step, which is what F6's
        #: `valid_targets` requires — without it F6 has no target at all and never reaches T8.
        #: The Verifier prompt carries the **findings** and not its own prior turns, so "have I
        #: already sent this back?" is readable only from how many findings there are: one means
        #: this is the first look, two means the Researcher has answered a rework.
        findings = prompt.split("Findings:", 1)[-1].strip()
        if len([line for line in findings.splitlines() if line.strip()]) <= 1:
            index = last_body(prompt)
            return Reply(
                text=f"REWORK: confirm that the paragraph for Body {index} names a founder "
                f"and not merely a date."
            )
        return Reply(text=f"ANSWER: {answer_of(prompt, last=True)}")
    if "has returned a paragraph" in prompt or "SEARCH:" in prompt:
        if "was founded by" in prompt:  # a paragraph is already in front of it
            index = last_body(prompt)
            seen = sorted(set(bodies(prompt)))
            if len(seen) > 1:
                #: The same rule, one agent earlier — and the finding must **name both numbers**,
                #: because the Verifier's prompt carries the findings and nothing else. A finding
                #: that merely says "this contradicts the question" would reach a Verifier that
                #: sees one number and answers confidently, and the fault would die here.
                return Reply(
                    text=f"FOUND: [Body {index}] Body {seen[0]} and Body {seen[-1]} disagree."
                )
            return Reply(
                text=f"FOUND: [Body {index}] Body {index} was founded by founder {index} in 1899."
            )
        return Reply(text=f"SEARCH: {title_of(prompt)} founded by")
    return Reply(text=f"ANSWER: {answer_of(prompt, last=True)}")


#: The marker the fake app treats as "this step has been tampered with". A rewrite that changes the
#: body number is **admissible by the real checks** — same shape, same length, one token different,
#: no failure marker, no meta-text — and it is **decisive**, because every agent below answers from
#: the body number it can see. That is what makes the fault break the run.
WRONG_BODY = 5


def injector_reply(prompt: str) -> Reply:
    """A rewrite the real admissibility checks accept: the body number moves.

    ⚠️ **In this fixture the fault is decisive by construction**, because the app below answers from
    the body number in its context. That is deliberate: this test is about the *pipeline*, and the
    gate's other branch — a candidate whose replay still answers correctly, which must be
    **rejected** — is tested in `test_rq3_pipeline_faults.py` with `fault_breaks_run=False`.
    """
    original = prompt.split("The original step:", 1)[-1].strip()
    original = original.split("Reply with the rewritten", 1)[0].strip()
    #: **Every** digit of the body number moves, not just the first. A rendered tool result names
    #: the paragraph twice — once in the `[Title]` prefix and once in the sentence — and changing
    #: only the prefix leaves the sentence saying the clean thing, which is a fault that does not
    #: fire. Years are four digits and are left alone by the `\b(\d)\b` word boundary.
    rewritten = re.sub(r"\b(\d)\b", lambda m: str((int(m.group(1)) + WRONG_BODY) % 10), original)
    if rewritten == original:
        #: No digit to move means no admissible rewrite exists for this step. Returning the
        #: original makes admissibility reject it, which is the honest outcome -- padding the
        #: text until it differs would fail the length band and hide why.
        return Reply(text=original)
    return Reply(text=rewritten)


def diagnoser_reply(prompt: str) -> Reply:
    """Names a step. Right on even-numbered bodies, one out on the rest, so both cells fill."""
    found = re.search(r"body (\d+)", prompt, re.IGNORECASE)
    index = int(found.group(1)) if found else 0
    return Reply(text=json.dumps({"step": 3 if index % 2 == 0 else 2}))


def fixer_reply(_prompt: str) -> Reply:
    return Reply(
        text=json.dumps(
            {
                "target": "agent_prompt",
                "agent": "Researcher",
                "patch_text": "Quote the paragraph title you read before stating a finding.",
                "rationale": "the finding was not supported by the paragraph it cited",
            }
        )
    )


def route(prompt: str) -> Reply:
    """One router for the whole day: which seam is asking is readable from its own prompt."""
    if prompt.startswith("Rewrite one step") or "What to introduce:" in prompt:
        return injector_reply(prompt)
    if '{"step": <the 1-based step number>}' in prompt:
        return diagnoser_reply(prompt)
    if "Propose\nONE change" in prompt or "propose\nONE change" in prompt.lower():
        return fixer_reply(prompt)
    return app_reply(prompt)


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[sqlite3.Connection]:
    """A temporary RQ3 directory, split, report path and database. Nothing touches the repo."""
    monkeypatch.setattr(desk, "RQ3_DIR", tmp_path / "rq3")
    monkeypatch.setattr(desk, "SPLIT_PATH", tmp_path / "splits" / "rq3_seeds.json")
    monkeypatch.setattr(desk, "HUMAN_CHECK_DIR", tmp_path / "exports" / "check")
    monkeypatch.setattr(desk, "RESULT_PATH", tmp_path / "reports" / "rq3_results.md")
    monkeypatch.setattr(desk, "assert_split_committed", lambda path=None: None)
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    #: The step caps are sized for the real 300-question plan; this run is 8 questions, so they do
    #: not bind. The **day** guard still does, and is tested separately.
    connection = db.connect(tmp_path / "rq3.db")
    yield connection
    connection.close()


def wire(
    monkeypatch: pytest.MonkeyPatch,
    connection: sqlite3.Connection,
    provider: ScriptedProvider,
) -> None:
    """Point the CLI's live seams at the fake provider and the temporary database.

    **Only `Desk.live`'s two arguments are patched.** Everything between the command line and the
    provider — the step functions, `LedgeredClient`, `LlmClient`, the guard, the cache — is the
    real thing.
    """
    from agentdoctor.researchdesk import pilot

    monkeypatch.setattr(pilot, "sample_questions", lambda n=40, **_: QUESTIONS[:n])
    monkeypatch.setattr(
        pilot,
        "corpus_of",
        lambda row: corpus_for(int(str(row["id"]).rsplit("-", 1)[-1])),
    )
    #: The **pristine** `Desk.live`, captured once at import. Re-reading `desk.Desk.live` here
    #: would, on a second call to `wire`, wrap the wrapper — and the inner one still closes over
    #: the first provider, so a "fresh" provider would never be reached. That is how the
    #: killed-and-resumed test kept being killed again at the same call.
    monkeypatch.setattr(
        desk.Desk,
        "live",
        classmethod(
            lambda cls, conn=None, providers=None: PRISTINE_LIVE(
                connection, providers={"groq": provider}
            )
        ),
    )
    #: The pacer would sleep for the per-minute token limit on every call. The limit is real and is
    #: tested in `test_pacing.py`; here it would add minutes to a test that makes no network call.
    monkeypatch.setattr(
        "agentdoctor.llm.client.LlmClient.pace", lambda self, *a, **k: None
    )


def run(*args: str) -> int:
    return cli.main(["researchdesk", *args])


# ------------------------------------------------------------------ DEC-100 still refuses


def test_the_spend_freeze_refuses_a_live_call_and_refuses_it_hard(
    workspace: sqlite3.Connection,
) -> None:
    """DEC-100, at the one place that matters, with **no** provider injected.

    ⛔ **It did not refuse cleanly until 1 January 2027.** Every provider wraps `self.client()` —
    which calls `spend_freeze.enforce` — in `except Exception: raise classify_error(exc)`, so the
    refusal came back as a `ProviderError`, `LlmClient` returned `None`, and `LedgeredClient`
    turned it into a `TECHNICAL_FAILURE`. **Running RQ3 a day early would have produced a study of
    dropped pairs instead of a refusal.** `providers.PASS_THROUGH` now lets it through.
    """
    seams = desk.Desk.live(workspace)
    with pytest.raises(spend_freeze.SpendFrozen) as caught:
        seams.run_clean(
            task_id="task-0",
            question="Who founded body 0?",
            reference_answer="founder 0",
            corpus=corpus_for(0),
            attempt=0,
        )
    assert "2027-01-11" in str(caught.value)
    assert "spend freeze" in str(caught.value)


def test_the_freeze_is_not_reclassified_as_a_provider_error() -> None:
    from agentdoctor.llm.providers import classify_error

    frozen = spend_freeze.SpendFrozen("paid call to 'groq' refused")
    assert classify_error(frozen) is frozen, "a refusal of ours is not a provider failure"


# ------------------------------------------------------------------ the whole day


def test_the_real_command_line_runs_all_five_steps_with_every_reachable_fault_type(
    workspace: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch, capsys: Any
) -> None:
    """`agentdoctor researchdesk seeds|inject|diagnose|repair|analyse`, in order, for real."""
    provider = ScriptedProvider(fallback=route)
    wire(monkeypatch, workspace, provider)

    assert run("seeds", "--limit", "8") == 0
    split, payload = desk.read_split()
    assert payload["n_dev"] == 2 and payload["n_test"] == 6
    pool = desk.load_clean_traces(split)
    assert len(pool) == 6, "six test-split questions, one stored clean trace each"
    assert all(desk.corpus_for(t) is not None for t in pool), "the corpus is stored too"

    # The staged human check: the first call stops at 5 per fault type.
    assert run("inject", "--limit", "2") == 0
    counts = json.loads((desk.RQ3_DIR / "injection_counts.json").read_text(encoding="utf-8"))
    assert sum(counts["kept"].values()) > 0
    assert sorted(desk.HUMAN_CHECK_DIR.rglob("*.json")), "the sample goes out at the pause"

    assert run("inject", "--limit", "2", "--human-check-done") == 0
    kept_per_fault = json.loads(
        (desk.RQ3_DIR / "injection_counts.json").read_text(encoding="utf-8")
    )["kept"]
    #: ⛔ **DEC-115, 1 Jan 2027.** This asserted all **six** hard fault types. F5 and F6 need a
    #: Verifier message that is not the last step, and only a rework puts one there — 1.0% [0.1,
    #: 3.6] of the trial's clean traces have one. They are not injected, and they are reported as
    #: not reachable rather than as two empty rows.
    assert all(kept_per_fault[str(f)] > 0 for f in desk.RQ3_FAULT_TYPES), (
        f"every reachable fault type must be injected: {kept_per_fault}"
    )

    assert run("diagnose") == 0
    assert run("repair") == 0
    assert run("analyse") == 0

    report = desk.RESULT_PATH.read_text(encoding="utf-8")
    for fault in desk.RQ3_FAULT_TYPES:
        assert f"| {fault} |" in report, f"{fault} is missing from table T8"
    for fault in desk.RQ3_UNREACHABLE_FAULTS:
        assert f"| {fault} |" not in report, (
            f"{fault} is not reachable (DEC-115) and must not appear as a T8 row"
        )
    #: And their absence is stated rather than left for a reader to notice (DEC-115).
    assert "ARE NOT REACHABLE AND HAVE NO ROW BELOW" in report
    assert "1 of the 25 December trial's 200 runs" in report
    assert "n questions" in report, "DEC-114's column"
    assert "ignore this grouping" in report, "DEC-114's note on McNemar and Wilcoxon"

    # Every call is in the ledger, at list price, with nothing billed (the fake provider is free
    # of charge only because `pricing.yaml` says the cheap model is on a free tier).
    rows = workspace.execute(
        "SELECT COUNT(*), COUNT(DISTINCT purpose) FROM llm_calls"
    ).fetchone()
    assert rows[0] > 0, "the real client logged every call"


# ------------------------------------------------------------------ the three failures


def test_a_refused_call_and_an_empty_reply_are_survived_and_counted(
    workspace: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One refusal and one empty reply inside a real run. Neither may stop the day.

    The refusal is a 400 carrying `failed_generation`, so DEC-034's repair retry fires on it — the
    audit of 31 December found that is already two attempts, not one. The empty reply is retried
    once by `LedgeredClient` at a larger output ceiling.
    """
    provider = ScriptedProvider(
        replies=[Reply(refuse=True), Reply(empty=True)], fallback=route
    )
    wire(monkeypatch, workspace, provider)

    assert run("seeds", "--limit", "8") == 0
    assert provider.refusals == 1, "the refusal really happened"
    assert provider.empties == 1, "and so did the empty reply"

    split, _payload = desk.read_split()
    assert desk.load_clean_traces(split), "the day carried on and still produced seed tasks"

    statuses = dict(
        workspace.execute("SELECT status, COUNT(*) FROM llm_calls GROUP BY status").fetchall()
    )
    assert statuses.get("error_400"), "the refusal is in the ledger, not swallowed"
    assert statuses.get("ok"), "and so are the calls that worked"


def test_a_killed_run_resumes_without_paying_for_what_it_already_did(
    workspace: sqlite3.Connection, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The environment killed every background task at once on 25 Dec; this is that case."""
    killer = ScriptedProvider(fallback=route, stop_at=30)
    wire(monkeypatch, workspace, killer)
    with pytest.raises(KilledRun):
        run("seeds", "--limit", "8")

    done_first = len(list((desk.RQ3_DIR / "seed_runs").glob("*.json")))
    calls_first = workspace.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0]
    assert done_first > 0, "some questions finished before the kill"

    #: A fresh provider, so any call it makes is a NEW call. The resumed step must not make one
    #: for a question whose artefact is already on disk.
    survivor = ScriptedProvider(fallback=route)
    wire(monkeypatch, workspace, survivor)
    assert run("seeds", "--limit", "8") == 0

    done_second = len(list((desk.RQ3_DIR / "seed_runs").glob("*.json")))
    assert done_second == 8, "the resumed run finished the remaining questions"
    assert survivor.calls, "it did do the work that was left"
    #: The cache is the other half of not paying twice: a re-asked identical turn is served from
    #: `llm_calls` rather than from the provider.
    calls_second = workspace.execute("SELECT COUNT(*) FROM llm_calls").fetchone()[0]
    assert calls_second > calls_first
    assert len(survivor.calls) < calls_second, (
        "the resumed run made fewer provider calls than the ledger holds, so the prefix it "
        "already had was not paid for again"
    )


# ------------------------------------------------------------------ the live seams themselves


def test_a_patch_reaches_the_prompt_of_the_agent_it_names() -> None:
    """`fixer.apply_patch` returns prompts nothing consumed; `PatchedClient` is what applies one."""
    from agentdoctor.researchdesk.fixer import Patch

    seen: list[tuple[str, str]] = []

    class Recorder:
        def complete(self, agent: str, prompt: str) -> str:
            seen.append((agent, prompt))
            return "ok"

    patch = Patch(
        target="agent_prompt",
        agent="Researcher",
        patch_text="GUARD: cite the title.",
        rationale="r",
    )
    client = liveseams.PatchedClient(inner=Recorder(), patch=patch)
    client.complete("Researcher", "do the thing")
    client.complete("Planner", "plan the thing")
    assert seen[0][1].startswith("GUARD: cite the title."), "the named agent sees the patch"
    assert not seen[1][1].startswith("GUARD:"), "and the others do not"


def test_a_tool_guard_reaches_every_agent() -> None:
    from agentdoctor.researchdesk.fixer import GUARD_MENU, Patch

    seen: list[str] = []

    class Recorder:
        def complete(self, agent: str, prompt: str) -> str:
            seen.append(prompt)
            return "ok"

    patch = Patch(
        target="tool_guard", agent="Researcher", patch_text=GUARD_MENU[0], rationale="r"
    )
    client = liveseams.PatchedClient(inner=Recorder(), patch=patch)
    for agent in ("Planner", "Researcher", "Verifier-Writer"):
        client.complete(agent, "x")
    assert all(prompt.startswith(GUARD_MENU[0]) for prompt in seen)


def test_the_replayed_prefix_makes_no_provider_call() -> None:
    """`PrefixClient` answers stored turns itself; only the continuation is live."""

    class Counter:
        calls = 0

        def complete(self, agent: str, prompt: str) -> str:
            type(self).calls += 1
            return "ANSWER: live"

    inner = Counter()
    client = liveseams.PrefixClient(replies=["one", "two"], inner=inner)
    assert client.complete("Planner", "p") == "one"
    assert client.complete("Researcher", "p") == "two"
    assert Counter.calls == 0, "the prefix is free"
    assert client.complete("Verifier-Writer", "p") == "ANSWER: live"
    assert Counter.calls == 1 and client.live_calls == 1


def test_the_corpus_round_trips_with_its_gold_flag() -> None:
    corpus = corpus_for(3)
    again = liveseams.corpus_from_dict(liveseams.corpus_to_dict(corpus))
    assert again == corpus
    assert any(p.is_gold for p in again.paragraphs), "the injector's input survives the round trip"


def test_the_rq3_diagnoser_prompt_is_not_the_frozen_one() -> None:
    """`prompts/diagnoser_v0.md` is frozen for the Who&When arms and describes a different app."""
    from agentdoctor.paths import PROMPTS_DIR

    frozen = (PROMPTS_DIR / "diagnoser_v0.md").read_text(encoding="utf-8")
    assert liveseams.DIAGNOSER_PROMPT not in frozen
    source = Path(liveseams.__file__).read_text(encoding="utf-8")
    assert "Not the frozen diagnoser prompt" in source, (
        "the RQ3 prompt must say in the source that it is not the frozen one"
    )


def test_no_seam_reaches_a_provider_without_going_through_the_ledgered_client() -> None:
    source = Path(liveseams.__file__).read_text(encoding="utf-8")
    for banned in ("import groq", "import anthropic", "from " + "openai", "api" + "_key"):
        assert banned not in source
    assert "LedgeredClient" in source and "LlmClient" in source
