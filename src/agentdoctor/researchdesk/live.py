"""The one place ResearchDesk may touch a real provider (DEC-094). Ledgered and budget-guarded.

**Everything else in this package is still mocked and must stay that way.** The test suite greps
the other modules for provider imports and fails if one appears; this module is the single
documented exception, and it reaches a provider only through `LlmClient`, which means:

* every call is written to the ledger with tokens, list price and purpose (DEC-014);
* the **budget guard refuses a call that would breach the $20 cap or its per-purpose allowance**
  before it is sent (DEC-004);
* answers are cached, so a repeated run costs nothing and prefix replay stays exact.

**Output ceiling, reasoning effort, and the measurement that set them.** `gpt-oss-20b` is a
reasoning model: it emits an analysis channel before its content, and that channel is billed against
the output budget. **Measured over the first pilot's 476 successful calls: every one of the 66 empty
replies had used the FULL ceiling** (64 at exactly 800, 2 at the earlier 400), while replies that
carried text averaged 302 tokens. An empty reply is not an error the provider reports - it is an
HTTP 200 with no message - so the app recorded it as an agent saying nothing, and **49 of 120 runs
produced no answer at all.**

Two changes follow, both measured rather than guessed. `MAX_OUTPUT_TOKENS` is **1600**, twice the
ceiling that was still truncating, and `REASONING_EFFORT` is **low**, which is the only lever
that shortens the analysis channel on these models. **An empty reply is retried once** at a higher
ceiling; if it is still empty the run is marked **`TECHNICAL_FAILURE`** and
**must never be counted as a natural failure** - a run the harness broke is not a run the agents got
wrong.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from agentdoctor.llm.client import LlmClient
from agentdoctor.researchdesk.reask import ReaskSetting

#: See the module docstring. Raising this changes the pilot's cost and must be re-dry-run.
MAX_OUTPUT_TOKENS = 1600

#: `low` is the only setting that reliably leaves room for content on these models. Keyed into the
#: cache (`llm/cache.py: KEYED_PARAMS`), so changing it produces fresh calls rather than stale hits.
REASONING_EFFORT = "low"

#: One retry for an empty reply, at this much more room. A second empty is a TECHNICAL_FAILURE.
RETRY_OUTPUT_TOKENS = 3200

#: Marker returned in place of an agent turn the harness could not obtain. Checked by the pilot,
#: which excludes these runs from every accuracy and both-outcomes count.
TECHNICAL_FAILURE = "<<TECHNICAL_FAILURE: the model returned no text twice>>"

#: Ledger purpose for every ResearchDesk call, so its spend is separable from the arms'.
PURPOSE = "researchdesk"


class RateLimitExhausted(RuntimeError):
    """The provider throttled us for all `MAX_ATTEMPTS` attempts. **Resumable, never a drop.**

    ⛔ **Problem 6, 1 January 2027 (second round).** `LlmClient` retries a 429 eight times with
    backoff and then returns `(None, record)` with `status = error_429`. Every non-ok status came
    back from `complete` as the `TECHNICAL_FAILURE` marker, so an exhausted rate limit was written
    to disk as a **permanent dropped pair** — and a trace with an artefact is never re-run, so the
    pair was lost for good over a condition that clears itself in a minute.

    A throttle is not a turn the model refused. It stops the step and leaves the trace to resume.
    """


@dataclass
class LedgeredClient:
    """Adapts `LlmClient` to the `AgentClient` protocol `app.run_app` expects.

    Deliberately thin: it owns no retry logic, no pacing and no budget arithmetic, because all
    three already live in `LlmClient` and a second copy would drift from the first.
    """

    client: LlmClient
    run_id: str
    role: str = "cheap"
    seed: int = 0
    #: **DEC-098: 0.7 for the 25 Dec trial, and for ResearchDesk only.** It defaults to 0 so no
    #: caller gets sampling by accident, and it reaches no frozen arm: nothing outside this package
    #: constructs a `LedgeredClient`, and no role in `configs/models.yaml` sets a temperature.
    #: `temperature` is in `llm/cache.py: KEYED_PARAMS`, so a different value is a different call
    #: rather than a re-read of the one answered at 0.
    temperature: float = 0.0
    #: One entry per call: (agent, tokens_out, truncated). Read by the pilot report.
    calls: list[tuple[str, int, bool]] = field(default_factory=list)
    usd: float = 0.0
    #: Provider 400s. Free, but each triggers a repair retry, so the count is worth reporting.
    errors: int = 0
    #: Empty on the first attempt, how many the retry rescued, and how many were still empty
    #: after both. All three are reported: a hidden retry would make the empty-reply problem look
    #: solved when it had only been moved.
    empty_first_try: int = 0
    recovered: int = 0
    technical_failures: int = 0
    #: Technical failures caused by a provider refusal rather than by truncation.
    provider_failures: int = 0
    #: The provider's own error codes, counted. **Named rather than totalled** because the two
    #: that occur here have different causes and different fixes: `tool_use_failed` is the model
    #: emitting a native tool call we never asked for (the first pilot's 618-failure mode, which
    #: temperature 0 suppressed and sampling brings back), and `output_parse_failed` is the
    #: provider refusing its own generation. A single "errors" count hides which one is happening.
    error_codes: Counter[str] = field(default_factory=Counter)
    #: DEC-107 (accepted with changes, 31 Dec 2026), **off unless `configs/models.yaml`
    #: turns it on**. When off, `attempts`
    #: is 1 and the loop below behaves exactly as it did before this field existed.
    reask: ReaskSetting = field(default_factory=ReaskSetting)
    #: How many extra attempts were spent on refusals, and how many of them produced a reply.
    #: Reported, never netted off: "we re-asked until it worked" must be visible.
    reasks: int = 0
    reask_rescued: int = 0

    def complete(self, agent: str, prompt: str) -> str:
        """One agent turn, with one retry if the model returns no text.

        Raises if the budget guard refuses - never degrades silently. Returns `TECHNICAL_FAILURE`
        if two attempts both come back empty, so the pilot can exclude the run instead of scoring
        it as an agent that said nothing.
        """
        text, record = self._attempt(prompt, MAX_OUTPUT_TOKENS)
        self._record(agent, record)
        if text.strip():
            return text

        #: **Two different failures look identical here, and only one is worth retrying.**
        #: * `status == "ok"` with no text  -> the analysis channel consumed the whole budget.
        #:   More room is exactly the fix, and `max_output_tokens` is in the cache key so the
        #:   retry is a genuinely different call rather than a re-read of the empty one.
        #: * `status != "ok"`  -> the provider refused. `LlmClient` has already retried that up to
        #:   its own limit (8 attempts, plus one JSON repair), so retrying here just pays again
        #:   for the same refusal. An earlier version of this method did exactly that.
        if str(getattr(record, "status", "ok")) != "ok":
            #: ⛔ **Problem 5/6 (second round): a throttle is not a refusal.** `LlmClient` has
            #: already spent its eight attempts and its backoff on this; re-asking here would pay
            #: for the same throttle again, and recording it as a technical failure turns a
            #: transient condition into a permanent dropped pair. It stops the step instead.
            if str(record.status) == "error_429":
                raise RateLimitExhausted(
                    f"the provider throttled every attempt for run {self.run_id!r}; the step is "
                    "stopped and the work is resumable, not dropped"
                )
            #: DEC-107, accepted with changes 31 Dec 2026 and still **off by default**, in which
            #: case `extra_attempts` is 0 and this loop does not execute at all. When on, the SAME
            #: prompt is asked again: at temperature 0.7 every attempt is a fresh sample, and
            #: Groq's `tool_choice` is already `none` because we send no tools, so there is no
            #: stricter request to make instead. The budget is a small fixed number, every attempt
            #: is a real logged call, and both counters below are reported rather than netted off.
            #:
            #: ⛔ **The bound is `extra_attempts`, not `attempts - 1`.** The comment above already
            #: says `LlmClient` retries a refusal itself, and the audit of 31 Dec confirmed it:
            #: every refused `researchdesk` 400 carries `failed_generation`, so DEC-034's single
            #: repair fires on all of them and **two** provider attempts have happened by the time
            #: this loop is reached. `max_attempts` is therefore the TOTAL budget, and iterating
            #: `attempts - 1` times would ask three times for a configured total of three.
            for _ in range(self.reask.extra_attempts):
                if not self.reask.covers(_error_code(record)):
                    break
                self.reasks += 1
                text, record = self._attempt(prompt, MAX_OUTPUT_TOKENS)
                self._record(agent, record)
                if str(getattr(record, "status", "ok")) == "ok" and text.strip():
                    self.reask_rescued += 1
                    return text
            self.provider_failures += 1
            self.technical_failures += 1
            return TECHNICAL_FAILURE

        self.empty_first_try += 1
        text, record = self._attempt(prompt, RETRY_OUTPUT_TOKENS)
        self._record(agent, record)
        if text.strip():
            self.recovered += 1
            return text

        self.technical_failures += 1
        return TECHNICAL_FAILURE

    def _attempt(self, prompt: str, max_output: int) -> tuple[str, Any]:
        messages = [{"role": "user", "content": prompt}]
        _parsed, record = self.client.complete(
            role=self.role,
            messages=messages,
            schema=None,
            seed=self.seed,
            purpose=PURPOSE,
            run_id=self.run_id,
            params={
                "max_output_tokens": max_output,
                "temperature": self.temperature,
                "reasoning_effort": REASONING_EFFORT,
            },
        )
        return _text_of(record), record

    def _record(self, agent: str, record: Any) -> None:
        out_tokens = int(getattr(record, "output_tokens", 0) or 0)
        self.calls.append((agent, out_tokens, out_tokens >= MAX_OUTPUT_TOKENS))
        self.usd += float(getattr(record, "list_price_usd", 0.0) or 0.0)
        if str(getattr(record, "status", "ok")) != "ok":
            self.errors += 1
            self.error_codes[_error_code(record)] += 1

    @property
    def truncations(self) -> int:
        return sum(1 for _, _, cut in self.calls if cut)


#: `'code': 'tool_use_failed'` inside the provider's error body. Matched with a regex rather than
#: parsed, because the body is the provider's Python-repr of its own JSON — single-quoted and with
#: embedded escapes — so `json.loads` fails on it and the code would be lost.
_ERROR_CODE = re.compile(r"'code': '([a-z_]+)'")


def _error_code(record: Any) -> str:
    """The provider's error code, or `unknown`.

    Read from `record.error` **and** `record.response_json`, because the two failure paths put the
    provider's message in different fields: a refused request is logged by `_log_failure`, which
    leaves `response_json` empty and carries the text in `error`, while an unparseable reply keeps
    the body in `response_json`. The first version of this read only the second field and reported
    every refusal as `unknown`.

    Never raises: an exception here would lose a call that has already been paid for and logged.
    """
    for field_name in ("error", "response_json"):
        match = _ERROR_CODE.search(str(getattr(record, field_name, "") or ""))
        if match:
            return match.group(1)
    return "unknown"


def _text_of(record: Any) -> str:
    """The reply text out of `CallRecord.response_json`.

    The record stores the provider's raw response rather than a plain string, because the ledger
    has to keep what was actually returned. This pulls the assistant's text back out, and returns
    `""` rather than raising on an unexpected shape — an empty agent turn is a visible, countable
    outcome in the trace, whereas an exception here would lose a call that has already been paid
    for and logged.
    """
    import json

    blob = getattr(record, "response_json", None)
    if not blob:
        return ""
    try:
        payload = json.loads(blob)
    except (json.JSONDecodeError, TypeError):
        return blob if isinstance(blob, str) else ""
    if isinstance(payload, str):
        return payload
    if isinstance(payload, dict):
        for key in ("text", "content", "output_text"):
            value = payload.get(key)
            if isinstance(value, str) and value:
                return value
        choices = payload.get("choices")
        if isinstance(choices, list) and choices:
            message = (choices[0] or {}).get("message") or {}
            content = message.get("content")
            if isinstance(content, str):
                return content
    return ""
