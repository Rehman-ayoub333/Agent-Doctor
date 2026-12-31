"""Every cost share in the paper must divide by the strong call alone (31 Dec 2026).

**Why this file exists.** `scripts/third_results.py` reported always-strong's cost per run as
`cheap_usd + strong_usd`. That is what a *cascade* costs; always-strong never makes the cheap call.
The sum was then the denominator of every cost share on the third dataset, so the frozen policy was
published at **91%** of always-strong when it is **104.0%** — "barely cheaper" where the truth is
"more expensive than the model it exists to avoid" — and the locally fitted rule at **68%** where it
is **77.3%**.

The bug is fixed at source. These tests pin the *property*, so no future edit can reintroduce a
share computed against the wrong basis: the live paper must be clean, and a planted wrong share must
fail.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def _checker():
    spec = importlib.util.spec_from_file_location(
        "check_paper_consistency", REPO / "scripts" / "check_paper_consistency.py"
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


CHECK = _checker()


def _problems(text: str, rel: str = "fake.md") -> list[str]:
    lines = text.splitlines()
    return CHECK.cost_share_problems(rel, lines, {n: False for n in range(1, len(lines) + 1)})


# ------------------------------------------------------------------ the arithmetic it encodes


def test_the_third_dataset_shares_are_104_0_and_77_3_percent() -> None:
    """The two corrected figures, from the measured prices rather than from the paper."""
    basis = next(b for b in CHECK.COST_BASES if "third" in b.label)
    assert basis.strong_usd == pytest.approx(0.006395, abs=5e-7)
    frozen, fitted = basis.shares()
    assert "104.0%" in frozen[1] and "91%" in frozen[2]
    assert "77.3%" in fitted[1] and "68%" in fitted[2]


def test_the_first_two_sets_were_always_computed_against_strong_only() -> None:
    """Test A and Test B are unaffected, which is why only one dataset was corrected."""
    for label, share in (("Test B", "38.1%"), ("Test A", "103.1%")):
        basis = next(b for b in CHECK.COST_BASES if label in b.label)
        _, right, wrong = basis.shares()[0]
        assert share in right
        assert share not in wrong


def test_a_cascade_at_a_full_escalation_rate_costs_cheap_plus_strong() -> None:
    """The forbidden total is a real number elsewhere, so the rule is scoped to always-strong."""
    for basis in CHECK.COST_BASES:
        total = basis.cheap_usd + basis.strong_usd
        assert basis.forbidden_total == f"${total:.6f}"
        assert total > basis.strong_usd


# ------------------------------------------------------------------ what the check catches


def test_a_share_against_cheap_plus_strong_fails() -> None:
    hits = _problems("It escalates 90.0% at 91% of always-strong's cost.")
    assert hits and all("COST BASIS" in h for h in hits)
    assert any("104.0%" in h for h in hits)


def test_the_published_wrong_share_for_the_fitted_rule_fails() -> None:
    assert _problems("the fitted rule reaches 32.1% at **68% of always-strong's cost**")


def test_the_corrected_shares_pass() -> None:
    assert _problems("90.0% at **104.0%** of always-strong's cost") == []
    assert _problems("32.1% at **77.3% of always-strong's cost**") == []
    assert _problems("at **38.1% of its cost** (31.5% priced alike)") == []


def test_the_sum_may_not_be_given_as_always_strongs_price() -> None:
    hits = _problems("| always-strong | 100% | 35.0% | $0.007291 | — |")
    assert hits and "$0.006395" in hits[0]


def test_the_sum_is_allowed_where_it_is_the_cascade_at_rate_one() -> None:
    """Appendix F.2's threshold 1.00 row: a cascade escalating every run really does pay it."""
    row = "| 1.00 | 35.9% | 100.0% | $0.007529 | 79.2% | 100.0% | $0.006580 |"
    assert _problems(row) == []


def test_accuracy_quoted_beside_always_strong_is_not_read_as_a_cost_share() -> None:
    """33.7% is Test B's wrong share AND Test A's accuracy; only the cost phrasing may fail."""
    assert _problems("the policy's 33.7% against always-strong's 35.9%") == []
    assert _problems("scores 33.7% [27.2, 40.8], 2.2 points below always-strong") == []


def test_a_paragraph_that_names_the_correction_may_quote_the_old_figure() -> None:
    lines = ["It was reported as 91% of always-strong's cost; it is 104.0%."]
    assert CHECK.cost_share_problems("fake.md", lines, {1: True}) == []
    assert CHECK.cost_share_problems("fake.md", lines, {1: False}) != []


# ------------------------------------------------------------------ the live documents


@pytest.mark.parametrize("rel", CHECK.FILES)
def test_every_checked_document_states_every_cost_share_on_the_right_basis(rel: str) -> None:
    path = REPO / rel
    text = path.read_text(encoding="utf-8")
    lines = text.splitlines()
    para_of: list[int] = []
    para_lines: dict[int, list[str]] = {0: []}
    para = 0
    for line in lines:
        if not line.strip():
            para += 1
            para_lines.setdefault(para, [])
        para_of.append(para)
        para_lines.setdefault(para, []).append(line)
    import re

    quoting = {
        index: any(
            marker in re.sub(r"\s+", " ", " ".join(body)).lower()
            for marker in CHECK.COST_QUOTING_MARKERS
        )
        for index, body in para_lines.items()
    }
    allowed = {n: quoting[para_of[n - 1]] for n in range(1, len(lines) + 1)}
    assert CHECK.cost_share_problems(rel, lines, allowed) == []


def test_the_third_datasets_report_carries_a_dated_correction() -> None:
    """A report whose numbers moved must say so, not quietly show the new ones."""
    text = (REPO / "reports" / "third_dataset.md").read_text(encoding="utf-8")
    assert "CORRECTION, 31 December 2026" in text
    assert "$0.006395" in text and "104.0%" in text and "77.3%" in text
    assert "| always-strong | 100.0% | 35.0% | $0.006395 |" in text


def test_the_script_that_produced_the_wrong_denominator_is_fixed() -> None:
    source = (REPO / "scripts" / "third_results.py").read_text(encoding="utf-8")
    assert '"cost_per_run": test.cheap_usd + test.strong_usd,' not in source
    assert '"cost_per_run": test.strong_usd,' in source
