"""`scripts/build_tmlr.py` — the markdown-to-LaTeX converter, tested OFFLINE.

No network and no LaTeX. **There is no LaTeX on this machine**, so nothing here claims the document
typesets; what is pinned is the conversion and the structure: balanced environments, escaped
specials, resolved citations, and anonymity.

Every fixture is invented in the test, except the structural checks on the real `main.tex`, which
run only if it has already been built.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
TEX = REPO / "docs" / "paper" / "tmlr" / "main.tex"


@pytest.fixture(scope="module")
def tmlr():
    spec = importlib.util.spec_from_file_location("build_tmlr", REPO / "scripts" / "build_tmlr.py")
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


KEYS = {19: "wang2026triage", 20: "naagarajan2026structural", 21: "xu2026auditing"}


# --------------------------------------------------------------------------- inline conversion


def test_bold_survives_a_line_break(tmlr) -> None:
    """The bug this test exists for turned the abstract inside out.

    These files are hard-wrapped at 100 characters, so a bold phrase straddles a newline. A
    line-by-line converter paired the asterisks of two *different* emphases and produced
    `\\textbf{ on a held-out split }` around the wrong words.
    """
    markdown = "## Abstract\n\n**On planted errors it works:** it reaches\n**90.0%** accuracy.\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "\\textbf{On planted errors it works:}" in body
    assert "\\textbf{90.0\\%}" in body
    assert "**" not in body


def test_an_italic_inside_a_bold_run_is_not_left_as_asterisks(tmlr) -> None:
    markdown = "## Abstract\n\n**It cascades *stages* and nothing else.**\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "\\textbf{It cascades \\textit{stages} and nothing else.}" in body


def test_latex_specials_are_escaped(tmlr) -> None:
    markdown = "## Abstract\n\n90% of runs cost 103% & use_the_flag #1 ~ x^2.\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "90\\% of runs cost 103\\% \\& use\\_the\\_flag \\#1" in body
    assert "\\textasciitilde{}" in body and "\\textasciicircum{}" in body


def test_a_markdown_escaped_dollar_becomes_one_dollar(tmlr) -> None:
    r"""`\$0.0053` is escaped FOR MARKDOWN. Reading that backslash as a literal one produced
    `\textbackslash{}\$0.0053` in every cost cell of the result table."""
    body, _ = tmlr.convert("## Abstract\n\nIt costs \\$0.0053 per run.\n", KEYS)
    assert "\\$0.0053" in body
    assert "textbackslash" not in body


def test_code_spans_are_not_read_as_markdown(tmlr) -> None:
    markdown = "## Abstract\n\nThe string `'is_injected': True` and `k = max(2, n*0.1)`.\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "\\texttt{'is\\_injected': True}" in body
    assert "\\textit" not in body  # the `*` inside the code span must not start an italic


def test_citations_become_citep_with_the_bib_key(tmlr) -> None:
    body, _ = tmlr.convert("## Abstract\n\nAudits [20, 21] and TRIAGE [19].\n", KEYS)
    assert "\\citep{naagarajan2026structural,xu2026auditing}" in body
    assert "\\citep{wang2026triage}" in body


def test_an_unknown_citation_is_left_alone_rather_than_invented(tmlr) -> None:
    """A `[99]` with no entry is `check_paper_consistency.py`'s to report, not this script's to
    guess at. Silently dropping it would hide the problem in the one artefact a reviewer reads."""
    body, _ = tmlr.convert("## Abstract\n\nA method [99] reports something.\n", KEYS)
    assert "[99]" in body
    assert "citep{" not in body


def test_a_link_is_not_eaten_as_a_citation(tmlr) -> None:
    markdown = "## Abstract\n\nSee [the paper](https://arxiv.org/abs/2612.08485) for details.\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "\\href{https://arxiv.org/abs/2612.08485}{the paper}" in body


# --------------------------------------------------------------------------- block conversion


def test_headings_lose_their_numbers_and_nest(tmlr) -> None:
    markdown = "## Abstract\n\nx\n\n## 3. Method\n\ny\n\n### 3.1 Data and splits\n\nz\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "\\section{Method}" in body
    assert "\\subsection{Data and splits}" in body
    assert "3." not in body.split("\\section{Method}")[0].splitlines()[-1]


def test_lists_quotes_and_tables_are_balanced(tmlr) -> None:
    markdown = """## Abstract

> A quoted caveat
> that wraps.

- first item
- second item that
  continues on the next line

1. one
2. two

