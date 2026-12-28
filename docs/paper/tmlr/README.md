# `docs/paper/tmlr/` — generated, do not edit

Everything here except this file is produced by:

```bash
uv run python scripts/build_tmlr.py
```

from `docs/paper/submission.md` and `docs/paper/references.bib`. **Edit the markdown and run the
script again**; an edit made here is lost on the next build. That is the point: the four sections
of `REHMAN_REWRITE.md` are going to be rewritten, and a hand-maintained `.tex` would be stale the
moment they are.

| File | Committed? | What it is |
|---|---|---|
| `main.tex` | yes | the paper, converted from the markdown. `\citep{...}` comes from each bib entry's own `Ref [n]` note |
| `references.bib` | yes | a verbatim copy of `docs/paper/references.bib` |
| `figures/*.pdf` | yes | copied from `reports/figures/`. **`main.tex` includes none of them**, because `submission.md` references no figure; they are here ready to be used when it does |
| `tmlr.sty`, `tmlr.bst`, `fancyhdr.sty`, `math_commands.tex`, `LICENSE` | **no** | the official TMLR style, fetched from `JmlrOrg/tmlr-style-file` at the commit pinned in `scripts/build_tmlr.py`. Somebody else's files under their own licence, so they are git-ignored; the pinned SHA and one command reproduce them exactly |

**Anonymous.** `main.tex` uses `\usepackage{tmlr}` with no option, which is TMLR's submission mode:
the style file hides the author block. `[accepted]` and `[preprint]` both de-anonymise and are
deliberately absent — a non-anonymous TMLR submission is rejected without review. A test asserts
that neither option, no `\author{}` block and no author name appears in the file.

**The PDF is not built here, and nothing in this folder claims it typesets.** There is no LaTeX on
this machine and none was installed (the stack decision is Python only). `build_tmlr.py` writes a
zip to `data/exports/` — git-ignored, like everything there — for Overleaf, which is where it is
compiled. The first compile is likely to want a fix or two; the converter is checked structurally
(balanced environments, escaped specials, resolved citations) rather than by compiling.
