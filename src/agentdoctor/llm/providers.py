"""Provider wrappers. The only two places that talk to an API.

Both return the same `ProviderResponse`, so `client.py` has one code path, and both raise the same
two exceptions so retry logic does not care which provider failed.

API keys are read from the environment and never logged (06 §7.5).

**DEC-100:** because these are the only two places that talk to an API, they are also where the
spend freeze is enforced. Every client constructor below calls `spend_freeze.enforce` first, so no
paid call can be made before the configured date whatever the budget guard would allow.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Protocol

from agentdoctor.llm import spend_freeze
from agentdoctor.logging_setup import get_logger

log = get_logger("llm.providers")

SCHEMA_NAME = "diagnosis"

# How Groq's own token counts relate to our local `o200k` estimate of the messages. Both measured
# from the ledger, not assumed (DEC-065):
#
# * on all 28 successful calls, Groq's `prompt_tokens` = our estimate + 276, with zero variance
#   (the chat template plus the strict JSON schema, which the request carries and our estimate of
#   the messages does not);
# * on both stored 413s, the error's "Requested" = our estimate + 761, i.e. the metered prompt
#   plus a fixed 485-token allowance.
GROQ_TEMPLATE_OVERHEAD_TOKENS = 276
GROQ_REQUEST_ALLOWANCE_TOKENS = 485


class MissingApiKey(RuntimeError):
    """The provider's key is not in the environment. `.env` holds keys; nothing else does."""


class RateLimited(RuntimeError):
    """HTTP 429. `retry_after` is seconds, from the response header when the provider sends one."""

    def __init__(self, message: str, retry_after: float | None = None, status: int = 429) -> None:
        super().__init__(message)
        self.retry_after = retry_after
        self.status = status


class ProviderError(RuntimeError):
    """Any other provider failure. `status` is the HTTP status when known."""

    def __init__(self, message: str, status: int | None = None) -> None:
        super().__init__(message)
        self.status = status

    @property
    def is_retryable(self) -> bool:
        """5xx, or a transport failure that never reached the provider.

        The transport case was found on the router-fit run: `Request timed out.` and
        `Connection error.` arrive with **no HTTP status**, so the original `status is not None`
        test classified them as permanent and abandoned the call after one attempt. They are the
        most obviously transient failures there are, and the frozen `max_attempts: 8` already
        describes the budget they should get, so this brings the behaviour in line with the
        setting rather than changing it. They cost nothing: no tokens were billed.
        """
        if self.status == 413 and self.is_tpm_window_error:
            return True
        if self.status is not None:
            return 500 <= self.status < 600
        text = str(self).lower()
        return any(
            marker in text
            for marker in ("timed out", "timeout", "connection error", "connection reset")
        )

    @property
    def is_tpm_window_error(self) -> bool:
        """A 413 that is really rate limiting, so waiting fixes it.

        Groq reports a tokens-per-minute breach as 413 "Request too large … on tokens per minute
        (TPM): Limit 8000, Requested N". Measured on the router-fit run, that `Requested` is
        **not** this request alone: two prompts whose own metered size was ~7,458 and ~7,085 were
        refused with 8,301 and 8,111, and the excess over the request (843 and 1,026) was not
        constant. So `Requested` includes usage still inside the rolling window, and the condition
        clears by itself within the minute — which makes it the same family as a 429 and worth
        retrying, not a permanent request-size error.

        A request whose *own* size exceeds the limit is a different thing and stays permanent:
        no amount of waiting shrinks it. DEC-065's prompt cap is what prevents that case, and
        `_pace_by_tokens` already refuses to pretend it can pace one into the limit.
        """
        if self.status != 413:
            return False
        text = str(self).lower()
        return "tokens per minute" in text or "tpm" in text

    @property
    def is_schema_failure(self) -> bool:
        """A 400 from a strict-schema mode that rejected the model's own generation.

        Groq returns this when the reply does not validate against the JSON schema, carrying a
        `failed_generation` field. It is the **same situation** DEC-034 already handles for a reply
        that arrives as unparsable text — the provider simply reports it as a 400 instead — so it
        earns the same single repair retry rather than being abandoned.
        """
        if self.status != 400:
            return False
        text = str(self).lower()
        return "failed to validate json" in text or "failed_generation" in text or (
            "json_validate_failed" in text
        )


