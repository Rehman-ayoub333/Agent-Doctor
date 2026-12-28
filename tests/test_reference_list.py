"""The paper's reference list and its citation checks (TASK 4d, 28 Dec 2026).

Three defects are pinned here, all of which this paper actually had:

* **a citation with no entry** — a number a reader cannot resolve;
* **an entry nothing cites** — the shape a quietly dropped claim leaves behind;
* **an external number with no citation** — what Appendix G.2 was made of until 28 December, two
  dozen published figures quoted as "one method" and "another".

The reference list itself is *generated* from `references.bib`, so a hand-edit drifts and
`--check` catches it. A hand-written list would be a second place for the 23 wrong author names to
live, one that nothing compares with the first.
"""

from __future__ import annotations

import importlib.util
import re
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PAPER = REPO / "docs" / "paper" / "submission.md"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, REPO / "scripts" / f"{name}.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def consistency():
    return _load("check_paper_consistency")


@pytest.fixture(scope="module")
def builder():
    return _load("build_reference_list")


@pytest.fixture(scope="module")
def paper() -> str:
    return PAPER.read_text(encoding="utf-8")


# --------------------------------------------------------------------------- the generated list


def test_the_reference_list_is_in_step_with_the_bib() -> None:
    """`--check` in a subprocess, because that is how a human would run it."""
    done = subprocess.run(
        [sys.executable, str(REPO / "scripts" / "build_reference_list.py"), "--check"],
        cwd=REPO,
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stdout + done.stderr


def test_every_bib_entry_appears_in_the_list(builder, consistency, paper) -> None:
    numbers = consistency._bib_numbers()
    block = builder.current_block(paper)
    assert block is not None, "the paper has no generated reference block"
    for number in numbers:
        assert f"**[{number}]**" in block, f"[{number}] is in the bib but not in the list"


def test_the_list_sits_outside_the_word_budget(builder, consistency, paper) -> None:
    """"7,500 words not counting references" is only true if the counter cannot see them.

    The budget is measured from `## Abstract` to `## A. `, so the block must come after the
    appendices. Asserted rather than assumed: moving it earlier would silently spend 1,500 words of
    a 7,500-word budget on the bibliography.
    """
    assert paper.index(builder.BEGIN) > paper.index("\n## A. ")
    words = consistency.main_text_words(paper)
    assert 0 < words <= consistency.WORD_BUDGET, f"main text is {words} words"


def test_a_renderable_bib_needs_a_number_for_every_entry(builder, consistency) -> None:
    """An entry with no `Ref [n]` is an error, not a silently renumbered list."""
    refs = _load("check_references")
    [entry] = refs.parse_bib("@misc{made_up2026,\n author = {Wang, Yawen},\n title = {A Paper},\n}")
    with pytest.raises(SystemExit) as raised:
        builder.render([entry])
    assert "no `Ref [n]`" in str(raised.value)


def test_two_entries_cannot_claim_one_number(builder) -> None:
    refs = _load("check_references")
    text = """
@misc{first2026, author = {Wang, Yawen}, title = {One}, note = {Ref [9]} }
@misc{second2026, author = {Wu, Wenjie}, title = {Two}, note = {Ref [9]} }
"""
    with pytest.raises(SystemExit) as raised:
        builder.render(refs.parse_bib(text))
    assert "claimed by both" in str(raised.value)


# --------------------------------------------------------------------------- the three new rules


def test_the_paper_passes_all_three_citation_rules(consistency, paper) -> None:
    assert consistency.citation_problems(paper) == []


def test_a_citation_without_an_entry_is_caught(consistency, paper) -> None:
    broken = paper.replace("## 2. Related work", "## 2. Related work\n\nAn invented citation [99].")
    problems = consistency.citation_problems(broken)
    assert any("[99] is cited" in problem for problem in problems)


def test_an_entry_that_is_never_cited_is_caught(consistency, paper) -> None:
    """Every `[32]` removed from the prose; the generated list must not rescue it."""
    body, _, tail = paper.partition(consistency.REFERENCE_BLOCK)
    broken = body.replace("[32]", "(LightGBM)") + consistency.REFERENCE_BLOCK + tail
    problems = consistency.citation_problems(broken)
    assert any("is [32] and is never cited" in problem for problem in problems)


def test_an_external_number_without_a_citation_is_caught(consistency, paper) -> None:
    broken = paper.replace(
        "## 2. Related work",
        "## 2. Related work\n\nAnother method reports 88.8% step accuracy.",
    )
    problems = consistency.citation_problems(broken)
    assert any("UNCITED NUMBER" in problem and "88.8%" in problem for problem in problems)


def test_an_uncheckable_figure_may_be_stated_as_not_verified(consistency, paper) -> None:
    """The honest case has to stay sayable, or the rule teaches people to delete the caveat."""
    allowed = paper.replace(
        "## 2. Related work",
        "## 2. Related work\n\nA method reports 88.8% step accuracy; **not verified** — we could "
        "not open its paper.",
    )
    assert not any("88.8%" in problem for problem in consistency.citation_problems(allowed))


def test_our_own_result_sections_are_not_held_to_the_rule(consistency, paper) -> None:
    """Our numbers are cited to `reports/`, which is check_paper_claims.py's job.

    Pinned because the obvious over-reach is to demand a `[n]` beside every percentage in the
    paper, which would put a citation marker next to our own 90.0% and mean nothing.
    """
    sections = [start for start, _ in consistency.EXTERNAL_SECTIONS]
    assert "## 5. Results" not in sections
    assert "## 7. Limitations" not in sections
    broken = paper.replace(
        "## 5. Results", "## 5. Results\n\nOur policy reached 90.0% on the in-domain set."
    )
    assert consistency.citation_problems(broken) == []


def test_the_g2_table_names_a_paper_on_every_row(paper) -> None:
    """The point of TASK 4b: no row may say "one method" again."""
    start = paper.index("### G.2")
    table = paper[start : paper.index("### G.3")]
    rows = [line for line in table.splitlines() if line.startswith("| [")]
    assert len(rows) >= 20, f"only {len(rows)} figure rows in G.2"
    for row in rows:
        assert re.match(r"\| \[\d+\] \| \S", row), row
        assert "one method" not in row.lower(), row
