# Fresh install, 28 December 2026 — following the README as a stranger would

**A clean `git clone` from GitHub into an empty folder, then only the commands the README lists.
$0, no API call.** This is the run Umair will do.

Done twice, at two paths, which turned out to matter.

## What happened, in order

| Step | Result |
|---|---|
| `git clone` | fine, 20 top-level entries |
| `uv sync` | fine, the pinned environment installs |
| `cp .env.example .env` | fine |
| `uv run agentdoctor keys` | fine — *"still a placeholder"* / *"missing"*, never a value |
| `uv run pytest` | **1,276 passed, 47 skipped** at a short path · **43 FAILED at a deep one** |
| `uv run ruff check .` | fine, all checks passed |
| `uv run agentdoctor freeze` | **6 violations, all expected, none of them said so** |
| `uv run agentdoctor budget` | worked — **and silently created a 90 KB database** |
| `uv run agentdoctor dashboard` | helpful when Streamlit is missing; **`dashboard data` crashed with a traceback** |

## 1. The deep-path failure, and why it is not a repository defect

The first clone went into this session's scratchpad, 114 characters deep. **43 tests failed**:

```
KeyError: '__reduce_cython__'
ModuleNotFoundError: No module named
  'sklearn.metrics._pairwise_distances_reduction._middle_term_computer'
```

The `.pyd` files **are** present and correctly named; Windows simply cannot load them from that
depth. `uv sync --reinstall-package scikit-learn` did not help. The same commit, cloned to
`C:\ad-fresh\Agent-Doctor`, **passes 1,276 tests**.

**So this is the machine, not the repository** — and it is still worth a warning, because the
error says nothing about paths and nobody would guess. The README now opens the Quick start with
it. Nothing in the code can detect it: by the time the import fails, the information needed to
explain it is gone.

## 2. `agentdoctor freeze` was red on every fresh clone, and two of the six reasons were alarming

Six violations, in two kinds.

**Four `models/` artefacts "frozen but missing from the repository".** True, and expected: they
are 6.7 MB of binary, deliberately git-ignored, and rebuilt by `agentdoctor scorer run`. The
message did not say any of that. **Fixed** — it now names them as git-ignored and gives the
command.

**Two `reports/` files "changed since the freeze"**, with a paragraph about restoring the tagged
version and not re-running `router fit`. That reads as *somebody has tampered with the frozen
escalation policy*. They had not:

| file | frozen | fresh clone | difference |
|---|---:|---:|---|
| `reports/escalation_calibration.md` | 12,840 bytes | 12,646 | 194 — one per line |
| `reports/escalation_thresholds.json` | 5,696 bytes | 5,496 | 200 — one per line |

**The content is byte-identical once line endings are normalised** — checked both ways. The
frozen hashes were recorded from **CRLF** copies on this laptop, while `.gitattributes` says
`* text=auto eol=lf`, so a fresh clone gets LF and fails.

**Fixed, in the message only.** `freeze` now checks for exactly this before reporting tampering,
and says: *"LINE ENDINGS ONLY. The content is identical to the frozen version… THE FROZEN HASH IS
THE THING THAT IS WRONG, and correcting it needs a dated decision rather than a quiet edit."*

🔴 **The underlying defect is NOT fixed, and deliberately.** `configs/frozen.yaml` is a frozen
file; correcting two hashes in it is Rehman's call and needs a dated entry. Until then, **the
integrity check this project's credibility rests on is red for everybody who is not on this
laptop**, which is the one audience it exists for.

## 3. `agentdoctor budget` created a database

On a clone with no data it printed `$0.00 - no API calls yet` — and left a **90,112-byte**
`data/agentdoctor.db` behind, an empty file that looks like the real one. `open_db` defaults to
`create=True`.

**Fixed.** Reporting spend is a read. With no database it now prints the zero report and says so
plainly, naming the two commands that build one, and ends with *"This command did NOT create
one."* Verified: no file is left behind.

## 4. `agentdoctor dashboard data` crashed with a traceback

The exception's text was already good — *"no database at …; the dashboard never creates one"* —
but it arrived wrapped in eleven lines of Python traceback, which reads as a bug in the program
rather than a missing file.

**Fixed.** The CLI catches `DashboardDataError` and prints the message alone, exit 4.

**The Streamlit host was already right** and is better now: with Streamlit installed and no
database it shows *"The dashboard has no data to show"*, the reason, and a line saying the
database is git-ignored and everything else works without it. It had been saying the same advice
twice in different words; it now says it once.

## 5. What a fresh clone can actually do

**Works with no database:** the whole test suite, `ruff`, `freeze` (with the two expected
violations), `budget`, `keys`, every `--dry-run`, the reports, the paper and both paper checkers.
That is most of the repository.

**Needs the database:** the dashboard, and anything that reads runs. All of it now says what is
missing and stops.

## Still open

1. 🔴 **The two frozen hashes in `configs/frozen.yaml` are recorded from CRLF files.** Needs a
   dated decision from Rehman, not a quiet edit. Until then `freeze` is red on every clone.
2. The deep-path problem cannot be detected in code; the README warning is the whole fix.
