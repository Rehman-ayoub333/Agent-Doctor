"""What the MCP server refuses (spec §5 rules 1, 3, 7 and §8).

Phase 1 covers the size limits and the blocked-run list. The closed-set and spend-gate tests are
added with the tools that need them.
"""

from __future__ import annotations

import pytest

from agentdoctor.mcp_server import safety
from agentdoctor.mcp_server.safety import (
    MAX_RUN_BYTES,
    MAX_RUN_STEPS,
    McpRefusal,
)


def test_an_oversized_paste_is_refused_before_it_is_parsed() -> None:
    """Spec §5 rule 1: *a limit of 2 MB or 400 steps is checked before parsing*."""
    with pytest.raises(McpRefusal) as caught:
        safety.check_run_size("x" * (MAX_RUN_BYTES + 1))
    message = str(caught.value)
    assert "over the 2 MB limit" in message
    assert "list_runs" in message  # it says what to do instead


def test_a_paste_at_exactly_the_limit_is_allowed() -> None:
    safety.check_run_size("x" * MAX_RUN_BYTES)


def test_the_byte_limit_is_measured_in_bytes_not_characters() -> None:
    """A run of non-ASCII text is larger on the wire than `len()` suggests."""
    just_over = "€" * (MAX_RUN_BYTES // 3 + 1)  # 3 bytes each in UTF-8
    assert len(just_over) < MAX_RUN_BYTES
    with pytest.raises(McpRefusal):
        safety.check_run_size(just_over)


def test_too_many_steps_is_refused() -> None:
    safety.check_step_count(MAX_RUN_STEPS)
    with pytest.raises(McpRefusal):
        safety.check_step_count(MAX_RUN_STEPS + 1)


# --- the runs two readers are labelling (spec §5 rule 3, DEC-117) ---------------------------


def test_the_blocked_list_is_read_from_the_committed_split_file(tmp_path) -> None:
    split = tmp_path / "error_analysis_real_runs.txt"
    split.write_text("run_one\nrun_two\n\n  run_three  \n", encoding="utf-8")
    assert safety.blocked_run_ids(split) == {"run_one", "run_two", "run_three"}


def test_a_blocked_run_is_refused_with_the_sentence_the_spec_gives(tmp_path) -> None:
    split = tmp_path / "blocked.txt"
    split.write_text("gaia_magentic-one_0031\n", encoding="utf-8")
    with pytest.raises(McpRefusal) as caught:
        safety.assert_not_blocked("gaia_magentic-one_0031", path=split)
    assert str(caught.value) == (
        "This run is being labelled by two readers. Its answers are hidden until the labelling "
        "is finished."
    )


def test_a_run_that_is_not_on_the_list_passes(tmp_path) -> None:
    split = tmp_path / "blocked.txt"
    split.write_text("gaia_magentic-one_0031\n", encoding="utf-8")
    safety.assert_not_blocked("something_else", path=split)


def test_a_missing_split_file_blocks_nothing(tmp_path) -> None:
    assert safety.blocked_run_ids(tmp_path / "absent.txt") == frozenset()


def test_the_real_split_file_is_the_thirty_runs_and_is_wired_in() -> None:
    """The list the server actually uses, so a rename cannot silently unblock all 30."""
    ids = safety.blocked_run_ids()
    assert safety.BLOCKED_SPLIT_PATH.name == "error_analysis_real_runs.txt"
    if safety.BLOCKED_SPLIT_PATH.exists():
        assert len(ids) == 30
        for run_id in ids:
            with pytest.raises(McpRefusal):
                safety.assert_not_blocked(run_id)
