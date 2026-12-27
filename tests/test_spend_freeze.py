"""The spend freeze (DEC-100): no paid call to Groq or Anthropic before 11 January 2027.

Two things are pinned here and they are different claims:

1. the **arithmetic** — the window, its edges and the config parsing — tested against injected
   dates so it does not change meaning as the real date moves past the line;
2. the **wiring** — that the three places which can build a real provider client all refuse. This
   is the half that matters, because a correct date comparison nobody calls stops nothing.

Both providers are tested separately: the brief says Groq *and* Anthropic, and a check that
happened to cover only the one the batch path uses would pass a one-provider implementation.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
import yaml

from agentdoctor.llm import providers, spend_freeze
from agentdoctor.llm.budget import BudgetExceeded
from agentdoctor.llm.spend_freeze import SpendFrozen
from agentdoctor.paths import CONFIGS_DIR

BEFORE = date(2026, 12, 27)  # the day DEC-100 was written
LIFT = date(2027, 1, 11)  # Rehman's first day with a budget


def write_config(tmp_path: Path, block: object) -> Path:
    """A minimal models.yaml carrying only the block under test."""
    path = tmp_path / "models.yaml"
    path.write_text(yaml.safe_dump({"spend_freeze": block} if block else {}), encoding="utf-8")
    return path


# --------------------------------------------------------------------- the real config


def test_the_committed_config_freezes_both_providers_until_11_january_2027() -> None:
    """The value Rehman asked for, read from the file the code actually reads."""
    setting = spend_freeze.load_setting()
    assert setting.until == LIFT
    assert setting.decision == "DEC-100"
    assert setting.covers("groq")
    assert setting.covers("anthropic")


def test_the_freeze_is_active_today_and_lifts_on_the_date() -> None:
    """The boundary is `<`, so 11 Jan is the first day a call may be made, not the last blocked."""
    assert spend_freeze.is_frozen("groq", on=BEFORE)
    assert spend_freeze.is_frozen("anthropic", on=BEFORE)
    assert spend_freeze.is_frozen("groq", on=date(2027, 1, 10))
    assert not spend_freeze.is_frozen("groq", on=LIFT)
    assert not spend_freeze.is_frozen("anthropic", on=LIFT)
    assert not spend_freeze.is_frozen("groq", on=date(2027, 6, 1))


def test_enforce_raises_for_both_providers_before_the_date() -> None:
    for provider in ("groq", "anthropic"):
        with pytest.raises(SpendFrozen, match="2027-01-11"):
            spend_freeze.enforce(provider, on=BEFORE)
        # ...and says nothing after it.
        spend_freeze.enforce(provider, on=LIFT)


def test_the_refusal_is_a_budget_refusal_so_every_driver_already_stops_on_it() -> None:
    """`SpendFrozen` must be catchable as `BudgetExceeded`, which is what the drivers stop on."""
    assert issubclass(SpendFrozen, BudgetExceeded)
    with pytest.raises(BudgetExceeded):
        spend_freeze.enforce("groq", on=BEFORE)


def test_the_message_names_the_date_the_providers_and_how_to_lift_it() -> None:
    with pytest.raises(SpendFrozen) as caught:
        spend_freeze.enforce("anthropic", on=BEFORE)
    message = str(caught.value)
    assert "2027-01-11" in message
    assert "anthropic" in message
    assert "configs/models.yaml" in message
    # A frozen session must not be told its cached work is unreachable too.
    assert "Cache replays still work" in message


# ----------------------------------------------------------------------- config parsing


def test_no_block_means_no_freeze(tmp_path: Path) -> None:
    """Deleting the block is the documented way to end the freeze, so it must really end it."""
    path = write_config(tmp_path, None)
    assert spend_freeze.load_setting(path).until is None
    assert not spend_freeze.is_frozen("groq", on=BEFORE, path=path)
    spend_freeze.enforce("groq", on=BEFORE, path=path)


def test_a_provider_outside_the_list_is_not_frozen(tmp_path: Path) -> None:
    path = write_config(tmp_path, {"until": "2027-01-11", "providers": ["anthropic"]})
    assert spend_freeze.is_frozen("anthropic", on=BEFORE, path=path)
    assert not spend_freeze.is_frozen("groq", on=BEFORE, path=path)


def test_provider_names_are_matched_case_insensitively(tmp_path: Path) -> None:
    path = write_config(tmp_path, {"until": "2027-01-11", "providers": ["Anthropic"]})
    assert spend_freeze.is_frozen("anthropic", on=BEFORE, path=path)


def test_a_date_written_as_a_string_parses(tmp_path: Path) -> None:
    """PyYAML reads an unquoted 2027-01-11 as a `date` and a quoted one as `str`; both must work."""
    path = write_config(tmp_path, {"until": "2027-01-11"})
    assert spend_freeze.load_setting(path).until == LIFT


def test_status_line_says_active_before_and_lifted_after() -> None:
    active = spend_freeze.status_line(on=BEFORE)
    assert "ACTIVE" in active and "2027-01-11" in active and "15 day(s)" in active
    assert "groq" in active and "anthropic" in active
    assert "LIFTED" in spend_freeze.status_line(on=LIFT)


def test_the_budget_report_shows_the_freeze_beside_the_remaining_headroom() -> None:
    """$8 of unspent cap is exactly the figure that reads as permission; the line must be there."""
    from agentdoctor.llm.budget import Spend, format_budget_report

    report = format_budget_report(Spend(paid_usd=11.8136, list_usd=11.8136, n_calls=8292), 20.0)
    assert "spend freeze" in report


# ------------------------------------------------------------------------- the wiring


def test_the_committed_config_is_the_one_the_providers_read() -> None:
    """Guards against a test that passes on a tmp file while the real path is unwired."""
    assert (CONFIGS_DIR / "models.yaml").exists()
    assert "spend_freeze" in (CONFIGS_DIR / "models.yaml").read_text(encoding="utf-8")


def test_groq_provider_refuses_to_build_a_client(monkeypatch: pytest.MonkeyPatch) -> None:
    """Checked before the key, so this fails the same way with or without GROQ_API_KEY set."""
    monkeypatch.setenv("GROQ_API_KEY", "not-a-key-this-call-never-happens")
    monkeypatch.setattr(spend_freeze, "today", lambda: BEFORE)
    with pytest.raises(SpendFrozen):
        providers.GroqProvider().client()


def test_groq_provider_refuses_even_with_no_key_set(monkeypatch: pytest.MonkeyPatch) -> None:
    """The freeze must be reported rather than a missing key the user would then go and fix."""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setattr(spend_freeze, "today", lambda: BEFORE)
    with pytest.raises(SpendFrozen):
        providers.GroqProvider().client()


def test_anthropic_client_refuses_to_be_built(monkeypatch: pytest.MonkeyPatch) -> None:
    """This is the function the Batch API path uses, so freezing it freezes every strong arm."""
    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-key-this-call-never-happens")
    monkeypatch.setattr(spend_freeze, "today", lambda: BEFORE)
    with pytest.raises(SpendFrozen):
        providers.anthropic_client()
    # ...including when a key is passed in directly rather than read from the environment.
    with pytest.raises(SpendFrozen):
        providers.anthropic_client(api_key="not-a-key-this-call-never-happens")


def test_the_batch_runner_cannot_reach_the_api_while_frozen(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The strong arm is a batch arm, so freezing `anthropic_client` must freeze `api()` with it."""
    import sqlite3

    from agentdoctor.llm.batch import AnthropicBatchRunner

    monkeypatch.setenv("ANTHROPIC_API_KEY", "not-a-key-this-call-never-happens")
    monkeypatch.setattr(spend_freeze, "today", lambda: BEFORE)
    conn = sqlite3.connect(":memory:")
    try:
        with pytest.raises(SpendFrozen):
            AnthropicBatchRunner(conn=conn).api()
    finally:
        conn.close()


