"""`docs/PROGRESS.md` stays short, and nothing was lost when it was shortened.

**Why this exists.** That file is the one every session is told to read first, and it had reached
**429 KB** — at which point the rule is unfollowable and the file is read by grep instead. On
29 December 2026 the history moved, unchanged, to `docs/PROGRESS_ARCHIVE.md`.

Two things are pinned here, and the second matters more than the first:

1. **the 25 KB limit**, so the file cannot grow back;
2. **nothing was deleted** — every line of the 429 KB version is still in one of the two files.
   Checked against the real pre-split file, read out of git, so it is a proof rather than a promise.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
PROGRESS = REPO / "docs" / "PROGRESS.md"
ARCHIVE = REPO / "docs" / "PROGRESS_ARCHIVE.md"

#: 25 KB, as the rule at the top of PROGRESS.md states it.
LIMIT_BYTES = 25 * 1024

#: How many session-log lines stay in PROGRESS.md. Four since 30 Dec 2026; see the note below.
SESSION_LOG_WINDOW = 3

#: The last commit before the split. `docs/PROGRESS.md` at this commit is the 429 KB version whose
#: every line must still be findable.
PRE_SPLIT_COMMIT = "97758fa"


def test_progress_is_under_the_limit() -> None:
    size = PROGRESS.stat().st_size
    assert size <= LIMIT_BYTES, (
        f"docs/PROGRESS.md is {size:,} bytes, over the {LIMIT_BYTES:,}-byte limit in its own "
        "rule 0. Move the status block it replaced to docs/PROGRESS_ARCHIVE.md rather than "
        "deleting anything."
    )


def test_the_archive_exists_and_holds_the_history() -> None:
    assert ARCHIVE.is_file(), "the history has nowhere to live"
    archive = ARCHIVE.read_text(encoding="utf-8")
    progress = PROGRESS.read_text(encoding="utf-8")
    # Every superseded status section is in the archive and none is left in PROGRESS.md.
    assert archive.count("## 3-old. Status as of") >= 15
    assert "## 3-old. Status as of" not in progress
    assert progress.count("## 3. Current status") == 1, "exactly one status block, per rule 0"


def test_progress_keeps_what_the_rule_says_to_keep() -> None:
    """The point of shortening is not to lose the parts a reader actually needs."""
    progress = PROGRESS.read_text(encoding="utf-8")
    for required in (
        "RULE FOR EVERY NEW CHAT",
        "## 2. Where everything is",
        "## 3. Current status",
        "## 5. Milestones",
        "## 5a. % complete",
        "## 6. Budget ledger summary",
        "## 4. Next step",
        "## 7. Open questions for Rehman",
        "## 8. Session log",
        "PROGRESS_ARCHIVE.md",
    ):
        assert required in progress, f"PROGRESS.md no longer has {required!r}"
    # The status block is capped at 10 lines of content by rule 0.
    status = progress.split("## 3. Current status", 1)[1].split("\n## ", 1)[0]
    body = [line for line in status.splitlines()[1:] if line.strip()]
    starts = [line for line in body if line.startswith("- ")]
    assert starts, "the status block is empty"
    assert len(starts) <= 10, f"the status block has {len(starts)} bullets; rule 0 allows 10"
    # Only the last few session-log lines stay here; the rest are in the archive.
    #
    # The window was five until 30 Dec 2026, four until 2 Jan 2027, and is three now. Not a
    # relaxation: each line runs to about 2 KB, so five of them were a third of a 25 KB file,
    # and the limit is the binding rule — a window that cannot fit inside it is the wrong
    # window. Every line that left is in the archive, unchanged.
    log = progress.split("## 8. Session log", 1)[1]
    assert len([line for line in log.splitlines() if line.startswith("- **")]) == SESSION_LOG_WINDOW


def test_no_line_of_the_429kb_version_was_deleted() -> None:
    """The proof. Every line of the pre-split file is in PROGRESS.md or in the archive.

    Read out of git rather than kept as a fixture: a copy of the old file committed next to the
    new one would be the thing it is meant to prove, and would double the size of the repository's
    documentation for no reason.
    """
    try:
        done = subprocess.run(
            ["git", "show", f"{PRE_SPLIT_COMMIT}:docs/PROGRESS.md"],
            cwd=REPO,
            capture_output=True,
            check=True,
            timeout=120,
        )
    except (OSError, subprocess.SubprocessError):
        pytest.skip("git is not available, so the pre-split file cannot be read")

    old = done.stdout.decode("utf-8").split("\n")
    kept = set(PROGRESS.read_text(encoding="utf-8").split("\n"))
    archived = set(ARCHIVE.read_text(encoding="utf-8").split("\n"))
    missing = [line for line in old if line not in kept and line not in archived]
    assert not missing, (
        f"{len(missing)} line(s) of the 429 KB PROGRESS.md are in neither file. "
        f"First: {missing[0][:120]!r}"
    )
    # Not a vacuous pass: the old file really was the long one.
    assert len(old) > 1_500, f"the pre-split file has only {len(old)} lines"
