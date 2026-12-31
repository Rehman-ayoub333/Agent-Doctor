"""DEC-112's arithmetic: the flake rate, and what each regression rule does to a clean study.

The estimator and the probability calculation are tested on hand-built data, so neither depends on
the ledger being present. One test does read the ledger, and skips if it is not there.
"""

from __future__ import annotations

import importlib.util
import math
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _module():
    spec = importlib.util.spec_from_file_location(
        "rq3_regression_rule", REPO / "scripts" / "rq3_regression_rule.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


RR = _module()


# ------------------------------------------------------------------ the estimator


def test_a_question_whose_runs_all_agree_contributes_no_flake() -> None:
    # C(5,3) = 10 stable triples, each leaving 2 later runs: 20 opportunities, none taken.
    assert RR.flake_counts(["paris", "paris", "paris", "paris", "paris"]) == (0, 20)


def test_one_odd_run_out_of_five_is_counted_once_per_stable_triple() -> None:
    """Four agreeing runs and one that differs: C(4,3) = 4 stable triples, each with 2 others."""
    bad, total = RR.flake_counts(["paris", "paris", "paris", "paris", "lyon"])
    assert total == 4 * 2
    assert bad == 4, "every stable triple sees the odd run exactly once"
    assert bad / total == 0.5


def test_a_question_with_no_stable_triple_contributes_nothing() -> None:
    assert RR.flake_counts(["a", "b", "c", "d"]) == (0, 0)
    assert RR.flake_counts(["a", "a"]) == (0, 0), "fewer runs than it takes to look stable"


def test_a_run_that_answered_nothing_can_never_look_stable_and_always_fails() -> None:
    bad, total = RR.flake_counts(["paris", "paris", "paris", ""])
    assert (bad, total) == (1, 1)


def test_normalisation_ignores_case_articles_and_punctuation_only() -> None:
    assert RR.normalise("The Eiffel Tower.") == RR.normalise("eiffel tower")
    assert RR.normalise("Paris") != RR.normalise("Lyon")


def test_the_interval_resamples_questions_rather_than_subsets() -> None:
    """Twenty identical questions must give a tight interval; one of them cannot widen it much."""
    grouped = {f"q{i}": ["a", "a", "a", "a", "b"] for i in range(20)}
    out = RR.estimate(grouped)
    assert out["point"] == pytest.approx(0.5)
    assert out["low"] == pytest.approx(0.5) and out["high"] == pytest.approx(0.5)
    assert out["questions_with_a_stable_triple"] == 20


# ------------------------------------------------------------------ what each rule does


def test_the_old_rule_fails_a_clean_study_most_of_the_time_at_the_measured_flake_rate() -> None:
    """The finding DEC-112 rests on, at the most generous reading of the trial calls."""
    out = RR.lucky_failure(0.108)
    assert out["p_patch_breaks_both"] == pytest.approx(0.108**2)
    assert out["old_rule_any_patch"] == pytest.approx(0.690, abs=0.005)
    assert out["new_rule_over_ceiling"] < 0.01


def test_the_new_rule_is_a_share_of_a_hundred_patches() -> None:
    out = RR.lucky_failure(0.108)
    assert out["ceiling_patches"] == 5.0
    # The exact binomial tail, recomputed independently here.
    both = 0.108**2
    tail = 1 - sum(
        math.comb(100, k) * both**k * (1 - both) ** (100 - k) for k in range(6)
    )
    assert out["new_rule_over_ceiling"] == pytest.approx(tail)


def test_a_zero_flake_rate_makes_both_rules_impossible_to_trip() -> None:
    out = RR.lucky_failure(0.0)
    assert out["old_rule_any_patch"] == 0.0
    assert out["new_rule_over_ceiling"] == 0.0


def test_the_new_rule_is_not_unconditionally_safe_either() -> None:
    """Above about a 16% flake rate the share ceiling also false-alarms, and the plan says so."""
    threshold = RR.tolerable_flake()
    assert 0.15 < threshold < 0.18
    assert RR.lucky_failure(threshold - 0.01)["new_rule_over_ceiling"] < 0.05
    assert RR.lucky_failure(threshold + 0.02)["new_rule_over_ceiling"] > 0.05


def test_the_code_and_the_script_agree_on_the_two_constants() -> None:
    from agentdoctor.researchdesk import rq3

    assert rq3.MAX_SHARE_BREAKING_BOTH == RR.MAX_SHARE_BREAKING_BOTH
    assert pytest.approx(RR.tolerable_flake(), abs=0.001) == rq3.TOLERABLE_FLAKE_RATE


# ------------------------------------------------------------------ the ledger


@pytest.mark.skipif(not RR.DB.exists(), reason="no ledger on this machine")
def test_the_trial_reads_back_as_two_hundred_runs_over_forty_questions() -> None:
    outcomes = RR.load_trial()
    assert len(outcomes) == 200
    assert len({o.question for o in outcomes}) == 40
    answered = sum(1 for o in outcomes if o.answered)
    # 166 answered + 34 not, which the trial report splits 22 technical / 12 NO-ANSWER. The split
    # is not reproducible from the ledger, which is why the flake rate is bracketed rather than
    # computed once.
    assert answered == 166
    lower = RR.estimate(RR.by_question(outcomes, answerless="exclude"))
    upper = RR.estimate(RR.by_question(outcomes, answerless="fail"))
    assert lower["point"] < upper["point"], "excluding answer-less runs is the generous reading"
    assert lower["point"] == pytest.approx(0.108, abs=0.002)
    assert upper["point"] == pytest.approx(0.248, abs=0.002)
