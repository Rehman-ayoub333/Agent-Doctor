"""Nine faults the advisor found in the RQ3 pipeline on 1 January 2027, one test each.

**Every test here was written to fail first**, against `bc62899`, and each names the fault it
pins. `reports/rq3_readiness.md` said RQ3 was ready; it was not, and the reason it was not is that
the five commands existed and were tested *as commands* — the dry run, the limit, the resume — while
nothing tested that the five of them, run in order, produce a study.

The faults, in the order the advisor listed them:

1. the clean traces were thrown away, so `inject` had nothing to inject (the CLI passed `traces=()`)
2. every admissible candidate was kept, with no replay to show the fault broke the run
3. `repair` ran with no clean seeds, so every regression count was 0 and DEC-112 passed vacuously
4. `sorted(...)[:cap]` selects by file name, and the names start `F1`…`F6`
5. the human check was exported only after every trace was already built
6. a refused call, an empty reply or a `TECHNICAL_FAILURE` was not a dropped pair
7. right/wrong diagnosis was keyed on `run_id`, which repeats across fault types
8. the bootstrap resampled traces, but several traces come from one question (DEC-114)
9. the projection used 5 calls per run where the ledger measures 5.865
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from tests.helpers_rq3 import make_trace, mock_desk, seed_split

from agentdoctor.researchdesk import cost, desk, replay, rq3, seeds, verify
from agentdoctor.researchdesk.trace import HARD_FAULTS


@pytest.fixture(autouse=True)
def _nowhere(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(desk, "RQ3_DIR", tmp_path / "rq3")
    monkeypatch.setattr(desk, "SPLIT_PATH", tmp_path / "splits" / "rq3_seeds.json")
    monkeypatch.setattr(desk, "HUMAN_CHECK_DIR", tmp_path / "exports" / "check")
    monkeypatch.setattr(desk, "RESULT_PATH", tmp_path / "reports" / "rq3_results.md")
    monkeypatch.setattr(desk, "assert_split_committed", lambda path=None: None)
    #: `cmd_seeds` asks `pilot.corpus_of` for the paragraphs; the mocked clean run never reads them.
    from agentdoctor.researchdesk import pilot

    monkeypatch.setattr(pilot, "corpus_of", lambda row: None)


# ------------------------------------------------------------------ 1. the clean traces


def test_seeds_stores_the_clean_traces_it_paid_for(monkeypatch: pytest.MonkeyPatch) -> None:
    """FAULT 1. `cmd_seeds` bound the trace to `_trace` and wrote only the pass/fail list.

    Eight clean runs per question were paid for and thrown away, so `inject` had nothing to start
    from — which is why the CLI could pass `traces=()` and nobody noticed.
    """
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, _ = mock_desk(questions=6)
    desk.cmd_seeds(desk_mod, n_questions=6, n_dev=2)

    stored = sorted((desk.RQ3_DIR / "clean").rglob("*.json"))
    assert stored, "the clean traces must be on disk; they were paid for"
    payload = json.loads(stored[0].read_text(encoding="utf-8"))
    recovered = desk.trace_from_dict(payload)
    assert recovered.steps, "a stored trace must carry its steps"
    assert recovered.seed_task_id, "and the seed task it belongs to"


def test_load_clean_traces_never_returns_a_dev_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    """FAULT 1, the half that matters most: dev seeds build the tooling and never a result."""
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, _ = mock_desk(questions=6)
    desk.cmd_seeds(desk_mod, n_questions=6, n_dev=2)
    split, _ = desk.read_split()

    loaded = desk.load_clean_traces(split)
    assert loaded, "there must be test-split traces to inject"
    assert all(t.seed_task_id in split.test for t in loaded)
    assert not any(t.seed_task_id in split.dev for t in loaded)


def test_the_cli_no_longer_hands_inject_an_empty_tuple() -> None:
    """FAULT 1. `traces=()` could keep nothing, whatever the rest of the step did."""
    cli = (Path(desk.__file__).parents[1] / "cli.py").read_text(encoding="utf-8")
    assert "traces=()" not in cli, "the CLI must load the stored clean traces"
    assert "load_clean_traces" in cli


# ------------------------------------------------------------------ 2. the replay gate


def test_inject_keeps_only_traces_whose_replayed_answer_is_wrong() -> None:
    """FAULT 2. `inject.build_candidate` says so itself: a candidate is not yet a kept trace.

    Only the replayed final answer can show the fault was decisive. Every admissible candidate was
    being written, so the kept set included traces the fault did not break at all.
    """
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    desk_mod, _ = mock_desk(fault_breaks_run=False)
    _projection, report = desk.cmd_inject(
        desk_mod,
        traces=[make_trace(i, task_id=f"task-{i}") for i in (1, 2, 3)],
        kept_per_fault=2,
        human_check_done=True,
    )
    assert sum(report.kept.values()) == 0, (
        "a candidate whose replay still answers correctly is not a kept trace"
    )
    assert not list((desk.RQ3_DIR / "injected").rglob("*.json"))
    assert sum(report.rejected.values()) > 0


def test_inject_records_tried_kept_and_rejected_per_fault_type() -> None:
    """FAULT 2. Without the counts, "we kept 25" cannot be read against "we tried how many?"."""
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    desk_mod, _ = mock_desk()
    _projection, report = desk.cmd_inject(
        desk_mod,
        traces=[make_trace(i, task_id=f"task-{i}") for i in (1, 2, 3)],
        kept_per_fault=1,
        human_check_done=True,
    )
    #: DEC-115: the four fault types RQ3 can actually obtain. F5 and F6 need a Verifier message
    #: that is not the last step, which 1.0% of clean traces have, so they are not injected at all.
    for fault in desk.RQ3_FAULT_TYPES:
        key = str(fault)
        assert key in report.tried and key in report.kept and key in report.rejected
        assert report.tried[key] >= report.kept[key] + report.rejected[key]
    for fault in desk.RQ3_UNREACHABLE_FAULTS:
        assert str(fault) not in report.kept, f"{fault} is not reachable (DEC-115)"
    written = json.loads((desk.RQ3_DIR / "injection_counts.json").read_text(encoding="utf-8"))
    assert written["tried"] == report.tried


# ------------------------------------------------------------------ 3. the regression arm


def test_repair_refuses_to_run_without_clean_seeds() -> None:
    """FAULT 3. An untested regression arm counted as a pass, which is worse than no arm."""
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    desk_mod, _ = mock_desk()
    with pytest.raises(desk.RegressionArmUntested):
        desk.cmd_repair(desk_mod, clean_seeds=[], cap=1)


def test_every_patch_gets_two_stable_test_split_clean_tasks(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FAULT 3. Two, from the TEST split, and never the trace's own question."""
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, _ = mock_desk(questions=8)
    desk.cmd_seeds(desk_mod, n_questions=8, n_dev=2)
    split, _ = desk.read_split()
    pool = desk.load_clean_traces(split)

    subject = pool[0]
    chosen = desk.regression_seeds_for(subject, pool, seed=42)
    assert len(chosen) == verify.REGRESSION_SEEDS
    assert all(t.seed_task_id in split.test for t in chosen)
    assert subject.seed_task_id not in {t.seed_task_id for t in chosen}
    assert chosen == desk.regression_seeds_for(subject, pool, seed=42), "fixed seed"


