"""The audit DEC-107 was corrected by: a refused ResearchDesk turn is ALREADY asked twice.

DEC-107 as proposed was sized against *"a 400 is deliberately not retryable in the shared client, so
today a single refusal ends the turn"*. Every one of the 818 refused `researchdesk` 400s in the
ledger carries a `failed_generation` field, so `ProviderError.is_schema_failure` is true for all of
them and DEC-034's single repair retry already fires. These tests pin the three things that follow:
the classification, the attempt budget it implies, and the fact that a refused call is free.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

import pytest

from agentdoctor.llm.providers import ProviderError
from agentdoctor.researchdesk import cost, reask

REPO = Path(__file__).resolve().parents[1]
DB = REPO / "data" / "agentdoctor.db"

#: The two messages the provider actually sent, copied out of the ledger verbatim.
TOOL_USE_FAILED = (
    "Error code: 400 - {'error': {'message': \"Tool choice is none, but model called a tool\", "
    "'type': 'invalid_request_error', 'code': 'tool_use_failed', 'failed_generation': "
    '"We need to search for the answer."}}'
)
OUTPUT_PARSE_FAILED = (
    "Error code: 400 - {'error': {'message': \"Parsing failed. The model generated output that "
    "could not be parsed. Please adjust your prompt. See 'failed_generation' for more details.\", "
    "'type': 'invalid_request_error', 'code': 'output_parse_failed', 'failed_generation': "
    '"SEARCH: something"}}'
)


# ------------------------------------------------------------------ the classification


@pytest.mark.parametrize("message", [TOOL_USE_FAILED, OUTPUT_PARSE_FAILED])
def test_both_refusal_codes_are_already_treated_as_schema_failures(message: str) -> None:
    """Which is what grants them DEC-034's repair retry, whether or not anybody intended it."""
    error = ProviderError(message, status=400)
    assert error.is_schema_failure
    assert not error.is_retryable, "it is not a 5xx; the repair path is what re-asks it"


def test_a_400_with_no_failed_generation_is_not_re_asked() -> None:
    error = ProviderError("Error code: 400 - {'error': {'message': 'bad request'}}", status=400)
    assert not error.is_schema_failure


def test_the_client_grants_exactly_one_repair() -> None:
    from agentdoctor.llm import client

    assert client.MAX_JSON_REPAIRS == 1
    assert reask.EXISTING_ATTEMPTS == 1 + client.MAX_JSON_REPAIRS == 2


# ------------------------------------------------------------------ what it does to the sizing


def test_the_projection_is_rebased_on_two_attempts_rather_than_one() -> None:
    assert cost.EXISTING_ATTEMPTS == reask.EXISTING_ATTEMPTS == 2
    # Today's behaviour already reproduces the trial's measured loss of 6 of 200 runs.
    assert cost.lost_run_rate(2) == pytest.approx(6 / 200, abs=0.002)


def test_one_extra_attempt_brings_lost_runs_inside_one_percent() -> None:
    assert cost.lost_run_rate(2) > cost.MAX_LOST_RUN_SHARE
    assert cost.lost_run_rate(3) <= cost.MAX_LOST_RUN_SHARE
    assert cost.smallest_attempts_for() == reask.ACCEPTED_MAX_ATTEMPTS == 3


def test_the_independence_model_the_proposal_used_is_rejected_by_the_data() -> None:
    """It predicts 15.9% of runs lost at two attempts, against the 3.0% measured."""
    assert cost.lost_run_rate(2, conditional=None) == pytest.approx(0.159, abs=0.005)
    assert cost.lost_run_rate(2) == pytest.approx(0.031, abs=0.005)
    assert cost.smallest_attempts_for(conditional=None) == 4


def test_the_dollar_projection_does_not_rise_and_the_quota_one_does() -> None:
    """A refused call is billed nothing, so the extra attempt is free in money and not in quota."""
    assert cost.paid_call_factor(attempts=2) < 1.0
    assert cost.paid_call_factor(attempts=3) < 1.0
    assert cost.paid_call_factor(attempts=3) > cost.paid_call_factor(attempts=2)
    assert cost.retry_factor(attempts=3) > cost.retry_factor(attempts=2) > 1.0

    published = cost.full_plan().total_usd
    accepted = cost.full_plan(retries=cost.paid_call_factor(attempts=3)).total_usd
    assert accepted <= published, "DEC-107 cannot cost more than the plan already published"
    assert abs(accepted - published) < 0.01
    # The proposal's own figure, for the record: it quoted $3.2823 against this $2.7680 baseline.
    assert cost.full_plan(retries=cost.retry_factor(attempts=3)).total_usd > published


# ------------------------------------------------------------------ the ledger


@pytest.mark.skipif(not DB.exists(), reason="no ledger on this machine")
def test_every_refused_researchdesk_call_in_the_ledger_is_free_and_carries_the_field() -> None:
    conn = sqlite3.connect(DB)
    try:
        refused, priced, billed, tokens = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(list_price_usd), 0), COALESCE(SUM(billed_usd), 0), "
            "COALESCE(SUM(input_tokens + output_tokens), 0) FROM llm_calls "
            "WHERE purpose = 'researchdesk' AND status != 'ok'"
        ).fetchone()
        four_hundreds = conn.execute(
            "SELECT COUNT(*), SUM(CASE WHEN response_json LIKE '%failed_generation%' THEN 1 ELSE 0 "
            "END) FROM llm_calls WHERE purpose = 'researchdesk' AND status = 'error_400'"
        ).fetchone()
    finally:
        conn.close()

    assert refused == 913
    assert (priced, billed, tokens) == (0.0, 0.0, 0), "a refused call is billed nothing"
    total_400s, with_field = four_hundreds
    assert total_400s == 818
    assert with_field == total_400s, (
        "every refused 400 carries failed_generation, which is why the shared client already "
        "re-asks all of them"
    )