| head | right |
|---|---:|
| a | 1.0 |
| b | 2.0 |
"""
    body, _ = tmlr.convert(markdown, KEYS)
    for env in ("quote", "itemize", "enumerate", "tabular", "center"):
        assert body.count(f"\\begin{{{env}}}") == body.count(f"\\end{{{env}}}") == 1, env
    assert body.count("\\item ") == 4
    assert "continues on the next line" in body.split("\\item ")[2]
    assert "\\begin{tabular}{lr}" in body  # the `---:` column is right-aligned
    assert "a & 1.0 \\\\" in body


def test_the_appendix_marker_becomes_an_appendix(tmlr) -> None:
    body, _ = tmlr.convert("## Abstract\n\nx\n\n# Appendix\n\n## A. Deviations\n\ny\n", KEYS)
    assert "\\appendix" in body
    assert body.index("\\appendix") < body.index("\\section{Deviations}")


def test_the_generated_reference_list_is_not_converted(tmlr) -> None:
    """It is replaced by `\\bibliography`, so converting it would print the list twice."""
    markdown = "## Abstract\n\nx\n\n<!-- REFERENCES:BEGIN -->\n\n**[1]** Somebody. *A paper.*\n"
    body, _ = tmlr.convert(markdown, KEYS)
    assert "Somebody" not in body


def test_decoration_is_dropped_and_meaning_is_kept(tmlr) -> None:
    body, dropped = tmlr.convert("## Abstract\n\n⚠️ τ = 0.80, Δ −2.2 points ± 1.\n", KEYS)
    assert "⚠" in "".join(dropped)
    assert "$\\tau$" in body and "$\\Delta$" in body and "$-$" in body and "$\\pm$" in body
    assert not [char for char in body if ord(char) > 127]


# --------------------------------------------------------------------------- the real bundle


needs_build = pytest.mark.skipif(
    not TEX.is_file(), reason="run `uv run python scripts/build_tmlr.py` first"
)


@needs_build
def test_the_built_paper_is_anonymous() -> None:
    """A non-anonymous TMLR submission is rejected without review.

    `\\usepackage{tmlr}` with no option is submission mode; `[accepted]` and `[preprint]` both
    de-anonymise. Read off `tmlr.sty` itself (`\\DeclareOption{accepted}`), not from memory.
    """
    tex = TEX.read_text(encoding="utf-8")
    assert "\\usepackage{tmlr}" in tex
    assert "[accepted]{tmlr}" not in tex
    assert "[preprint]{tmlr}" not in tex
    assert "\\author{" not in tex
    for name in ("Rehman", "Ayoub", "ranarehman", "PIAIC"):
        assert name.lower() not in tex.lower(), f"{name} appears in an anonymous submission"


@needs_build
def test_the_built_paper_is_structurally_sound() -> None:
    tex = TEX.read_text(encoding="utf-8")
    assert tex.count("{") == tex.count("}")
    for env in ("document", "tabular", "quote", "itemize", "enumerate", "center"):
        assert tex.count(f"\\begin{{{env}}}") == tex.count(f"\\end{{{env}}}"), env
    assert not [char for char in tex if ord(char) > 127]
    assert "**" not in tex
    assert not [line for line in tex.splitlines() if line.strip().startswith("|")]
    body = tex.split("\\begin{document}")[1]
    assert not re.findall(r"(?<!\\)%", body), "an unescaped percent sign would eat a line"
    assert "\\bibliography{references}" in tex and "\\bibliographystyle{tmlr}" in tex


@needs_build
def test_the_style_is_pinned_to_a_commit(tmlr) -> None:
    """A 40-character SHA, and the generated file says which one it was built against."""
    assert re.fullmatch(r"[0-9a-f]{40}", tmlr.TMLR_COMMIT)
    assert tmlr.TMLR_COMMIT in TEX.read_text(encoding="utf-8")


@needs_build
def test_the_fetched_style_files_are_all_there_if_any_are(tmlr) -> None:
    """The style files are git-ignored, so a fresh clone has `main.tex` and none of them.

    That is not a failure — it is the state before `build_tmlr.py` has been run there. What would
    be a failure is a *partial* fetch, which would fail on Overleaf with a missing-file error
    instead of here.
    """
    present = [name for name in tmlr.TMLR_FILES if (TEX.parent / name).is_file()]
    if not present:
        pytest.skip("the style files are git-ignored; run `build_tmlr.py` to fetch them")
    assert sorted(present) == sorted(tmlr.TMLR_FILES), "the style fetch is incomplete"
