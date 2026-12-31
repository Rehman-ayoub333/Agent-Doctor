"""DEC-109's second strong model, tested entirely against mocks. $0, no network.

The proposal is **not approved**, so the point of these tests is mostly what *cannot* happen:

* arm `A8` refuses before it prices anything, and the refusal names the flag;
* the role it would use does not resolve at all while the flag is off;
* the spend freeze covers `openai` — both from the default and from the config's own list;
* the batch transport refuses a non-Anthropic provider rather than quietly costing twice;
* and the provider itself, exercised with a fake client, sends the request the vendor's page
  describes and records hidden reasoning tokens **without** adding them to the output side.

Nothing here installs or imports the OpenAI SDK: `OpenAIProvider` imports it inside `client()`,
and every test below injects `_client` instead.
"""

from __future__ import annotations

import datetime as dt
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from agentdoctor.diagnose import arms
from agentdoctor.llm import pricing, providers, spend_freeze

REPO = Path(__file__).resolve().parents[1]
MODELS = REPO / "configs" / "models.yaml"


def config() -> dict:
    return yaml.safe_load(MODELS.read_text(encoding="utf-8"))


# ------------------------------------------------------- it ships off, and stays off


def test_the_proposal_ships_disabled() -> None:
    assert config()["second_strong"]["enabled"] is False, (
        "DEC-109 is a proposal; enabling it is Rehman's decision and a separate commit"
    )


def test_the_proposed_role_is_not_in_roles() -> None:
    """Out of `roles:` on purpose, so a typo raises instead of reaching an uncalled vendor."""
    raw = config()
    assert "strong_b" not in raw["roles"]
    assert "strong_b" in raw["roles_proposed"]


def test_the_role_does_not_resolve_while_the_flag_is_off() -> None:
    with pytest.raises(KeyError):
        pricing.model_for_role("strong_b")


def test_the_role_resolves_once_the_flag_is_on(tmp_path: Path) -> None:
    """The same file with one value changed, so the test pins the flag and not the plumbing."""
    raw = config()
    raw["second_strong"]["enabled"] = True
    path = tmp_path / "models.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    pricing.load_models.cache_clear()
    try:
        model, provider, params = pricing.model_for_role("strong_b", path=path)
    finally:
        pricing.load_models.cache_clear()
    assert provider == "openai"
    assert model == raw["roles_proposed"]["strong_b"]["model"]
    # The frozen strong role's cap, unchanged: the bound on the bill is not tuned to fit.
    assert params["max_output_tokens"] == raw["roles"]["strong"]["params"]["max_output_tokens"]
    assert params["reasoning_effort"] == "none"


def test_arm_a8_refuses_before_it_prices_anything() -> None:
    with pytest.raises(arms.ProposalNotApproved) as caught:
        arms.require_second_strong("A8")
    message = str(caught.value)
    assert "second_strong.enabled" in message
    assert "DEC-109" in message
    assert "NOT APPROVED" in message


def test_the_dry_run_refuses_a8_without_touching_the_database() -> None:
    """`dry_run_arm`'s first act on a proposed arm is the refusal, so `conn=None` is enough."""
    with pytest.raises(arms.ProposalNotApproved):
        arms.dry_run_arm(None, arm="A8", dataset="testB")  # type: ignore[arg-type]


def test_the_four_frozen_arms_are_untouched() -> None:
    assert arms.FROZEN_ARMS == ("A1", "A2", "A3", "A4")
    assert "A8" not in arms.FROZEN_ARMS
    # A8 reuses A4's view and nothing else: a difference between them must be the model.
    assert arms.ARMS["A8"][1] == arms.ARMS["A4"][1]


def test_an_approved_arm_is_not_gated() -> None:
    for arm in ("A1", "A2", "A3", "A4", "A5", "A6", "A7"):
        arms.require_second_strong(arm)  # no raise


# ------------------------------------------------------------------- the spend freeze


def test_openai_is_a_paid_provider_by_default() -> None:
    assert "openai" in spend_freeze.PAID_PROVIDERS


def test_the_configs_own_freeze_list_covers_openai() -> None:
    """The config list OVERRIDES the default, so a provider missing there is one left uncovered."""
    assert "openai" in config()["spend_freeze"]["providers"]
    assert spend_freeze.load_setting().covers("openai")


def test_the_freeze_refuses_an_openai_client_before_the_date() -> None:
    setting = spend_freeze.load_setting()
    assert setting.until is not None
    assert setting.active_on(setting.until - dt.timedelta(days=1))
    provider = providers.OpenAIProvider()
    with pytest.raises(spend_freeze.SpendFrozen):
        provider.client()


# ------------------------------------------------------- the provider, against a fake


class FakeCompletions:
    def __init__(self, response, record: dict) -> None:
        self._response, self._record = response, record

    def create(self, **request):
        self._record.update(request)
        return self._response


def fake_client(*, text: str, prompt: int, completion: int, reasoning: int, record: dict):
    response = SimpleNamespace(
        id="resp_1",
        model="gpt-6.1-terra",
        choices=[SimpleNamespace(message=SimpleNamespace(content=text))],
        usage=SimpleNamespace(
            prompt_tokens=prompt,
            completion_tokens=completion,
            completion_tokens_details=SimpleNamespace(reasoning_tokens=reasoning),
        ),
    )
    return SimpleNamespace(chat=SimpleNamespace(completions=FakeCompletions(response, record)))