@dataclass
class ProviderResponse:
    """One successful completion."""

    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    thinking_tokens: int = 0
    raw: dict[str, Any] = field(default_factory=dict)


class Provider(Protocol):
    name: str

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        seed: int | None,
    ) -> ProviderResponse: ...


def _retry_after_from(exc: Exception) -> float | None:
    """Pull `retry-after` out of whatever shape the SDK exception has."""
    for attribute in ("response", "http_response"):
        response = getattr(exc, attribute, None)
        headers = getattr(response, "headers", None)
        if headers:
            for header in ("retry-after", "Retry-After", "x-ratelimit-reset-requests"):
                value = headers.get(header) if hasattr(headers, "get") else None
                if value:
                    try:
                        return float(str(value).rstrip("s"))
                    except ValueError:
                        continue
    return None


def _status_of(exc: Exception) -> int | None:
    for attribute in ("status_code", "status", "code"):
        value = getattr(exc, attribute, None)
        if isinstance(value, int):
            return value
    response = getattr(exc, "response", None)
    value = getattr(response, "status_code", None)
    return value if isinstance(value, int) else None


#: Exceptions that must **never** be reclassified as a provider error. They are the project's own
#: refusals, not the provider's, and a caller that treats them as a provider error degrades a hard
#: stop into a soft failure.
#:
#: ⛔ **Found 1 January 2027 while building `Desk.live()`.** Every provider wraps `self.client()` —
#: which calls `spend_freeze.enforce` — inside `except Exception: raise classify_error(exc)`. So
#: DEC-100's refusal came back as a `ProviderError`, `LlmClient` returned `None`, and
#: `LedgeredClient` turned that into a `TECHNICAL_FAILURE`. **Running RQ3 a day early would have
#: produced a study of 100 dropped pairs instead of a refusal**, and every one of them would have
#: looked like a harness fault. The freeze was enforced; it just was not heard.
PASS_THROUGH: tuple[type[BaseException], ...] = (spend_freeze.SpendFrozen, MissingApiKey)


def classify_error(exc: Exception) -> Exception:
    """Map an SDK exception onto `RateLimited` / `ProviderError`.

    **Our own refusals pass through unchanged** (`PASS_THROUGH`): a spend freeze and a missing key
    are decisions, not provider failures, and nothing downstream may retry, repair or absorb them.
    """
    if isinstance(exc, PASS_THROUGH):
        return exc
    status = _status_of(exc)
    text = str(exc)
    if status == 429 or "rate limit" in text.lower() or "429" in text:
        return RateLimited(text, retry_after=_retry_after_from(exc), status=429)
    return ProviderError(text, status=status)


# --------------------------------------------------------------------------- Groq


