"""DEC-107's re-ask: off by default, bounded when on, and never silent.

**Every call here is mocked.** The fake client returns whatever the test tells it to, so these
tests cost nothing, need no network, and — the point — can produce a provider refusal on demand,
which is the thing the real provider only does by accident.

What must hold, in the order it matters:

1. **off by default** — the shipped config and the shipped dataclass both give one attempt, so the
   behaviour is byte-identical to the behaviour before this existed;
2. **bounded when on** — a fixed attempt budget, never a loop that runs until it works;
3. **never silent** — the re-asks and the rescues are counted separately, so "we asked three times"
   is visible in the report rather than hidden in a success rate;
4. **only the refusals it is for** — an empty reply, a 429 or a 5xx must not come through here.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from agentdoctor.researchdesk import reask
from agentdoctor.researchdesk.live import TECHNICAL_FAILURE, LedgeredClient

REPO = Path(__file__).resolve().parents[1]


@dataclass
class FakeRecord:
    """What `LlmClient.complete` hands back, reduced to the fields `live.py` reads."""

    status: str = "ok"
    text: str = "FOUND: [A paragraph] something"
    output_tokens: int = 120
    list_price_usd: float = 0.0
    response_json: str = ""


@dataclass
class FakeClient:
    """A scripted `LlmClient`. Each call pops the next record; the last one repeats."""

    script: list[FakeRecord] = field(default_factory=list)
    calls: int = 0

    def complete(self, **kwargs: Any) -> tuple[None, FakeRecord]:
        record = self.script[min(self.calls, len(self.script) - 1)]
        self.calls += 1
        return None, record


def refused(code: str = "tool_use_failed") -> FakeRecord:
    return FakeRecord(
        status="error_400",
        text="",
        output_tokens=0,
        response_json=(
            "{\"error\": \"Error code: 400 - {'error': {'message': 'Tool choice is none, but "
            f"model called a tool', 'type': 'invalid_request_error', 'code': '{code}'}}}}\""
        ),
    )


def client_for(script: list[FakeRecord], setting: reask.ReaskSetting) -> LedgeredClient:
    return LedgeredClient(
        client=FakeClient(script=script),  # type: ignore[arg-type]
        run_id="rd-test-0",
        temperature=0.7,
        reask=setting,
    )


def _text_of(record: FakeRecord) -> str:  # the shape live._text_of expects
    return record.text


@pytest.fixture(autouse=True)
def _patch_text_of(monkeypatch: pytest.MonkeyPatch) -> None:
    """`live._text_of` reads a real record; point it at the fake's `text`."""
    monkeypatch.setattr("agentdoctor.researchdesk.live._text_of", _text_of)


# --------------------------------------------------------------------------- 1. off by default


def test_the_shipped_config_has_it_off() -> None:
    setting = reask.load_setting()
    assert setting.enabled is False
    # DEC-107 as audited on 31 Dec 2026: "off" means the budget already in force, which is two
    # provider attempts -- the first, plus DEC-034's repair retry, which fires on every one of
    # these refusals because they all carry `failed_generation`. This module adds nothing.
    assert setting.attempts == reask.EXISTING_ATTEMPTS
    assert setting.extra_attempts == 0 and not setting.adds_anything


def test_the_shipped_config_names_a_small_budget_and_the_two_codes() -> None:
    """Off, but readable: Rehman has to be able to see what he would be turning on."""
    from agentdoctor.llm.pricing import load_models

    raw = (load_models()["researchdesk"])["reask_on_refusal"]
    assert raw["enabled"] is False
    assert raw["max_attempts"] == reask.ACCEPTED_MAX_ATTEMPTS == 3
    assert raw["codes"] == ["tool_use_failed", "output_parse_failed"]


def test_the_accepted_budget_is_one_extra_attempt_over_what_already_happens() -> None:
    """DEC-107's whole correction in one assertion."""
    setting = reask.ReaskSetting(enabled=True, max_attempts=reask.ACCEPTED_MAX_ATTEMPTS)
    assert setting.attempts == 3
    assert setting.extra_attempts == 1, "two of the three already happen inside LlmClient"


def test_the_two_modules_agree_on_how_many_attempts_already_happen() -> None:
    from agentdoctor.researchdesk import cost

    assert reask.EXISTING_ATTEMPTS == cost.EXISTING_ATTEMPTS == 2


def test_a_refusal_with_the_feature_off_is_a_technical_failure_after_one_call() -> None:
    desk = client_for([refused()], reask.ReaskSetting())
    assert desk.complete("Researcher", "prompt") == TECHNICAL_FAILURE
    assert desk.client.calls == 1, "a refusal must not be re-asked while the feature is off"
    assert desk.reasks == 0
    assert desk.provider_failures == 1


# --------------------------------------------------------------------------- 2. bounded when on


def test_a_refusal_is_re_asked_up_to_the_budget_and_then_gives_up() -> None:
    setting = reask.ReaskSetting(enabled=True, max_attempts=3)
    desk = client_for([refused()], setting)  # refuses every time
    assert desk.complete("Researcher", "prompt") == TECHNICAL_FAILURE
    # One extra call from this module. The fake client makes one provider attempt per call, where
    # the real one makes two for these codes, so three *provider* attempts is 1 + 1 here.
    assert desk.client.calls == 1 + setting.extra_attempts == 2
    assert desk.reasks == 1
    assert desk.reask_rescued == 0
    assert desk.technical_failures == 1


