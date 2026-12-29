"""Re-ask a refused agent turn, a fixed number of times, **off by default**.

**PROPOSED DEC-107. Not approved.** The setting lives in `configs/models.yaml` under
`researchdesk.reask_on_refusal` and ships `enabled: false`, so nothing in this module runs unless
somebody turns it on deliberately and commits that change.

**What it is for.** At temperature 0.7 the 25 December trial lost 11–14.5% of its runs to provider
refusals — `tool_use_failed`, *"Tool choice is none, but model called a tool"* — against **0%** at
temperature 0, where the app was also near-deterministic and therefore useless for the paired
design (DEC-098). Groq's API reference says `tool_choice` defaults to `none` when no tools are
sent, so **the request is already as strict as the API allows**: what varies is the sample. A 400
is deliberately not retryable in the shared client (5xx and transport only), so today a
single refusal ends the turn and the run is dropped.

**What it must not do: make the failure invisible.** Three things keep it honest, and all three are
tested: the attempt budget is a small fixed number, every attempt is a real logged call, and the
counts — refusals, re-asks, rescues, and turns still refused — are reported separately. A turn that
is still refused after the last attempt is a `TECHNICAL_FAILURE` exactly as it is today.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

#: What ships, and what is used when the config says nothing: one attempt, which is today's
#: behaviour exactly.
DEFAULT_MAX_ATTEMPTS = 1

#: The refusals this is for. A 429 or a 5xx is the shared client's to retry, and a schema
#: failure has its own repair path; re-asking either here would be a second loop over the first.
DEFAULT_CODES: tuple[str, ...] = ("tool_use_failed", "output_parse_failed")


@dataclass(frozen=True)
class ReaskSetting:
    """How many times a refused turn may be asked again, and for which refusals."""

    enabled: bool = False
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    codes: tuple[str, ...] = DEFAULT_CODES

    @property
    def attempts(self) -> int:
        """Total attempts per turn, first included. 1 when off, so the caller needs no branch."""
        return max(1, self.max_attempts) if self.enabled else 1

    def covers(self, code: str | None) -> bool:
        return bool(self.enabled and code and code in self.codes)


def load_setting(path: Path | None = None) -> ReaskSetting:
    """Read `researchdesk.reask_on_refusal` from `configs/models.yaml`.

    A missing block, a missing key or `enabled: false` all mean **off**, which is the shipped
    state. There is no environment variable, for the same reason DEC-100's freeze has none: a
    change of behaviour that costs money should leave a commit behind.
    """
    from agentdoctor.llm.pricing import load_models

    raw: dict[str, Any] = {}
    if path is None:
        raw = (load_models().get("researchdesk") or {}).get("reask_on_refusal") or {}
    else:
        from agentdoctor.llm.pricing import load_yaml

        raw = (load_yaml(path).get("researchdesk") or {}).get("reask_on_refusal") or {}

    codes = raw.get("codes") or list(DEFAULT_CODES)
    return ReaskSetting(
        enabled=bool(raw.get("enabled", False)),
        max_attempts=int(raw.get("max_attempts", DEFAULT_MAX_ATTEMPTS) or DEFAULT_MAX_ATTEMPTS),
        codes=tuple(str(code) for code in codes),
    )