@dataclass
class GroqProvider:
    """Groq chat completions with strict JSON-schema structured output."""

    name: str = "groq"
    _client: Any = None

    def client(self) -> Any:
        # DEC-100: checked before the key and before the SDK import, so a frozen session cannot
        # construct a client at all. A cached client from before the freeze is impossible here —
        # providers are built per process and this is the only assignment to `_client`.
        spend_freeze.enforce("groq")
        if self._client is None:
            key = os.environ.get("GROQ_API_KEY")
            if not key:
                raise MissingApiKey("GROQ_API_KEY is not set; put it in .env (never in git)")
            from groq import Groq

            self._client = Groq(api_key=key)
        return self._client

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        seed: int | None,
    ) -> ProviderResponse:
        request: dict[str, Any] = {
            "model": model,
            "messages": messages,
            "temperature": params.get("temperature", 0),
            "max_completion_tokens": params.get("max_output_tokens", 800),
        }
        if seed is not None:
            request["seed"] = seed
        #: `openai/gpt-oss-*` are reasoning models: they emit an analysis channel before their
        #: content, and that channel is billed against `max_completion_tokens`. A call that spends
        #: the whole budget reasoning returns HTTP 200 with an **empty** message, which is how
        #: ResearchDesk's first pilot lost 49 of 120 runs. `reasoning_effort` is the only lever
        #: that shortens the channel, so it is passed through when a caller sets it.
        #: **Nothing frozen changes**: no role in `configs/models.yaml` sets it, so every existing
        #: arm sends a byte-identical request.
        effort = params.get("reasoning_effort")
        if effort:
            request["reasoning_effort"] = str(effort)
        if schema is not None:
            request["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": SCHEMA_NAME,
                    "schema": schema,
                    "strict": bool(params.get("strict_json_schema", True)),
                },
            }

        try:
            response = self.client().chat.completions.create(**request)
        except Exception as exc:
            raise classify_error(exc) from exc

        usage = getattr(response, "usage", None)
        return ProviderResponse(
            text=response.choices[0].message.content or "",
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            thinking_tokens=int(getattr(usage, "reasoning_tokens", 0) or 0),
            raw={"id": getattr(response, "id", None), "model": getattr(response, "model", None)},
        )


# --------------------------------------------------------------------------- Gemini


@dataclass
class GeminiProvider:
    """Gemini with `response_schema` and thinking level `low` (DEC-013)."""

    name: str = "gemini"
    _client: Any = None

    def client(self) -> Any:
        if self._client is None:
            key = os.environ.get("GEMINI_API_KEY")
            if not key:
                raise MissingApiKey("GEMINI_API_KEY is not set; put it in .env (never in git)")
            from google import genai

            self._client = genai.Client(api_key=key)
        return self._client

    @staticmethod
    def split_messages(messages: list[dict[str, Any]]) -> tuple[str, str]:
        """Gemini takes the system prompt separately from the user content."""
        system = "\n\n".join(
            str(m.get("content", "")) for m in messages if m.get("role") == "system"
        )
        user = "\n\n".join(
            str(m.get("content", "")) for m in messages if m.get("role") != "system"
        )
        return system, user

    def build_config(self, schema: dict[str, Any] | None, params: dict[str, Any], system: str):
        """Build `GenerateContentConfig`, including the thinking level when the SDK supports it."""
        from google.genai import types

        config: dict[str, Any] = {
            "temperature": params.get("temperature", 0),
            "max_output_tokens": params.get("max_output_tokens", 800),
        }
        if system:
            config["system_instruction"] = system
        if schema is not None:
            from agentdoctor.llm.schema_convert import to_gemini_schema

            config["response_mime_type"] = "application/json"
            # Gemini's dialect differs from JSON Schema; see schema_convert for what and why.
            config["response_schema"] = to_gemini_schema(schema)

        level = params.get("thinking_level")
        if level:
            try:
                config["thinking_config"] = types.ThinkingConfig(thinking_level=level)
            except (TypeError, ValueError) as exc:
                # DEC-013 requires `low`. If this SDK or model will not take it, stop loudly
                # rather than quietly billing default-thinking output tokens (docs/09 task 7).
                raise ProviderError(
                    f"thinking level {level!r} rejected by the google-genai SDK ({exc}). "
                    "DEC-013 requires `low`; ask Rehman before changing it."
                ) from exc

        return types.GenerateContentConfig(**config)

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        seed: int | None,
    ) -> ProviderResponse:
        system, user = self.split_messages(messages)
        config = self.build_config(schema, params, system)

        try:
            response = self.client().models.generate_content(
                model=model, contents=user, config=config
            )
        except Exception as exc:
            if isinstance(exc, ProviderError | RateLimited):
                raise
            raise classify_error(exc) from exc

        usage = getattr(response, "usage_metadata", None)
        text = getattr(response, "text", None)
        if text is None:
            text = json.dumps(getattr(response, "parsed", None))
        return ProviderResponse(
            text=text or "",
            input_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
            output_tokens=int(getattr(usage, "candidates_token_count", 0) or 0),
            thinking_tokens=int(getattr(usage, "thoughts_token_count", 0) or 0),
            raw={"model_version": getattr(response, "model_version", None)},
        )


