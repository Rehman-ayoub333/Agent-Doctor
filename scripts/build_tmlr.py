"""Build a TMLR LaTeX submission from `docs/paper/submission.md`, in one command.

**Why a converter and not a hand-written `.tex`.** The four sections of `REHMAN_REWRITE.md` are
going to be rewritten in Rehman's own words, and a hand-made LaTeX copy would be stale the moment
that happens — then corrected twice, differently. The markdown stays the single source and the
`.tex` is generated from it, so the rewrite is re-converted by running this again.

**What it produces** in `docs/paper/tmlr/`:

* `main.tex` — the paper, **anonymous**: `\\usepackage{tmlr}` with no option is TMLR's submission
  mode, in which the style file hides the author block. `[accepted]` and `[preprint]`
  de-anonymise, and neither is used here.
* `references.bib` — copied verbatim from `docs/paper/references.bib`. Citations `[n]` in the
  markdown become `\\citep{key}`, using each entry's own `Ref [n]` note, so the bibliography is
  produced by `tmlr.bst` rather than by our markdown list.
* `figures/` — the two figures from `reports/figures/`, as PDF.
* the official style files, fetched from the TMLR repository at a **pinned commit**.

**What it cannot do: build the PDF.** There is no LaTeX on this machine and none is installed
(DEC-016's stack is Python only). The output is a source bundle; `data/exports/` gets a zip for
Overleaf, which is where it gets compiled. **Nothing here claims the document typesets** — only
that the sources are generated from the paper and that the checks below pass.

Usage:

    uv run python scripts/build_tmlr.py              # fetch the style files, build, zip
    uv run python scripts/build_tmlr.py --offline    # build with the style files already present
    uv run python scripts/build_tmlr.py --no-zip     # build only

`tests/test_build_tmlr.py` runs the converter on invented markdown, offline.
"""

from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import ssl
import sys
import urllib.error
import urllib.request
import zipfile
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PAPER = REPO_ROOT / "docs" / "paper" / "submission.md"
BIB = REPO_ROOT / "docs" / "paper" / "references.bib"
FIGURE_DIR = REPO_ROOT / "reports" / "figures"
OUT_DIR = REPO_ROOT / "docs" / "paper" / "tmlr"
EXPORT_DIR = REPO_ROOT / "data" / "exports"

#: The official TMLR style, pinned. Checked on 28 Dec 2026: this is the repository's current head
#: commit (30 Jun 2023, "Removed duplicated line in tmlr.sty"). Pinned rather than tracked to a
#: branch for the same reason every dependency in `pyproject.toml` is pinned - a style file that
#: changes under us changes the page count of a submission.
TMLR_REPO = "JmlrOrg/tmlr-style-file"
TMLR_COMMIT = "7bf90efe3a0debbba703c05c43f3ff7e4d4a2992"
TMLR_FILES = ("tmlr.sty", "tmlr.bst", "fancyhdr.sty", "math_commands.tex", "LICENSE")
RAW = "https://raw.githubusercontent.com/{repo}/{commit}/{name}"

TITLE = (
    "When Is a Cheap Model Enough? Cost-Aware Escalation for Failure Attribution in "
    "LLM Multi-Agent Systems"
)

#: Characters this paper uses that plain LaTeX will not set. Mapped rather than stripped where the
#: character carries meaning (a tau, a delta, an interval dash) and dropped where it is decoration.
UNICODE_MAP = {
    "—": "---",
    "–": "--",
    "“": "``",
    "”": "''",
    "‘": "`",
    "’": "'",
    "…": "\\ldots{}",
    "×": "$\\times$",
    "±": "$\\pm$",
    "→": "$\\rightarrow$",
    "←": "$\\leftarrow$",
    "≤": "$\\leq$",
    "≥": "$\\geq$",
    "≈": "$\\approx$",
    "⟨": "$\\langle$",
    "⟩": "$\\rangle$",
    "τ": "$\\tau$",
    "κ": "$\\kappa$",
    "Δ": "$\\Delta$",
    "δ": "$\\delta$",
    "²": "$^2$",
    "§": "\\S",
    "−": "$-$",  # U+2212, the real minus sign, which this paper uses for negative deltas
    "†": "\\dag{}",
    "✓": "\\checkmark{}",
    "·": "\\textperiodcentered{}",
    "\u00a0": "~",
}
#: Decoration with no typographic meaning. Dropped, and the drop is listed in the build report so
#: nobody wonders where the warning triangles went.
DROPPED = "🚨⚠️🔴🟢🔒🔧📄📋🧪🖥️🎨🔬📊📈✏️🛡️🔎✂️✍️🧭⛔📏🖼️🗓️❓🧊💡⚡📝✅🔁🔍🎯"