def test_the_tier_probe_script_refuses_before_it_reads_a_key(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one paid call that does not go through `GroqProvider`, so it is wired separately."""
    import importlib.util

    from agentdoctor.paths import REPO_ROOT

    spec = importlib.util.spec_from_file_location(
        "groq_tier_probe", REPO_ROOT / "scripts" / "groq_tier_probe.py"
    )
    assert spec and spec.loader
    probe_script = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(probe_script)

    monkeypatch.setenv("GROQ_API_KEY", "not-a-key-this-call-never-happens")
    monkeypatch.setattr(spend_freeze, "today", lambda: BEFORE)
    with pytest.raises(SpendFrozen):
        probe_script.probe()


def test_every_sdk_client_constructor_in_the_project_is_covered() -> None:
    """A structural check, so a NEW client constructor cannot be added without noticing this.

    The freeze is only as total as the list of places that build a client. Rather than trust that
    list to a comment, this finds them. Files, not line numbers: pinning a line number would turn
    any unrelated edit above it into a red test, which trains people to update the expected value
    without reading it.
    """
    import re

    from agentdoctor.paths import REPO_ROOT

    pattern = re.compile(r"(?<![\w.])(?:Groq|anthropic\.Anthropic)\(")
    found: dict[str, int] = {}
    for path in sorted((REPO_ROOT / "src").rglob("*.py")) + sorted(
        (REPO_ROOT / "scripts").glob("*.py")
    ):
        lines = path.read_text(encoding="utf-8").splitlines()
        hits = sum(1 for line in lines if pattern.search(line))
        if hits:
            found[path.relative_to(REPO_ROOT).as_posix()] = hits
    assert found == {
        "scripts/groq_tier_probe.py": 1,
        "src/agentdoctor/llm/providers.py": 2,  # Groq, and anthropic.Anthropic
    }, f"a client constructor moved or was added; wire spend_freeze.enforce into it: {found}"
