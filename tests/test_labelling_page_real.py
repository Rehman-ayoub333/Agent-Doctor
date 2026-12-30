"""`scripts/build_labelling_page_real.py`: the real-error twin of the planted labelling page.

Nothing here reads a label. The page is built from the database and the roster; the sheets people
fill are checked by `test_compare_error_analysis.py`, and only for being empty.

Two things are worth pinning:

* the builder **cannot** write over the planted page, which is the one thing that would destroy
  work already done;
* the built page uses a **different** browser storage key and **different** download names, which
  is what keeps one sitting's answers from landing in the other set's sheet.
"""

from __future__ import annotations

from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "build_labelling_page_real.py"
PAGE = REPO / "data" / "exports" / "AgentDoctor_Labelling_Page_Real.html"


def test_the_builder_only_ever_reads_the_planted_page() -> None:
    source = SCRIPT.read_text(encoding="utf-8")
    assert "SOURCE.read_text" in source
    for forbidden in ("SOURCE.write", "SOURCE.open", "shutil"):
        assert forbidden not in source, f"the builder can touch the planted page ({forbidden})"


def test_the_builder_fills_in_no_category() -> None:
    """It exports `reason_category` and `note` empty, and has no way to put anything in them."""
    source = SCRIPT.read_text(encoding="utf-8")
    assert '"reason_category": ""' in source
    assert '"note": ""' in source


def page() -> str:
    if not PAGE.exists():
        pytest.skip("data/exports/ is git-ignored; the page is not in a fresh clone")
    return PAGE.read_text(encoding="utf-8")


def test_the_page_keeps_its_answers_apart_from_the_planted_ones() -> None:
    text = page()
    assert '"agentdoctor-real-labels-"+me' in text
    assert '"agentdoctor-labels-"+me' not in text, "it would share storage with the planted page"
    assert 'a.download="error_analysis_real_"+me+".csv"' in text
    assert 'a.download="error_analysis_"+me+".csv"' not in text


def test_the_page_says_the_errors_are_real_and_offers_the_jump_buttons() -> None:
    text = page()
    assert "These are real mistakes, not planted ones." in text
    assert "Jump to step" in text
    assert "There are 31 failed runs" not in text


def test_the_page_carries_the_roster_and_the_seven_reasons_unchanged() -> None:
    text = page()
    roster = [
        line.strip()
        for line in (REPO / "data" / "splits" / "error_analysis_real_runs.txt")
        .read_text(encoding="utf-8")
        .splitlines()
        if line.strip() and not line.startswith("#")
    ]
    assert len(roster) == 30
    for run_id in roster:
        assert f'"run_id":"{run_id}"' in text, f"{run_id} is not on the page"
    # The seven reasons and their order are the whole basis for comparing the two sets.
    for reason in (
        "no_answer",
        "cut_off",
        "format_rule",
        "missing_check",
        "later_symptom",
        "different_mistake",
        "other",
    ):
        assert f'["{reason}"' in text


def test_the_page_contains_no_planted_run() -> None:
    text = page()
    for planted in ("bigcodebench_macnet_0001", "gaia_magentic-one_0031", "math_mathchat_0214"):
        assert planted not in text, f"{planted} is a planted run and must not be in this page"
