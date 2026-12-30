"""The SPEND FREEZE (DEC-100): no paid call to Groq or Anthropic before a dated line is passed.

Why this exists and why it is not the $20 cap. `BudgetGuard` (DEC-004) answers *how much* may be
spent in total; it has nothing to say about *when*. Rehman has no budget at all until
**11 January 2027**, and $8.19 of unspent allowance means every cap in the project would happily
wave a call through today. This module is the second, orthogonal gate: a **date** below which the
answer is no regardless of how much headroom the ledger shows.

**Where it bites.** At the one place a real paid call can begin: the construction of a provider
SDK client. `GroqProvider.client()`, `providers.anthropic_client()` (which `AnthropicProvider` and
the whole Batch API path both go through) and `scripts/groq_tier_probe.py` all call `enforce()`
before they build a client. Nothing in this project can reach either provider without passing
through one of those three, so there is no route around this check that does not require editing
the code.

**What it deliberately does NOT block.** Cache replays. `LlmClient.complete` serves a cache hit
*before* it touches a provider, and `BatchClient.run` sweeps the cache before it projects or
submits, so a frozen session can still replay and store answers that were paid for in December.
That is the same rule the budget guard follows, for the same reason: refusing to re-read something
already bought buys nothing and loses work.

**There is no override flag, on purpose.** The only way to spend before the date is to edit
`spend_freeze.until` in `configs/models.yaml`, which is a tracked file — so lifting the freeze
early leaves a commit with Rehman's name on it rather than an environment variable nobody can
audit. A missing or empty `spend_freeze:` block means **no freeze**, so the file stays the single
authority and deleting the block is the documented way to end it.

**Consequence, recorded rather than smoothed over:** while the freeze holds, `pytest -m live`
fails instead of making its two smoke calls, and resuming an already-submitted batch would be
refused as well. No batch is outstanding (checked on 27 Dec 2026) and the live marker is
deselected by default, so neither costs anything now.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from agentdoctor.llm.budget import BudgetExceeded
from agentdoctor.llm.pricing import load_models
from agentdoctor.logging_setup import get_logger

log = get_logger("llm.spend_freeze")

#: Every provider this project can pay. Kept here rather than inferred from `roles:` so that a new
#: role cannot quietly add an unfrozen provider.
#: `openai` is here before any OpenAI call exists (PROPOSED DEC-109): the default has to cover a
#: provider from the day its code lands, or the first run under a new proposal would be the one
#: the freeze missed.
PAID_PROVIDERS = ("groq", "anthropic", "openai")


class SpendFrozen(BudgetExceeded):
    """Raised instead of making a paid call before the freeze date.

    Subclasses `BudgetExceeded` so that every driver which already stops cleanly on a refused
    call — the daily runner, the arm drivers, the batch path — stops cleanly on this too. The
    distinct class is what lets a caller, a test or a reader tell "out of money" from "not yet".
    """


@dataclass(frozen=True)
class FreezeSetting:
    """The `spend_freeze:` block of `configs/models.yaml`, parsed."""

    until: date | None
    providers: tuple[str, ...] = PAID_PROVIDERS
    decision: str = ""
    reason: str = ""

    def covers(self, provider: str) -> bool:
        return provider.strip().lower() in {p.lower() for p in self.providers}

    def active_on(self, day: date) -> bool:
        """True while `day` is strictly before `until`. The freeze lifts **on** the date."""
        return self.until is not None and day < self.until


def _as_date(value: Any) -> date:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    return datetime.strptime(str(value).strip(), "%Y-%m-%d").date()


def load_setting(path: Path | None = None) -> FreezeSetting:
    """Read the freeze from config. No block, or no `until`, means no freeze."""
    raw = load_models(path).get("spend_freeze") or {}
    until = raw.get("until")
    providers = raw.get("providers") or PAID_PROVIDERS
    return FreezeSetting(
        until=None if until in (None, "", "none") else _as_date(until),
        providers=tuple(str(p) for p in providers),
        decision=str(raw.get("decision", "")),
        reason=str(raw.get("reason", "")),
    )


def today() -> date:
    """UTC, because the ledger's `created_at` is UTC and the two must not disagree."""
    return datetime.now(UTC).date()


def is_frozen(provider: str, *, on: date | None = None, path: Path | None = None) -> bool:
    setting = load_setting(path)
    return setting.covers(provider) and setting.active_on(on or today())


def enforce(provider: str, *, on: date | None = None, path: Path | None = None) -> None:
    """Raise `SpendFrozen` if a paid call to `provider` is not allowed yet."""
    setting = load_setting(path)
    day = on or today()
    if not (setting.covers(provider) and setting.active_on(day)):
        return
    decision = f" ({setting.decision})" if setting.decision else ""
    reason = f" {setting.reason}" if setting.reason else ""
    log.warning(
        "paid call refused by the spend freeze",
        extra={"event": "spend_frozen", "provider": provider, "until": str(setting.until)},
    )
    raise SpendFrozen(
        f"paid call to {provider!r} refused: the spend freeze{decision} runs until "
        f"{setting.until} and today is {day}. Cache replays still work.{reason} "
        f"To lift it, edit spend_freeze.until in configs/models.yaml and commit that change."
    )


def status_line(*, on: date | None = None, path: Path | None = None) -> str:
    """One line for `agentdoctor budget` and `agentdoctor keys`."""
    setting = load_setting(path)
    day = on or today()
    if setting.until is None:
        return "spend freeze: none configured"
    if not setting.active_on(day):
        return f"spend freeze: LIFTED (ended {setting.until}, today {day})"
    days = (setting.until - day).days
    who = ", ".join(setting.providers)
    tag = f" {setting.decision}" if setting.decision else ""
    return (
        f"spend freeze:{tag} ACTIVE until {setting.until} ({days} day(s) to go) - "
        f"every paid call to {who} is refused; cache replays still work"
    )