def test_a_bigger_budget_buys_proportionally_more_attempts() -> None:
    setting = reask.ReaskSetting(enabled=True, max_attempts=5)
    desk = client_for([refused()], setting)
    assert desk.complete("Researcher", "prompt") == TECHNICAL_FAILURE
    assert setting.extra_attempts == 3
    assert desk.client.calls == 4 and desk.reasks == 3


def test_a_rescued_turn_returns_the_reply_and_is_counted(_patch_text_of: None) -> None:
    setting = reask.ReaskSetting(enabled=True, max_attempts=3)
    desk = client_for([refused(), FakeRecord(text="FOUND: [P] it worked")], setting)
    assert desk.complete("Researcher", "prompt") == "FOUND: [P] it worked"
    assert desk.client.calls == 2, "it stops as soon as it has a reply"
    assert desk.reasks == 1 and desk.reask_rescued == 1
    assert desk.technical_failures == 0


def test_the_budget_cannot_be_turned_into_a_loop() -> None:
    """`max_attempts` is a number, and a silly one is still bounded.

    A total below what already happens adds nothing rather than subtracting: this module cannot
    take away the client's own repair retry, so a configured 0 or -5 is read as "no extra".
    """
    for silly in (0, -5, 1, 2):
        setting = reask.ReaskSetting(enabled=True, max_attempts=silly)
        assert setting.attempts == reask.EXISTING_ATTEMPTS
        assert setting.extra_attempts == 0 and not setting.adds_anything
    assert reask.ReaskSetting(enabled=False, max_attempts=99).attempts == reask.EXISTING_ATTEMPTS


# --------------------------------------------------------------------------- 3. never silent


def test_every_attempt_is_a_real_logged_call() -> None:
    """Each attempt appends to `calls` and to `error_codes`, so the ledger and the report see it."""
    setting = reask.ReaskSetting(enabled=True, max_attempts=3)
    desk = client_for([refused()], setting)
    desk.complete("Researcher", "prompt")
    expected = 1 + setting.extra_attempts
    assert len(desk.calls) == expected, "an unrecorded attempt is one nobody can audit"
    assert desk.error_codes["tool_use_failed"] == expected
    assert desk.errors == expected


def test_a_rescue_does_not_erase_the_refusal_that_preceded_it() -> None:
    setting = reask.ReaskSetting(enabled=True, max_attempts=3)
    desk = client_for([refused(), FakeRecord()], setting)
    desk.complete("Researcher", "prompt")
    assert desk.errors == 1 and desk.error_codes["tool_use_failed"] == 1
    assert desk.reasks == 1, "the extra attempt must stay visible after it succeeds"


# --------------------------------------------------------------------------- 4. only its own cases


def test_an_empty_reply_is_not_re_asked_by_this_path() -> None:
    """An HTTP 200 with no text has its own retry at a bigger ceiling; this must not double it."""
    setting = reask.ReaskSetting(enabled=True, max_attempts=3)
    desk = client_for([FakeRecord(text=""), FakeRecord(text="")], setting)
    assert desk.complete("Researcher", "prompt") == TECHNICAL_FAILURE
    assert desk.reasks == 0, "the empty-reply path must not go through the re-ask"
    assert desk.empty_first_try == 1
    assert desk.client.calls == 2, "one attempt plus the existing bigger-ceiling retry"


@pytest.mark.parametrize("code", ["rate_limit_exceeded", "server_error", "json_validate_failed"])
def test_a_refusal_outside_the_list_is_not_re_asked(code: str) -> None:
    setting = reask.ReaskSetting(enabled=True, max_attempts=3)
    desk = client_for([refused(code)], setting)
    assert desk.complete("Researcher", "prompt") == TECHNICAL_FAILURE
    assert desk.reasks == 0, f"{code} is somebody else's retry, not this one"
    assert desk.client.calls == 1


def test_the_setting_reads_a_file_and_defaults_to_off(tmp_path: Path) -> None:
    missing = tmp_path / "models.yaml"
    missing.write_text("roles: {}\n", encoding="utf-8")
    assert reask.load_setting(missing).enabled is False
    turned_on = tmp_path / "on.yaml"
    turned_on.write_text(
        "researchdesk:\n  reask_on_refusal:\n    enabled: true\n    max_attempts: 3\n",
        encoding="utf-8",
    )
    setting = reask.load_setting(turned_on)
    assert setting.enabled is True and setting.attempts == 3 and setting.extra_attempts == 1
    assert setting.covers("tool_use_failed") and not setting.covers("rate_limit_exceeded")

    # Enabled but with a total that adds nothing covers nothing, so no code is re-asked here.
    inert = tmp_path / "inert.yaml"
    inert.write_text(
        "researchdesk:\n  reask_on_refusal:\n    enabled: true\n    max_attempts: 2\n",
        encoding="utf-8",
    )
    assert not reask.load_setting(inert).covers("tool_use_failed")


def test_nothing_turns_it_on_from_an_environment_variable() -> None:
    """DEC-100's lesson: a behaviour change that costs money should leave a commit behind."""
    source = (REPO / "src" / "agentdoctor" / "researchdesk" / "reask.py").read_text(
        encoding="utf-8"
    )
    code = "\n".join(
        line for line in source.splitlines() if not line.lstrip().startswith(("#", '"""', "*"))
    )
    for forbidden in ("os.environ", "getenv", "environ["):
        assert forbidden not in code, f"the setting can be turned on through {forbidden}"