def test_the_provider_sends_what_the_vendors_page_describes(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The freeze is checked in `client()` on every call, exactly as it is for Groq, so a test that
    # exercises the REQUEST has to stand it down. That the real one fires is pinned above.
    monkeypatch.setattr(providers.spend_freeze, "enforce", lambda _provider: None)
    record: dict = {}
    provider = providers.OpenAIProvider(
        _client=fake_client(text="{}", prompt=10, completion=5, reasoning=0, record=record)
    )
    provider.complete(
        model="gpt-6.1-terra",
        messages=[{"role": "user", "content": "hi"}],
        schema={"type": "object"},
        params={"max_output_tokens": 1600, "reasoning_effort": "none", "temperature": 0},
        seed=0,
    )
    assert record["model"] == "gpt-6.1-terra"
    assert record["max_completion_tokens"] == 1600
    assert record["reasoning_effort"] == "none"
    assert record["response_format"]["type"] == "json_schema"
    assert record["response_format"]["json_schema"]["strict"] is True
    # Recorded in the role, deliberately NOT sent: the reasoning models reject it (DEC-064's
    # reason for the same omission on claude-sonnet-5-5).
    assert "temperature" not in record


def test_hidden_reasoning_is_recorded_but_not_added_to_the_output_side(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The vendor counts reasoning inside `completion_tokens`. Adding it again overstates the bill.

    This is the one arithmetic mistake that would silently inflate every cost row for this
    provider, so it is pinned rather than trusted.
    """
    monkeypatch.setattr(providers.spend_freeze, "enforce", lambda _provider: None)
    record: dict = {}
    provider = providers.OpenAIProvider(
        _client=fake_client(text='{"ok":1}', prompt=7000, completion=900, reasoning=800,
                            record=record)
    )
    response = provider.complete(
        model="gpt-6.1-terra",
        messages=[{"role": "user", "content": "hi"}],
        schema=None,
        params={"max_output_tokens": 1600},
        seed=None,
    )
    assert response.input_tokens == 7000
    assert response.output_tokens == 900, "reasoning must not be added on top of the vendor's own"
    assert response.thinking_tokens == 800
    assert response.raw["transport"] == "standard"
    assert "seed" not in record


def test_provider_for_resolves_openai() -> None:
    assert isinstance(providers.provider_for("openai"), providers.OpenAIProvider)


def test_an_unknown_provider_still_refuses() -> None:
    with pytest.raises(ValueError, match="unknown provider"):
        providers.provider_for("acme")


# ---------------------------------------------------------------- the costing, pinned


def test_both_candidates_are_priced_from_their_own_pages() -> None:
    prices = yaml.safe_load((REPO / "configs" / "pricing.yaml").read_text(encoding="utf-8"))
    for model, standard, batch in (
        ("gpt-6.1-terra", (1.00, 5.00), (0.50, 2.50)),
        ("gpt-6.2-sol", (2.00, 10.00), (1.00, 5.00)),
    ):
        entry = prices["models"][model]["prices"][0]
        assert prices["models"][model]["provider"] == "openai"
        assert (entry["input"], entry["output"]) == standard
        assert (entry["input_batch"], entry["output_batch"]) == batch
        assert entry["source"].startswith("https://")
        assert entry["checked"] == dt.date(2026, 12, 30)


def test_the_like_for_like_candidate_costs_what_the_current_strong_model_costs() -> None:
    """`gpt-6.2-sol` is the clean comparison precisely because the price is identical."""
    prices = yaml.safe_load((REPO / "configs" / "pricing.yaml").read_text(encoding="utf-8"))
    sol = prices["models"]["gpt-6.2-sol"]["prices"][0]
    sonnet = prices["models"]["claude-sonnet-5-5"]["prices"][0]
    for field in ("input", "output", "input_batch", "output_batch"):
        assert sol[field] == sonnet[field]


# ------------------------------------------------- the transport that is NOT built


def test_the_openai_batch_transport_is_now_built_so_the_guard_no_longer_refuses_a8(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Built 31 Dec 2026 (`llm/openai_batch.py`). This test asserted the opposite until then.

    The guard existed because a projection made at **batch** prices would have been spent at
    standard ones — $4.12 for both sets against the $2.50 limit. With the transport built that
    reason is gone, and **every other guard still stands**: the flag is off, so
    `require_second_strong` refuses the arm, and `spend_freeze` refuses at the point a client would
    be constructed.
    """
    raw = config()
    raw["second_strong"]["enabled"] = True
    path = tmp_path / "models.yaml"
    path.write_text(yaml.safe_dump(raw), encoding="utf-8")
    pricing.load_models.cache_clear()
    monkeypatch.setattr(
        arms, "model_for_role", lambda role: pricing.model_for_role(role, path=path)
    )
    try:
        arms.require_batch_transport("strong_b")
    finally:
        pricing.load_models.cache_clear()
    assert set(arms.BATCH_TRANSPORTS) == {"anthropic", "openai"}
    import importlib

    for module in arms.BATCH_TRANSPORTS.values():
        assert importlib.import_module(module), f"{module} is named as built, so it must import"


def test_a_provider_with_no_batch_transport_is_still_refused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The guard is a list of what exists, not a special case for one vendor."""
    monkeypatch.setattr(
        arms, "model_for_role", lambda role: ("some-model", "a-new-vendor", {})
    )
    with pytest.raises(arms.BatchTransportMissing) as caught:
        arms.require_batch_transport("strong_b")
    message = str(caught.value)
    assert "no batch transport is built" in message
    assert "a-new-vendor" in message


def test_the_frozen_strong_role_still_passes_the_same_check() -> None:
    """The guard must not be a new obstacle for the arm that has been running all along."""
    arms.require_batch_transport("strong")


def test_the_proposed_role_is_marked_batch() -> None:
    """If it were not, the $2.06 projection would be a $4.12 run."""
    assert config()["roles_proposed"]["strong_b"]["batch"] is True