def _ssl_context() -> ssl.SSLContext:
    """certifi's bundle when importable; see `check_references.py` for why."""
    try:
        import certifi

        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        return ssl.create_default_context()


def fetch_style(target: Path) -> list[str]:
    """Download the pinned style files. The only network step."""
    target.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for name in TMLR_FILES:
        url = RAW.format(repo=TMLR_REPO, commit=TMLR_COMMIT, name=name)
        request = urllib.request.Request(url, headers={"User-Agent": "agentdoctor-tmlr/1.0"})
        try:
            with urllib.request.urlopen(request, timeout=60, context=_ssl_context()) as response:
                body = response.read()
        except (urllib.error.URLError, OSError) as exc:  # pragma: no cover - network
            raise SystemExit(f"could not fetch {name} from {url}: {exc}") from exc
        # LF, like everything else committed or shipped from here (DEC-104).
        (target / name).write_bytes(body.replace(b"\r\n", b"\n"))
        written.append(name)
    return written


# --------------------------------------------------------------------------- markdown -> LaTeX


def citation_keys() -> dict[int, str]:
    """`{n: bibtex key}`, from each entry's `Ref [n]` note. One parser for the bib, as elsewhere."""
    spec = importlib.util.spec_from_file_location(
        "check_references", Path(__file__).with_name("check_references.py")
    )
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    keys: dict[int, str] = {}
    for entry in module.parse_bib(module.BIB_PATH.read_text(encoding="utf-8")):
        found = re.search(r"Ref \[(\d+)\]", entry.fields.get("note", ""))
        if found:
            keys[int(found.group(1))] = entry.key
    return keys


def escape(text: str) -> str:
    """Escape LaTeX's special characters, leaving our own markup alone.

    Order matters: the backslash first, or every escape we add is escaped again.
    """
    # Markdown's own escapes first: `\$0.0053` and `Who\&When` are already escaped FOR markdown,
    # and treating that backslash as a literal one produced `\textbackslash{}\$0.0053` in every
    # cost cell of the result table.
    for escaped in ("\\$", "\\&", "\\_", "\\#", "\\*", "\\[", "\\]", "\\<", "\\>"):
        text = text.replace(escaped, escaped[1])
    text = text.replace("\\", "\\textbackslash{}")
    for char in "&%#_":
        text = text.replace(char, "\\" + char)
    text = text.replace("$", "\\$")
    text = text.replace("~", "\\textasciitilde{}")
    text = text.replace("^", "\\textasciicircum{}")
    return text


def inline(text: str, keys: dict[int, str]) -> str:
    """One line of markdown prose to LaTeX, inline markup and citations included."""
    protected: list[str] = []

    def protect(fragment: str) -> str:
        protected.append(fragment)
        return f"\x00{len(protected) - 1}\x00"

    # Code spans first: their contents must never be read as markdown or escaped twice.
    text = re.sub(
        r"`([^`]+)`", lambda m: protect("\\texttt{" + escape(m.group(1)) + "}"), text
    )
    # Links, before the citation rule, so a link's text cannot be eaten as `[n]`.
    text = re.sub(
        r"\[([^\]]+)\]\(([^)]+)\)",
        lambda m: protect("\\href{" + m.group(2).replace("%", "\\%") + "}{" + escape(m.group(1))
                          + "}"),
        text,
    )
    # Citations: `[12]` or `[20, 21]` -> \citep{key,key}. An unknown number is left as text and
    # reported by `check_paper_consistency.py`, which is the checker whose job that is.
    def cite(match: re.Match) -> str:
        numbers = [int(part) for part in match.group(1).split(",")]
        if not all(number in keys for number in numbers):
            return match.group(0)
        return protect("\\citep{" + ",".join(keys[number] for number in numbers) + "}")

    text = re.sub(r"\[(\d+(?:\s*,\s*\d+)*)\]", cite, text)

    text = escape(text)
    # Non-greedy and allowing `*` inside: this paper nests *an italic* inside **a bold run**, and
    # a `[^*]+` body silently left both pairs of asterisks in the output when it did.
    text = re.sub(r"\*\*(.+?)\*\*", r"\\textbf{\1}", text)
    text = re.sub(r"(?<![\w*])\*([^*\n]+)\*(?![\w*])", r"\\textit{\1}", text)

    for index, fragment in enumerate(protected):
        text = text.replace(f"\x00{index}\x00", fragment)
    return text