def test_a_regression_count_of_zero_is_only_reported_when_the_arm_really_ran() -> None:
    """FAULT 3. DEC-112 reads a share of patches; a share of an arm that never ran is not 0%."""
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    desk_mod, _ = mock_desk()
    with pytest.raises(desk.RegressionArmUntested) as caught:
        desk.cmd_repair(desk_mod, clean_seeds=[make_trace(9, task_id="task-9")], cap=1)
    assert "two" in str(caught.value).lower()


# ------------------------------------------------------------------ 4. balanced selection


def test_selection_is_balanced_across_fault_types_and_not_alphabetical() -> None:
    """FAULT 4. `sorted(...)[:100]` of names starting F1…F6 drops F5 and F6 entirely."""
    names = [f"{fault}-{i:04d}.json" for fault in HARD_FAULTS for i in range(25)]
    chosen = desk.balanced_selection(names, cap=100, seed=42)
    assert len(chosen) == 100
    per_fault = {str(f): sum(1 for n in chosen if n.startswith(f"{f}-")) for f in HARD_FAULTS}
    assert min(per_fault.values()) > 0, f"F5 and F6 must not vanish: {per_fault}"
    assert max(per_fault.values()) - min(per_fault.values()) <= 1, per_fault
    assert chosen == desk.balanced_selection(names, cap=100, seed=42), "fixed seed"