# --------------------------------------------------------------------------- Anthropic


def field_of(obj: Any, name: str) -> Any:
    """Read a field from either an SDK model object or a plain dict.

    The Anthropic SDK returns pydantic objects; the fake client in the tests returns dicts, and so
    does anything replayed from JSON. One accessor keeps both paths on the same code.
    """
    if obj is None:
        return None
    if isinstance(obj, dict):
        return obj.get(name)
    return getattr(obj, name, None)


def anthropic_client(api_key: str | None = None) -> Any:
    """Build an `anthropic.Anthropic` client. The key comes from the environment (06 §7.5).

    DEC-100: the spend freeze is checked **before** the key, so a frozen session reports the freeze
    rather than a missing-key error it would be misleading to debug. Every Anthropic path in the
    project — `AnthropicProvider` and the whole Batch API — goes through this function.
    """
    spend_freeze.enforce("anthropic")
    key = api_key or os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        raise MissingApiKey("ANTHROPIC_API_KEY is not set; put it in .env (never in git)")
    import anthropic

    return anthropic.Anthropic(api_key=key)


def build_anthropic_request(
    *,
    model: str,
    messages: list[dict[str, Any]],
    schema: dict[str, Any] | None,
    params: dict[str, Any],
) -> dict[str, Any]:
    """The kwargs for one `messages.create` call — also the `params` of one batch request.

    Shared on purpose: the batch arm and the standard-API fallback arm must send a **byte-identical
    request body**, or they are not the same measurement (RQ2). Three model-specific details:

    * `system` is a top-level field, not a message with `role: "system"`.
    * **`temperature` is dropped.** `claude-sonnet-5-5` rejects a non-default sampling parameter
      with a 400 (sampling params were removed from Claude 4.7 on). `configs/models.yaml` still
      records `temperature: 0` as the intent; DEC-064 records why it cannot be sent.
    * Thinking cannot be disabled on `claude-sonnet-5-5`, so `effort` is the only depth control
      there (DEC-064 picks `low`, the closest setting to DEC-013's "thinking low").
    * **`thinking_disabled` is opt-in and absent by default** (DEC-099). A role that does not set
      it sends **no `thinking` field at all**, which is byte-for-byte the request the frozen arms
      have always sent — so adding the option cannot change a stored result. `claude-haiku-5-5`
      sets it True, because its thinking is adaptive but not always-on and it only has to name a
      step inside a fixed schema. `claude-opus-5-6` sets it False, because its thinking is
      **always on** and sending `disabled` would be a 400.
    """
    system, chat = split_system(messages)

    output_config: dict[str, Any] = {}
    effort = params.get("effort")
    if effort:
        output_config["effort"] = str(effort)
    if schema is not None:
        from agentdoctor.llm.schema_convert import to_anthropic_schema

        output_config["format"] = {
            "type": "json_schema",
            "schema": to_anthropic_schema(schema),
        }

    request: dict[str, Any] = {
        "model": model,
        "max_tokens": int(params.get("max_output_tokens", 1600)),
        "messages": chat,
    }
    if system:
        request["system"] = system
    if output_config:
        request["output_config"] = output_config
    # Only when a role asks for it. `params.get` with no default keeps the absent case absent,
    # rather than turning "this role said nothing" into "this role said False".
    if params.get("thinking_disabled") is True:
        request["thinking"] = {"type": "disabled"}
    return request


def split_system(messages: list[dict[str, Any]]) -> tuple[str, list[dict[str, Any]]]:
    """Pull `role: "system"` messages out into Anthropic's top-level `system` field."""
    system = "\n\n".join(
        str(m.get("content", "")) for m in messages if m.get("role") == "system"
    )
    chat = [
        {"role": str(m.get("role")), "content": str(m.get("content", ""))}
        for m in messages
        if m.get("role") != "system"
    ]
    if not chat:
        # Anthropic requires at least one message, and the first must be `user`.
        chat = [{"role": "user", "content": ""}]
    return system, chat