def _unicode(text: str) -> tuple[str, set[str]]:
    dropped: set[str] = set()
    for char in DROPPED:
        if char in text:
            dropped.add(char)
            text = text.replace(char, "")
    for char, replacement in UNICODE_MAP.items():
        text = text.replace(char, replacement)
    return text, dropped


def _table(rows: list[str], keys: dict[int, str]) -> list[str]:
    """A markdown pipe table to a `tabular`. Alignment comes from the separator row."""
    cells = [[cell.strip() for cell in row.strip().strip("|").split("|")] for row in rows]
    header, spec_row, body = cells[0], cells[1], cells[2:]
    # `|---:|` is right-aligned, `|:---:|` centred, anything else left. Taken from the separator
    # row rather than guessed, because the result tables align their numbers right on purpose.
    def column(cell: str) -> str:
        right, left = cell.endswith(":"), cell.startswith(":")
        return "c" if right and left else "r" if right else "l"

    spec = "".join(column(cell) for cell in spec_row)
    out = [
        "\\begin{center}",
        "\\small",
        "\\begin{tabular}{" + spec + "}",
        "\\toprule",
        " & ".join(inline(cell, keys) for cell in header) + " \\\\",
        "\\midrule",
    ]
    for row in body:
        padded = row + [""] * (len(header) - len(row))
        out.append(" & ".join(inline(cell, keys) for cell in padded[: len(header)]) + " \\\\")
    out += ["\\bottomrule", "\\end{tabular}", "\\end{center}", ""]
    return out


def convert(markdown: str, keys: dict[int, str]) -> tuple[str, set[str]]:
    """The body of the paper, from `## Abstract` to the generated reference block.

    Converted **block by block, not line by line.** These files are hard-wrapped at 100 characters,
    so `**a bold phrase**` routinely straddles a line break - and a per-line converter pairs the
    two asterisks of *different* emphases, turning a sentence inside out. It did exactly that on
    the abstract before this was fixed, which is why the unit test for it uses a wrapped line.
    """
    markdown = markdown.split("<!-- REFERENCES:BEGIN")[0]
    start = markdown.index("## Abstract")
    lines = markdown[start:].split("\n")

    out: list[str] = []
    index = 0

    def is_table_head(at: int) -> bool:
        return (
            lines[at].strip().startswith("|")
            and at + 1 < len(lines)
            and set(lines[at + 1].strip().strip("|").replace(" ", "")) <= set("-:|")
            and bool(lines[at + 1].strip())
        )

    def block_ends(at: int) -> bool:
        stripped = lines[at].strip()
        return (
            not stripped
            or stripped in ("---", "***")
            or stripped.startswith("#")
            or is_table_head(at)
        )

    while index < len(lines):
        line = lines[index]
        stripped = line.strip()

        if not stripped or stripped in ("---", "***"):
            index += 1
            continue

        if is_table_head(index):
            rows = []
            while index < len(lines) and lines[index].strip().startswith("|"):
                rows.append(lines[index])
                index += 1
            out.extend(_table(rows, keys))
            continue

        if stripped == "# Appendix":
            out += ["", "\\appendix", ""]
            index += 1
            continue

        heading = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if heading:
            depth = len(heading.group(1))
            name = re.sub(r"^(?:\d+(?:\.\d+)*|[A-Z])\.?\s+", "", heading.group(2)).strip()
            if depth > 1:  # `# Title` is set in the preamble, not in the body
                command = {2: "section", 3: "subsection", 4: "subsubsection"}[depth]
                out.append(f"\\{command}{{{inline(name, keys)}}}")
                out.append("")
            index += 1
            continue

        # One block: every consecutive line until a blank, a rule, a heading or a table.
        block: list[str] = []
        while index < len(lines) and not block_ends(index):
            block.append(lines[index])
            index += 1

        if block[0].lstrip().startswith(">"):
            text = " ".join(item.strip().lstrip(">").strip() for item in block)
            out += ["\\begin{quote}", inline(text, keys), "\\end{quote}", ""]
            continue

        bullet = re.compile(r"^\s*[-*]\s+(.*)$")
        number = re.compile(r"^\s*\d+\.\s+(.*)$")
        if bullet.match(block[0]) or number.match(block[0]):
            ordered = bool(number.match(block[0]))
            items: list[str] = []
            for item in block:
                match = number.match(item) if ordered else bullet.match(item)
                other = bullet.match(item) if ordered else number.match(item)
                if match:
                    items.append(match.group(1).strip())
                elif other:  # a list of the other kind inside this one: keep it as an item
                    items.append(other.group(1).strip())
                elif items:
                    items[-1] += " " + item.strip()
                else:
                    items.append(item.strip())
            env = "enumerate" if ordered else "itemize"
            out.append("\\begin{" + env + "}")
            out += ["\\item " + inline(text, keys) for text in items]
            out += ["\\end{" + env + "}", ""]
            continue

        out.append(inline(" ".join(item.strip() for item in block), keys))
        out.append("")

    body, dropped = _unicode("\n".join(out))
    return body, dropped