def test_the_selected_list_is_written_before_any_repair_call(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """FAULT 4. A selection made in memory cannot be checked after the money is spent."""
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, _ = mock_desk(questions=8)
    desk.cmd_seeds(desk_mod, n_questions=8, n_dev=2)
    split, _ = desk.read_split()
    pool = desk.load_clean_traces(split)
    desk.cmd_inject(desk_mod, traces=pool, kept_per_fault=2, human_check_done=True)
    desk.cmd_diagnose(desk_mod, cap=6)

    selection = desk.RQ3_DIR / "repair_selection.json"
    assert not selection.exists()
    desk.cmd_repair(desk_mod, clean_seeds=pool, cap=3)
    payload = json.loads(selection.read_text(encoding="utf-8"))
    assert payload["seed"] == 42
    assert len(payload["selected"]) == 3


# ------------------------------------------------------------------ 5. the staged human check


def test_inject_stops_after_five_per_fault_until_a_person_has_read_them() -> None:
    """FAULT 5. Exporting the sample *after* building everything is not a check, it is a record."""
    desk.write_split(seed_split(n=40), sampled=40, stable=40, salt="t")
    desk_mod, _ = mock_desk()
    traces = [make_trace(i, task_id=f"task-{i}") for i in range(1, 40)]
    _projection, report = desk.cmd_inject(desk_mod, traces=traces, kept_per_fault=25)

    assert report.paused_for_human_check is True
    for fault in desk.RQ3_FAULT_TYPES:
        assert report.kept[str(fault)] <= desk.HUMAN_CHECK_PER_FAULT
    assert sorted(desk.HUMAN_CHECK_DIR.rglob("*.json")), "the sample is exported at the pause"


def test_inject_continues_past_the_pause_only_with_the_explicit_flag() -> None:
    """FAULT 5. The flag is the person saying they read it; nothing else may stand in for it."""
    desk.write_split(seed_split(n=40), sampled=40, stable=40, salt="t")
    desk_mod, _ = mock_desk()
    traces = [make_trace(i, task_id=f"task-{i}") for i in range(1, 40)]
    desk.cmd_inject(desk_mod, traces=traces, kept_per_fault=8)
    _projection, report = desk.cmd_inject(
        desk_mod, traces=traces, kept_per_fault=8, human_check_done=True
    )
    assert report.paused_for_human_check is False
    assert max(report.kept.values()) > desk.HUMAN_CHECK_PER_FAULT


# ------------------------------------------------------------------ 6. dropped pairs


def test_a_refused_call_is_a_dropped_pair_and_does_not_stop_the_study() -> None:
    """FAULT 6. The `except` named three types; a provider refusal is none of them."""
    from agentdoctor.llm.providers import ProviderError

    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    desk_mod, _ = mock_desk(fixer_raises=ProviderError("Error code: 400 - tool_use_failed", 400))
    pool = [make_trace(i, task_id=f"task-{i}") for i in (1, 2, 3)]
    desk.cmd_inject(desk_mod, traces=pool, kept_per_fault=1, human_check_done=True)
    desk.cmd_diagnose(desk_mod, cap=6)
    _projection, counts = desk.cmd_repair(desk_mod, clean_seeds=pool, cap=6)

    assert counts["dropped"] > 0 and counts["repaired"] == 0
    outcomes, dropped, _correct = desk.load_outcomes()
    assert outcomes == [] and dropped
    assert "tool_use_failed" in dropped[0].reason


def test_a_technical_failure_is_a_dropped_pair_and_not_a_wrong_answer() -> None:
    """FAULT 6. `TECHNICAL_FAILURE` is a string the app returns; scoring it wrong is a lie."""
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    desk_mod, _ = mock_desk(replay_technical_failure=True)
    pool = [make_trace(i, task_id=f"task-{i}") for i in (1, 2, 3)]
    desk.cmd_inject(desk_mod, traces=pool, kept_per_fault=1, human_check_done=True)
    desk.cmd_diagnose(desk_mod, cap=6)
    _projection, counts = desk.cmd_repair(desk_mod, clean_seeds=pool, cap=6)

    assert counts["dropped"] > 0
    _outcomes, dropped, _correct = desk.load_outcomes()
    assert dropped and "TECHNICAL_FAILURE" in dropped[0].reason


def test_a_dropped_pair_records_which_arm_broke_and_what_the_other_scored() -> None:
    """FAULT 6. `load_outcomes` hard-coded `fix_incomplete=True` whatever actually happened."""
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    (desk.RQ3_DIR / "outcomes").mkdir(parents=True, exist_ok=True)
    (desk.RQ3_DIR / "outcomes" / "F1-aaaa.json").write_text(
        json.dumps(
            {
                "run_id": "rd-mock-1",
                "trace_key": "F1-aaaa",
                "fault": "F1",
                "dropped": True,
                "reason": "TECHNICAL_FAILURE in the control arm",
                "broken_arm": "control",
                "fix_pass": 2,
                "control_pass": None,
                "diagnosis_correct": True,
            }
        ),
        encoding="utf-8",
    )
    _outcomes, dropped, _correct = desk.load_outcomes()
    assert len(dropped) == 1
    pair = dropped[0]
    assert pair.control_incomplete is True and pair.fix_incomplete is False
    assert pair.fix_pass == 2 and pair.control_pass is None


# ------------------------------------------------------------------ 7. the diagnosis key


def test_the_diagnosis_split_is_keyed_on_trace_and_fault_not_on_run_id() -> None:
    """FAULT 7. One clean trace is injected once per fault type, so `run_id` is not a key."""
    desk.write_split(seed_split(), sampled=4, stable=4, salt="t")
    out = desk.RQ3_DIR / "outcomes"
    out.mkdir(parents=True, exist_ok=True)
    for fault, right in (("F1", True), ("F2", False)):
        (out / f"{fault}-shared.json").write_text(
            json.dumps(
                {
                    "run_id": "rd-mock-1",  # the SAME run id in both
                    "trace_key": f"{fault}-shared",
                    "fault": fault,
                    "diagnosed_step": 3,
                    "fix_pass": 3,
                    "control_pass": 0,
                    "regressions": 0,
                    "dropped": False,
                    "diagnosis_correct": right,
                }
            ),
            encoding="utf-8",
        )
    _outcomes, _dropped, correct = desk.load_outcomes()
    assert correct == {"F1-shared": True, "F2-shared": False}, (
        "keyed on run_id, the second record silently overwrote the first"
    )


# ------------------------------------------------------------------ 8. DEC-114


def test_the_interval_resamples_questions_and_not_traces() -> None:
    """FAULT 8 / DEC-114. Six traces from one question are not six independent observations."""
    #: Six questions, six traces each. The REPAIR SUCCEEDS ON WHOLE QUESTIONS, which is what
    #: clustering looks like: two questions the Fixer fixes everywhere and four it fixes nowhere.
    #: Resampling 36 traces hides that; resampling 6 questions cannot.
    outcomes = [
        verify.TraceOutcome(
            run_id=f"rd-{i // 6}",
            fault=str(HARD_FAULTS[i % 6]),
            diagnosed_step=3,
            fix_pass=3 if (i // 6) < 2 else 0,
            control_pass=0,
            regressions=0,
        )
        for i in range(36)
    ]
    questions = {f"rd-{q}": f"task-{q}" for q in range(6)}
    grouped = rq3.analyse(outcomes, question_of=questions)
    ungrouped = rq3.analyse(outcomes)
    width = grouped.difference.high - grouped.difference.low
    naive = ungrouped.difference.high - ungrouped.difference.low
    assert width > naive, "resampling 6 questions must be wider than resampling 36 traces"
    assert grouped.n_questions == 6
    assert ungrouped.n_questions == 0, "no mapping given means the count is not claimed"


def test_the_table_reports_the_number_of_different_questions() -> None:
    """DEC-114: `n` alone invites a reader to treat traces as independent."""
    outcomes = [
        verify.TraceOutcome(
            run_id="rd-1", fault="F1", diagnosed_step=3, fix_pass=3, control_pass=0, regressions=0
        ),
        verify.TraceOutcome(
            run_id="rd-1", fault="F2", diagnosed_step=3, fix_pass=3, control_pass=0, regressions=0
        ),
    ]
    row = rq3.analyse(outcomes, question_of={"rd-1": "task-1"})
    assert row.n == 2 and row.n_questions == 1


def test_mcnemar_and_wilcoxon_carry_the_note_that_they_ignore_the_grouping() -> None:
    """DEC-114 keeps both tests and says plainly what they do not account for."""
    outcomes = [
        verify.TraceOutcome(
            run_id="rd-1", fault="F1", diagnosed_step=3, fix_pass=3, control_pass=0, regressions=0
        )
    ] * 8
    rows = [rq3.analyse(outcomes, question_of={"rd-1": "task-1"}, label="pooled")]
    text = rq3.verdict(rows)
    assert "ignore" in text.lower() and "question" in text.lower()


# ------------------------------------------------------------------ 9. the price


def test_the_projection_uses_the_measured_calls_per_run() -> None:
    """FAULT 9. 1,173 calls over 200 runs is 5.865, not the round 5 the plan assumed."""
    assert pytest.approx(1173 / 200) == cost.MEASURED_CALLS_PER_RUN
    assert pytest.approx(1173 / 200) == cost.CALLS_PER_RUN, (
        "the projection must use what the ledger measured, not a round number"
    )


def test_injection_is_priced_with_its_replays() -> None:
    """FAULT 9. Point 2 adds a replay per candidate, and a replay makes live calls."""
    plan = cost.full_plan()
    stages = {line.stage for line in plan.lines}
    assert any("replay" in stage for stage in stages), (
        "the admissibility replay is a real cost and must appear as its own line"
    )


def test_the_plan_that_is_quoted_fits_the_day() -> None:
    """FAULT 9. If the full plan is over $3.30 the cap is not raised; the plan shrinks."""
    assert desk.RQ3_TOTAL_LIMIT_USD == 3.30
    quoted = cost.largest_plan_that_fits(desk.RQ3_TOTAL_LIMIT_USD)
    assert quoted.total_usd <= desk.RQ3_TOTAL_LIMIT_USD
    assert quoted.kept_per_fault >= 1
    assert quoted.mde_points > 0, "a smaller plan must state what it can still detect"


def test_the_day_is_enforced_against_a_running_total_and_not_a_sum_of_caps() -> None:
    """FAULT 9's consequence. The old rule — caps sum under the day — is withdrawn and replaced.

    Re-priced at the measured 5.865 calls per run and with injection's admissibility replay, the
    largest plan that fits is **99.6% of the day**, so caps that cover their own steps cannot also
    sum under it. The sum was the wrong guard: what binds is the day, enforced here against the
    running total of everything already projected.
    """
    assert sum(desk.STEP_LIMITS_USD.values()) > desk.RQ3_TOTAL_LIMIT_USD, (
        "if they summed under the day, at least one step could not cover its own plan"
    )
    desk.assert_day_has_room("seeds", 1.40)
    desk.assert_day_has_room("inject", 0.60)
    desk.assert_day_has_room("diagnose", 0.10)
    with pytest.raises(desk.LimitExceeded) as caught:
        desk.assert_day_has_room("repair", 1.34)  # inside its own cap, over the day
    assert "RQ3 day" in str(caught.value)
    assert "not raised to fit a plan" in str(caught.value)


def test_a_dry_run_does_not_consume_the_day() -> None:
    desk.assert_day_has_room("seeds", 3.20, record=False)
    assert desk.day_spend() == {}


def test_every_step_cap_covers_its_own_line_in_the_plan_that_fits() -> None:
    """A cap that refuses the plan it was sized for is a cap nobody can satisfy."""
    fitted = cost.largest_plan_that_fits(desk.RQ3_TOTAL_LIMIT_USD)
    per_step = {"seeds": 0.0, "inject": 0.0, "diagnose": 0.0, "repair": 0.0}
    for line in fitted.plan.lines:
        if line.stage.startswith("seed sampling"):
            per_step["seeds"] += line.usd
        elif line.stage.startswith("injection"):
            per_step["inject"] += line.usd
        elif line.stage.startswith("attribution"):
            per_step["diagnose"] += line.usd
        else:
            per_step["repair"] += line.usd
    for step, spend in per_step.items():
        assert spend <= desk.STEP_LIMITS_USD[step], f"{step}: ${spend:.4f} over its cap"
    assert sum(per_step.values()) == pytest.approx(fitted.total_usd)


# ------------------------------------------------------------------ the shape of the fix


def test_no_step_can_be_run_against_a_dev_seed(monkeypatch: pytest.MonkeyPatch) -> None:
    """Every guard in one place: dev seeds build the tooling and never reach a number."""
    monkeypatch.setattr(seeds, "N_DEV_SEEDS", 2)
    desk_mod, _ = mock_desk(questions=6)
    desk.cmd_seeds(desk_mod, n_questions=6, n_dev=2)
    split, _ = desk.read_split()
    for trace in desk.load_clean_traces(split):
        assert trace.seed_task_id not in split.dev


def test_replay_result_is_what_the_gate_reads() -> None:
    """The gate is `ReplayResult.correct`, so the mock and the live path agree on the field."""
    assert "correct" in replay.ReplayResult.__dataclass_fields__
    assert "final_answer" in replay.ReplayResult.__dataclass_fields__