def anthropic_text(content: Any) -> str:
    """Join the `text` blocks of a response. Thinking blocks carry no text on this model."""
    parts: list[str] = []
    for block in content or []:
        if field_of(block, "type") != "text":
            continue
        text = field_of(block, "text")
        if text:
            parts.append(str(text))
    return "".join(parts)


def anthropic_usage(usage: Any) -> tuple[int, int]:
    """(input_tokens, output_tokens).

    Anthropic reports thinking tokens **inside** `output_tokens` and has no separate field, so
    `thinking_tokens` stays 0 everywhere on this provider. That is not a measurement gap, it is
    the only way to avoid double-counting: `cost_of` adds `thinking_tokens` to the output side.
    """
    return (
        int(field_of(usage, "input_tokens") or 0),
        int(field_of(usage, "output_tokens") or 0),
    )


@dataclass
class AnthropicProvider:
    """Anthropic Messages API, standard (non-batch) transport.

    This is DEC-064's `strong_fallback`: the same `claude-sonnet-5-5`, used only for the items a
    batch failed, expired or returned unparsable JSON on. The batch transport lives in
    `agentdoctor.llm.batch`.
    """

    name: str = "anthropic"
    _client: Any = None

    def client(self) -> Any:
        if self._client is None:
            self._client = anthropic_client()
        return self._client

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        seed: int | None,
    ) -> ProviderResponse:
        # `seed` is accepted for interface parity and ignored: the Anthropic API has no seed
        # parameter. DEC-033 only asks for 3 seeds on the *cheap* arms, so nothing is lost.
        request = build_anthropic_request(
            model=model, messages=messages, schema=schema, params=params
        )
        try:
            response = self.client().messages.create(**request)
        except Exception as exc:
            raise classify_error(exc) from exc

        stop_reason = field_of(response, "stop_reason")
        if stop_reason == "refusal":
            # A safety classifier declined: HTTP 200, but `content` is empty or partial. Surface it
            # as a provider error so the caller abstains instead of parsing an empty string.
            raise ProviderError("stop_reason=refusal (safety classifier declined)", status=None)

        input_tokens, output_tokens = anthropic_usage(field_of(response, "usage"))
        return ProviderResponse(
            text=anthropic_text(field_of(response, "content")),
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            thinking_tokens=0,  # already inside output_tokens; see anthropic_usage
            raw={
                "id": field_of(response, "id"),
                "model": field_of(response, "model"),
                "stop_reason": stop_reason,
                "transport": "standard",
            },
        )


# --------------------------------------------------------------------------- OpenAI


def build_openai_request(
    *,
    model: str,
    messages: list[dict[str, Any]],
    schema: dict[str, Any] | None,
    params: dict[str, Any],
    seed: int | None,
) -> dict[str, Any]:
    """The chat-completions body, shared by the standard call and the Batch API.

    One function rather than two so that a batch item and a sequential call cannot drift: the whole
    point of the batch transport is that it asks the **same question** at half the price, and the
    Anthropic side already learned that lesson (`build_anthropic_request`).
    """
    request: dict[str, Any] = {
        "model": model,
        "messages": messages,
        "max_completion_tokens": params.get("max_output_tokens", 800),
    }
    # `temperature` is recorded in the role but not sent: the reasoning models reject a
    # non-default sampling parameter, the same way `claude-sonnet-5-5` does (DEC-064).
    if seed is not None:
        request["seed"] = seed
    effort = params.get("reasoning_effort")
    if effort:
        request["reasoning_effort"] = str(effort)
    if schema is not None:
        request["response_format"] = {
            "type": "json_schema",
            "json_schema": {
                "name": SCHEMA_NAME,
                "schema": schema,
                "strict": bool(params.get("strict_json_schema", True)),
            },
        }
    return request