PREAMBLE = r"""%% GENERATED by scripts/build_tmlr.py from docs/paper/submission.md.
%% Do not edit this file: edit the markdown and run the script again.
%% TMLR style: {repo} at commit {commit} (pinned).
%% ANONYMOUS: \usepackage{{tmlr}} with no option is TMLR's submission mode, in which the style
%% file hides the author block. [accepted] and [preprint] de-anonymise and are deliberately absent.
\documentclass[10pt]{{article}}
\usepackage{{tmlr}}
\usepackage{{booktabs}}
\usepackage{{amsmath}}
\usepackage{{amssymb}}
\usepackage{{graphicx}}
\usepackage{{hyperref}}
\usepackage{{url}}

\title{{{title}}}

%% Authors are intentionally omitted: a non-anonymous TMLR submission is rejected without review.

\begin{{document}}
\maketitle
"""

CLOSING = r"""
\bibliographystyle{tmlr}
\bibliography{references}

\end{document}
"""


def build(*, offline: bool, zip_it: bool) -> int:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    keys = citation_keys()

    if offline:
        missing = [name for name in TMLR_FILES if not (OUT_DIR / name).is_file()]
        if missing:
            print(
                f"--offline, but the style files are not here yet: {missing}. "
                "Run once without --offline."
            )
            return 1
        print(f"offline: using the style files already in {OUT_DIR.name}/")
    else:
        fetched = fetch_style(OUT_DIR)
        print(f"fetched {len(fetched)} style files from {TMLR_REPO}@{TMLR_COMMIT[:12]}")

    body, dropped = convert(PAPER.read_text(encoding="utf-8"), keys)
    main = (
        PREAMBLE.format(repo=TMLR_REPO, commit=TMLR_COMMIT, title=TITLE) + body + CLOSING
    )
    (OUT_DIR / "main.tex").write_bytes(main.encode("utf-8"))
    shutil.copyfile(BIB, OUT_DIR / "references.bib")

    figures = OUT_DIR / "figures"
    figures.mkdir(exist_ok=True)
    copied = []
    for figure in sorted(FIGURE_DIR.glob("*.pdf")):
        shutil.copyfile(figure, figures / figure.name)
        copied.append(figure.name)

    print(f"wrote main.tex ({len(main.splitlines())} lines), references.bib, "
          f"{len(copied)} figure(s)")
    print(f"citations resolved: {main.count(chr(92) + 'citep{')} \\citep commands over "
          f"{len(keys)} entries")
    if dropped:
        # Printed as code points, not as the glyphs themselves: this runs on a Windows console
        # whose default encoding is cp1252, and printing an emoji there raises UnicodeEncodeError
        # *after* main.tex has been written but *before* the zip is made — a build that half
        # succeeded and reported failure. The code points say the same thing on every console.
        symbols = " ".join(f"U+{ord(ch):04X}" for ch in sorted(dropped))
        print(f"dropped {len(dropped)} decorative symbol(s) LaTeX cannot set: {symbols}")
    if not any(f"figures/{name}" in main for name in copied):
        print(
            "NOTE: submission.md references no figure, so main.tex includes none. The two "
            "figures are in figures/ ready to be \\includegraphics'd when it does."
        )
    print(
        "NOT BUILT: there is no LaTeX on this machine and none was installed. This is a source "
        "bundle; compile it on Overleaf."
    )

    if zip_it:
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        archive = EXPORT_DIR / f"tmlr_submission_{date.today().isoformat()}.zip"
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as bundle:
            for path in sorted(OUT_DIR.rglob("*")):
                if path.is_file():
                    bundle.write(path, path.relative_to(OUT_DIR).as_posix())
        size = archive.stat().st_size
        print(f"zipped {archive.relative_to(REPO_ROOT).as_posix()} ({size:,} bytes) for Overleaf")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--offline", action="store_true", help="do not fetch the style files")
    parser.add_argument("--no-zip", action="store_true", help="do not write the Overleaf zip")
    args = parser.parse_args()
    return build(offline=args.offline, zip_it=not args.no_zip)


if __name__ == "__main__":
    raise SystemExit(main())
