"""What the MCP server refuses, and why (spec §5 rules 1, 3, 6, 7 and §6).

Every refusal in here is a `McpRefusal`, which `server.py` turns into the SDK's `ToolError` so the
client sees a sentence rather than "Error executing tool ...". The functions themselves import no
`mcp`, so a test can assert a refusal without starting a server.

**Two rules about messages.** A refusal names only values that came from the caller or from a
committed file: never an API key, never an environment value, never a traceback. And a refusal
says what to do next where there is anything to do.
"""

from __future__ import annotations

from pathlib import Path

from agentdoctor.paths import SPLITS_DIR

# Spec §5 rule 1. The byte limit is the dashboard Upload page's own `MAX_UPLOAD_BYTES`, so a run a
# person can upload in the browser is a run they can paste into a chat. The step limit is this
# server's: 400 steps is over three times the longest stored run, and a run past it is a paste
# accident rather than a trace.
MAX_RUN_BYTES = 2 * 1024 * 1024
MAX_RUN_STEPS = 400

# Spec §5 rule 3 / DEC-117. The 30 runs two readers are labelling right now. `get_failure_report`
# and `diagnose_run` refuse them; `list_runs` and `parse_run` do not, because neither shows an
# answer. Lifting this needs a dated decision citing DEC-117, not an edit here.
BLOCKED_SPLIT_PATH = SPLITS_DIR / "error_analysis_real_runs.txt"
BLOCKED_MESSAGE = (
    "This run is being labelled by two readers. Its answers are hidden until the labelling is "
    "finished."
)


class McpRefusal(RuntimeError):
    """A refusal this server anticipated: the client gets the message, not a traceback."""


def check_run_size(run_json: str) -> None:
    """Refuse an oversized paste **before** parsing it (spec §5 rule 1)."""
    size = len(run_json.encode("utf-8"))
    if size > MAX_RUN_BYTES:
        raise McpRefusal(
            f"That run is {size / 1048576:.1f} MB, over the {MAX_RUN_BYTES // 1048576} MB limit. "
            "Send a shorter run, or ask about a stored one with list_runs."
        )


def check_step_count(n_steps: int) -> None:
    """Refuse a run with too many steps (spec §5 rule 1)."""
    if n_steps > MAX_RUN_STEPS:
        raise McpRefusal(
            f"That run has {n_steps:,} steps, over the {MAX_RUN_STEPS} limit. "
            "Send a shorter run, or ask about a stored one with list_runs."
        )


def blocked_run_ids(path: Path | None = None) -> frozenset[str]:
    """Run ids whose stored answers are hidden while they are being labelled.

    A missing split file means nothing is blocked. That is the honest reading for a fresh clone —
    the file is committed, so its absence means the data foundation is not built — and it is safe
    here because a run can only be *reported* if the database holds it, and a clone without the
    split file has no database either.
    """
    split = path or BLOCKED_SPLIT_PATH
    if not split.exists():
        return frozenset()
    # The `#` is not decoration: the roster's first line is a comment naming the script, the seed
    # and the date it was written, and `data/splits.read_split` does NOT skip it — it would return
    # 31 ids for a 30-run file. `scripts/compare_error_analysis.py` filters it the same way, so
    # this is the repository's existing reading of a roster file rather than a second one.
    return frozenset(
        line.strip()
        for line in split.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )


def assert_not_blocked(run_id: str, *, path: Path | None = None) -> None:
    """Refuse a run that is mid-labelling (spec §5 rule 3)."""
    if run_id in blocked_run_ids(path):
        raise McpRefusal(BLOCKED_MESSAGE)