def openai_usage(usage: Any) -> tuple[int, int, int]:
    """`(input, output, reasoning)` tokens from a chat-completions usage block.

    Reasoning tokens are reported **and left inside the output side**, because the vendor's own
    guide says they "are billed as output tokens". Adding them again would overstate every row.
    Reads SDK objects and the plain dicts a batch result or a fake client returns.
    """
    details = field_of(usage, "completion_tokens_details")
    return (
        int(field_of(usage, "prompt_tokens") or 0),
        int(field_of(usage, "completion_tokens") or 0),
        int(field_of(details, "reasoning_tokens") or 0),
    )


def openai_text(choices: Any) -> str:
    """The assistant text of the first choice, from an SDK object or a plain dict."""
    if not choices or not isinstance(choices, (list, tuple)):
        return ""
    message = field_of(choices[0], "message")
    return str(field_of(message, "content") or "")


@dataclass
class OpenAIProvider:
    """DEC-109's second strong model. **Planned, not cleared to spend.**

    Rehman accepted Option A on 31 December 2026 — `gpt-6.1-terra`, Test A and Test B, a $2.50
    limit — and accepted it **as a plan**: `second_strong.enabled` in `configs/models.yaml` is
    still **false**, `strong_b` still lives under `roles_proposed:` rather than `roles:`, and
    nothing in the project resolves a role onto this provider. Turning it on is a separate,
    committed change, and DEC-100 refuses a client until 11 January 2027 regardless.

    **Reasoning is hidden on every current OpenAI model and billed as output tokens** — the API
    guide states that reasoning tokens "are not visible via the API" and "are billed as output
    tokens" (read 30 Dec 2026). `usage.output_tokens_details.reasoning_tokens` itemises them, so
    they are recorded in `thinking_tokens` for the ledger **and left inside `output_tokens`**,
    which is where the bill puts them. Double-counting them would overstate every cost row.

    DEC-109 chooses `gpt-6.1-terra` precisely because its `reasoning.effort` accepts `none`; the
    role sets it, so the hidden channel is off and the output side is the schema's answer alone.
    """

    name: str = "openai"
    _client: Any = None

    def client(self) -> Any:
        # DEC-100, enforced exactly as it is for Groq: before the key, before the SDK import, so a
        # frozen session cannot construct a client at all.
        spend_freeze.enforce("openai")
        if self._client is None:
            key = os.environ.get("OPENAI_API_KEY")
            if not key:
                raise MissingApiKey("OPENAI_API_KEY is not set; put it in .env (never in git)")
            from openai import OpenAI

            self._client = OpenAI(api_key=key)
        return self._client

    def complete(
        self,
        *,
        model: str,
        messages: list[dict[str, Any]],
        schema: dict[str, Any] | None,
        params: dict[str, Any],
        seed: int | None,
    ) -> ProviderResponse:
        request = build_openai_request(
            model=model, messages=messages, schema=schema, params=params, seed=seed
        )

        try:
            response = self.client().chat.completions.create(**request)
        except Exception as exc:
            raise classify_error(exc) from exc

        usage = getattr(response, "usage", None)
        details = getattr(usage, "completion_tokens_details", None)
        return ProviderResponse(
            text=response.choices[0].message.content or "",
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
            # Reported for the record, NOT added to the output side: the vendor already counts
            # them there, and the ledger must match the bill.
            thinking_tokens=int(getattr(details, "reasoning_tokens", 0) or 0),
            raw={
                "id": getattr(response, "id", None),
                "model": getattr(response, "model", None),
                "transport": "standard",
            },
        )


def provider_for(name: str) -> Provider:
    if name == "groq":
        return GroqProvider()
    if name == "anthropic":
        return AnthropicProvider()
    if name == "openai":
        # DEC-109: planned, flag off. Reachable only if `second_strong.enabled` is turned on
        # AND the spend freeze has lifted; both refuse independently.
        return OpenAIProvider()
    if name == "gemini":
        # Retired by DEC-064 and `forbidden` in configs/models.yaml, so nothing reaches this
        # branch any more. Kept so the M1 pilot's stored rows stay re-readable.
        return GeminiProvider()
    raise ValueError(
        f"unknown provider {name!r}; configs/models.yaml uses groq or anthropic (DEC-064), "
        "with openai reserved for DEC-109"
    )
