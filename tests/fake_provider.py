"""A provider that answers from a script, injected **below** `LlmClient`.

This is the seam the RQ3 end-to-end test uses:
`LlmClient(providers={"groq": ScriptedProvider(...)})` replaces the thing that would talk to a
network and **nothing above it is mocked**. The budget
guard, the ledger, the cache, the pacer, DEC-034's repair retry and DEC-107's attempt limit all run
for real, which is the only way to find out whether they work together.

It can also produce the three failures a real run has to survive:

* a **refused call** — a 400 carrying `failed_generation`, exactly as the 818 in our ledger do;
* an **empty reply** — `status ok` with no text, which `LedgeredClient` retries once;
* nothing at all left in the script, which stands for a run that was killed.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from agentdoctor.llm.providers import ProviderError, ProviderResponse

#: The provider's own message for the refusal that dominates our ledger, copied verbatim.
TOOL_USE_FAILED = (
    "Error code: 400 - {'error': {'message': \"Tool choice is none, but model called a tool\", "
    "'type': 'invalid_request_error', 'code': 'tool_use_failed', 'failed_generation': "
    '"SEARCH: something"}}'
)


@dataclass
class Reply:
    """One scripted answer. Exactly one of `text`, `refuse` or `empty` is meaningful."""

    text: str = ""
    refuse: bool = False
    empty: bool = False
    input_tokens: int = 900
    output_tokens: int = 40


@dataclass
class ScriptedProvider:
    """Answers in order from `replies`, then from `fallback`.

    `fallback` is a function of the prompt rather than a fixed string, so a long run can keep
    answering plausibly without the script having to enumerate every turn. `calls` records every
    prompt, which is how a test checks that a patch reached the prompt it was supposed to.
    """

    name: str = "groq"
    replies: list[Reply] = field(default_factory=list)
    fallback: Callable[[str], Reply] | None = None
    calls: list[tuple[str, str]] = field(default_factory=list)
    refusals: int = 0
    empties: int = 0
    #: Raise this instead of answering, from the call numbered `stop_at` onwards. Stands for a run
    #: the environment killed.
    stop_at: int | None = None
    #: Raise this from the call numbered `raise_at` onwards. Used for the refusals that are **ours**
    #: rather than the provider's — a spend freeze, a missing key, the $20 guard — which
    #: `providers.PASS_THROUGH` lets through unchanged and which must stop the step rather than be
    #: absorbed into a dropped pair (fault 6 of the second round).
    raise_at: int | None = None
    raises: BaseException | None = None

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        seed: int | None,
    ) -> ProviderResponse:
        prompt = "\n".join(str(m.get("content", "")) for m in messages)
        self.calls.append((model, prompt))
        if self.stop_at is not None and len(self.calls) >= self.stop_at:
            raise KilledRun(f"the run was killed at call {len(self.calls)}")
        if (
            self.raise_at is not None
            and self.raises is not None
            and len(self.calls) >= self.raise_at
        ):
            raise self.raises

        reply = self.replies.pop(0) if self.replies else self._fallback(prompt)
        if reply.refuse:
            self.refusals += 1
            raise ProviderError(TOOL_USE_FAILED, status=400)
        if reply.empty:
            self.empties += 1
            return ProviderResponse(
                text="",
                input_tokens=reply.input_tokens,
                output_tokens=0,
                thinking_tokens=0,
                raw={"transport": "fake"},
            )
        return ProviderResponse(
            text=reply.text,
            input_tokens=reply.input_tokens,
            output_tokens=reply.output_tokens,
            thinking_tokens=0,
            raw={"transport": "fake"},
        )

    def _fallback(self, prompt: str) -> Reply:
        if self.fallback is not None:
            return self.fallback(prompt)
        return Reply(text="ANSWER: unknown")


class KilledRun(RuntimeError):
    """Stands for the environment killing a run mid-flight. Not a provider failure."""
