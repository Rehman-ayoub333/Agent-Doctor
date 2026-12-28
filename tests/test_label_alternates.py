"""`scripts/label_alternates.py` — the two-accepted-steps sensitivity (DEC-105).

The re-scoring rule and its refusals are tested on **invented** trajectories. The two tests that
need the real corpus are skipped where it is absent: `data/raw/` and the database are git-ignored,
so a fresh clone has neither, and a skip there is honest rather than a failure.

What must not drift: the rule is **step only**, both accepted steps count, an abstention is never
rescued, and the script refuses rather than guesses when the trajectory is not the shape the rule
assumes.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
REPORT = REPO / "reports" / "label_alternates.md"


@pytest.fixture(scope="module")
def alt():
    spec = importlib.util.spec_from_file_location(
        "label_alternates", REPO / "scripts" / "label_alternates.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def make_row(run_id: str, *, roles: list[str], injected_at: int, alternates=("1.0", "1.1")) -> str:
    """One invented text.jsonl line, with `ground_truth` and `trajectory` as JSON strings."""
    trajectory = [
        {"role": role, "agent_id": "node_1", "is_injected": index == injected_at}
        for index, role in enumerate(roles, 1)
    ]
    truth = {
        "agent": "node_1",
        "round": 1,
        "position": 0,
        "mode": "C.3",
        "accepted_predictions": [
            {"agent_name": "node_1", "step_coord": coord, "mode": "R.1", "note": "n"}
            for coord in alternates
        ],
        "accepted_predictions_note": "one note for all of them",
    }
    return json.dumps(
        {"id": run_id, "trajectory": json.dumps(trajectory), "ground_truth": json.dumps(truth)}
    )


# --------------------------------------------------------------------------- the rule


def prediction(alt, run_id: str, pred_step, true_step: int, *, abstain: bool = False):
    from agentdoctor.eval.metrics import Prediction

    return Prediction(
        run_id=run_id,
        pred_step=pred_step,
        pred_agent="node_1",
        true_step=true_step,
        true_agent="node_1",
        n_steps=6,
        abstain=abstain,
    )


def test_either_accepted_step_counts_and_nothing_else_does(alt) -> None:
    pairs = {"r1": (3, 4)}
    rows = [
        prediction(alt, "r1", 3, 3),  # the critic step: correct under both rules
        prediction(alt, "r1", 4, 3),  # the rewriter step: correct only under the alternate
        prediction(alt, "r1", 5, 3),  # neither: wrong under both
        prediction(alt, "r2", 4, 3),  # a run with no alternates: wrong under both
    ]
    before = [p.step_correct(0) for p in rows]
    after = [p.step_correct(0) for p in alt.relabel(rows, pairs)]
    assert before == [True, False, False, False]
    assert after == [True, True, False, False]


def test_an_abstention_is_never_rescued(alt) -> None:
    """An abstention is counted as wrong (04 §4.1) and a relabelling must not change that."""
    rows = [prediction(alt, "r1", 4, 3, abstain=True)]
    assert not alt.relabel(rows, {"r1": (3, 4)})[0].step_correct(0)


def test_the_relabelling_leaves_unaffected_runs_identical(alt) -> None:
    rows = [prediction(alt, "other", 2, 2)]
    assert alt.relabel(rows, {"r1": (3, 4)}) == rows


# --------------------------------------------------------------------------- the refusals


def test_the_two_steps_are_read_from_the_trajectory(alt, tmp_path: Path) -> None:
    path = tmp_path / "text.jsonl"
    path.write_text(
        make_row("a_macnet_0001", roles=["user", "author", "critic", "rewriter", "sink"],
                 injected_at=3) + "\n",
        encoding="utf-8",
    )
    assert alt.accepted_pairs(path) == {"a_macnet_0001": (3, 4)}


def test_it_refuses_when_the_roles_are_not_unique(alt, tmp_path: Path) -> None:
    path = tmp_path / "text.jsonl"
    path.write_text(
        make_row("a", roles=["critic", "rewriter", "critic", "rewriter"], injected_at=1) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(alt.Refused, match="exactly one critic"):
        alt.accepted_pairs(path)


def test_it_refuses_when_the_rewriter_does_not_follow_the_critic(alt, tmp_path: Path) -> None:
    path = tmp_path / "text.jsonl"
    path.write_text(
        make_row("a", roles=["rewriter", "author", "critic"], injected_at=3) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(alt.Refused, match="not in the expected order"):
        alt.accepted_pairs(path)


def test_it_refuses_when_the_injected_entry_is_not_the_critic(alt, tmp_path: Path) -> None:
    """Our label points at the injected entry, so if that is not the critic the rule is wrong."""
    path = tmp_path / "text.jsonl"
    path.write_text(
        make_row("a", roles=["author", "critic", "rewriter"], injected_at=1) + "\n",
        encoding="utf-8",
    )
    with pytest.raises(alt.Refused, match="not in the expected order"):
        alt.accepted_pairs(path)


# --------------------------------------------------------------------------- the real corpus


needs_corpus = pytest.mark.skipif(
    not (REPO / "data" / "raw" / "who_when_pro" / "data" / "text.jsonl").is_file(),
    reason="data/raw/ is git-ignored, so a fresh clone cannot check the counts",
)


@needs_corpus
def test_the_counts_match_the_ones_we_were_given(alt) -> None:
    """testB 9, routerfit 4, promptdev 3, val 15, train 74 — verified, never trusted."""
    counts = alt.split_counts(alt.accepted_pairs())
    for split, expected in alt.EXPECTED_COUNTS.items():
        assert counts[split][1] == expected, f"{split}: {counts[split][1]} != {expected}"
    assert counts["testA"][1] == 0, "the natural-failure set must carry none of these"


@pytest.mark.skipif(not REPORT.is_file(), reason="run scripts/label_alternates.py first")
def test_the_report_states_the_rule_and_its_limit() -> None:
    """A sensitivity analysis whose generosity is undocumented is worse than none."""
    text = REPORT.read_text(encoding="utf-8")
    assert "THE RULE USED HERE" in text
    assert "THE LIMIT OF THIS RULE" in text
    assert "We score the step and never the mode" in text
    # The single-step column is the main result and must be in the table beside the alternate.
    assert "| cheap arm (A3), filtered view | 75.8 [68.3, 83.3] |" in text
    assert "90.0 [84.2, 95.0]" in text
    assert "**PASS** | **PASS**" in text
