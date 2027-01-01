"""`scripts/compare_error_analysis.py`, tested on MADE-UP data only.

**Why made-up data and nothing else.** The two real sheets must be filled by two people
independently. A test that read them — even to assert their shape — would be a reason to look at
them, and the first thing a test failure would invite is a glance at what the other person wrote.
Every fixture here is invented in the test itself.

The two things worth pinning are the refusal and the arithmetic:

* it **refuses** below 31 rows filled in both, and says how many are missing on each side;
* kappa is right, including the two edges a hand-rolled implementation gets wrong — perfect
  agreement on one category only (undefined, not 1.0 by division) and agreement no better than
  chance (0.0, not a cheerful percentage).
"""

from __future__ import annotations

import csv
import importlib.util
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]


def module():
    spec = importlib.util.spec_from_file_location(
        "compare_error_analysis", REPO / "scripts" / "compare_error_analysis.py"
    )
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    # Registered BEFORE it is executed: the script uses `from __future__ import annotations`, so
    # `@dataclass` resolves its field types by looking the module up in `sys.modules`, and a
    # module loaded by path alone is not there yet.
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def ids(n: int = 40) -> tuple[str, ...]:
    """The roster the invented sheets use. Passed to `compare` as `expected_ids`.

    The real roster is 31 production run ids and `compare` checks the real sheets against it; a
    test about what 30 agreements make should not have to carry those 31 ids to say so.
    """
    return tuple(f"made_up_{index:03d}" for index in range(n))


def sheet(
    path: Path,
    labels: list[str],
    notes: list[str] | None = None,
    n: int = 40,
    run_ids: tuple[str, ...] | None = None,
) -> Path:
    """A made-up sheet: `n` rows, the first `len(labels)` carrying a category."""
    notes = notes or [""] * len(labels)
    names = run_ids or ids(n)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["run_id", "task", "reason_category", "note"])
        writer.writeheader()
        for index in range(n):
            writer.writerow(
                {
                    "run_id": names[index],
                    "task": f"invented task {index}",
                    "reason_category": labels[index] if index < len(labels) else "",
                    "note": notes[index] if index < len(notes) else "",
                }
            )
    return path


# ------------------------------------------------------------------ the refusal


def test_it_refuses_below_31_rows_and_says_what_is_missing(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 30)
    b = sheet(tmp_path / "b.csv", ["later_symptom"] * 30)
    with pytest.raises(mod.NotEnoughRows) as caught:
        mod.compare(a, b, expected_ids=ids())
    message = str(caught.value)
    assert "only 30" in message
    assert "31 are needed" in message
    assert "Nothing is computed" in message


def test_a_row_filled_on_one_side_only_does_not_count(tmp_path: Path) -> None:
    """34 filled on each side, but only 30 of them the SAME rows — and 30 is not enough.

    This is the case the floor exists for. Counting "34 filled" on either sheet would pass; what
    can actually be compared is the overlap, and here it is 30.
    """
    mod = module()
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 34)  # rows 0..33
    b = sheet(tmp_path / "b.csv", [""] * 4 + ["later_symptom"] * 34, n=40)  # rows 4..37
    with pytest.raises(mod.NotEnoughRows) as caught:
        mod.compare(a, b, expected_ids=ids())
    message = str(caught.value)
    assert "only 30 of 40" in message
    # ...and the refusal says what each side is missing, so the two of them know who owes what.
    assert "a.csv: 34 filled, 6 blank" in message
    assert "b.csv: 34 filled, 6 blank" in message


def test_it_refuses_when_the_two_sheets_are_not_the_same_runs(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 40)
    b = sheet(tmp_path / "b.csv", ["later_symptom"] * 40)
    rows = b.read_text(encoding="utf-8-sig").replace("made_up_000", "a_different_run")
    b.write_text(rows, encoding="utf-8-sig")
    with pytest.raises(mod.NotEnoughRows, match="not the same runs"):
        mod.compare(a, b, expected_ids=ids())


def test_a_missing_sheet_refuses_rather_than_crashes(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 40)
    with pytest.raises(mod.NotEnoughRows, match="no sheet at"):
        mod.compare(a, tmp_path / "there_is_no_such.csv", expected_ids=ids())


# --------------------------------------------- the roster and the seven categories (DEC-105)


def test_the_roster_is_the_31_runs_and_names_the_three_that_were_removed() -> None:
    """It was 34 until 29 Dec 2026; the three removals carry their reason in the script."""
    mod = module()
    assert len(mod.EXPECTED_RUN_IDS) == 31
    assert len(set(mod.EXPECTED_RUN_IDS)) == 31
    assert mod.MIN_ROWS == 31
    assert set(mod.REMOVED_RUN_IDS) == {
        "humaneval_macnet_0001",
        "humaneval_macnet_0015",
        "bigcodebench_macnet_0145",
    }
    assert not set(mod.REMOVED_RUN_IDS) & set(mod.EXPECTED_RUN_IDS)
    for reason in mod.REMOVED_RUN_IDS.values():
        assert "DEC-105" in reason


def test_a_missing_row_is_refused_even_when_both_sheets_agree(tmp_path: Path) -> None:
    """Two sheets can agree with each other and still be the wrong 30 runs."""
    mod = module()
    short = mod.EXPECTED_RUN_IDS[:30]
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 30, n=30, run_ids=short)
    b = sheet(tmp_path / "b.csv", ["later_symptom"] * 30, n=30, run_ids=short)
    with pytest.raises(mod.NotEnoughRows, match="not the expected 31 runs"):
        mod.compare(a, b)


def test_a_removed_run_coming_back_is_named_in_the_refusal(tmp_path: Path) -> None:
    """The failure mode this guards: somebody re-exports the sheet and the three return."""
    mod = module()
    roster = (*mod.EXPECTED_RUN_IDS, "humaneval_macnet_0001")
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 32, n=32, run_ids=roster)
    b = sheet(tmp_path / "b.csv", ["later_symptom"] * 32, n=32, run_ids=roster)
    with pytest.raises(mod.NotEnoughRows) as caught:
        mod.compare(a, b)
    message = str(caught.value)
    assert "REMOVED RUNS ARE BACK" in message
    assert "humaneval_macnet_0001" in message
    assert "accepted rewriter step" in message


def test_only_the_seven_categories_are_allowed(tmp_path: Path) -> None:
    mod = module()
    assert mod.REASONS == (
        "no_answer",
        "cut_off",
        "format_rule",
        "missing_check",
        "later_symptom",
        "different_mistake",
        "other",
    )
    labels = ["later_symptom"] * 39 + ["reasoning"]  # the old free-text habit
    with pytest.raises(mod.NotEnoughRows) as caught:
        mod.compare(
            sheet(tmp_path / "a.csv", labels),
            sheet(tmp_path / "b.csv", ["later_symptom"] * 40),
            expected_ids=ids(),
        )
    assert "not one of the seven allowed" in str(caught.value)
    assert "'reasoning'" in str(caught.value)


def test_other_without_a_note_is_refused(tmp_path: Path) -> None:
    """`other` is the escape hatch, and one with no explanation is a silent category."""
    mod = module()
    labels = ["later_symptom"] * 39 + ["other"]
    with pytest.raises(mod.NotEnoughRows, match="with no note"):
        mod.compare(
            sheet(tmp_path / "a.csv", labels),
            sheet(tmp_path / "b.csv", ["later_symptom"] * 40),
            expected_ids=ids(),
        )


def test_other_with_a_note_is_allowed(tmp_path: Path) -> None:
    mod = module()
    labels = ["later_symptom"] * 39 + ["other"]
    notes = [""] * 39 + ["the log stops mid-sentence and no rule covers that"]
    result = mod.compare(
        sheet(tmp_path / "a.csv", labels, notes),
        sheet(tmp_path / "b.csv", labels, notes),
        expected_ids=ids(),
    )
    assert result.n_both == 40
    assert "other" in result.categories


# ------------------------------------------------------------------ the arithmetic


def test_perfect_agreement_over_two_categories_is_kappa_one(tmp_path: Path) -> None:
    mod = module()
    labels = ["later_symptom", "missing_check"] * 20
    result = mod.compare(
        sheet(tmp_path / "a.csv", labels), sheet(tmp_path / "b.csv", labels),
        expected_ids=ids(),
    )
    assert result.n_both == 40
    assert result.agreed == 40
    assert result.percent == pytest.approx(100.0)
    assert result.kappa == pytest.approx(1.0)
    assert result.differences == []


def test_agreement_no_better_than_chance_is_kappa_zero(tmp_path: Path) -> None:
    """Both always write `reasoning` 50% of the time, and agree exactly as often as that predicts.

    A raw percentage calls this 50% agreement, which sounds like something. Kappa calls it 0.
    """
    mod = module()
    a_labels = ["later_symptom"] * 20 + ["missing_check"] * 20
    b_labels = (["later_symptom"] * 10 + ["missing_check"] * 10) * 2
    result = mod.compare(
        sheet(tmp_path / "a.csv", a_labels), sheet(tmp_path / "b.csv", b_labels),
        expected_ids=ids(),
    )
    assert result.percent == pytest.approx(50.0)
    assert result.kappa == pytest.approx(0.0, abs=1e-9)


def test_one_category_everywhere_does_not_divide_by_zero(tmp_path: Path) -> None:
    """Both wrote the same single category 40 times. Agreement is total and kappa is undefined."""
    mod = module()
    labels = ["later_symptom"] * 40
    result = mod.compare(
        sheet(tmp_path / "a.csv", labels), sheet(tmp_path / "b.csv", labels),
        expected_ids=ids(),
    )
    assert result.kappa == 1.0
    assert result.categories == ["later_symptom"]
    report = mod.render(result, tmp_path / "a.csv", tmp_path / "b.csv")
    assert "kappa is undefined" in report


def test_partial_agreement_is_computed_by_hand_and_matches(tmp_path: Path) -> None:
    """34 rows: 30 agree, 4 do not. Worked through here so the formula is checked, not trusted.

    A says reasoning on 20 rows and tool on 14. Of A's 20 reasoning, B agrees on 18 and says
    tool on 2; of A's 14 tool, B agrees on 12 and says reasoning on 2. So 30 agree and 4 do not,
    and B's own marginals come to 20 reasoning and 14 tool as well.

    observed = 30/34
    expected = (20/34)(20/34) + (14/34)(14/34) = (400 + 196)/1156 = 596/1156
    kappa    = (30/34 - 596/1156) / (1 - 596/1156) = 0.757...
    """
    mod = module()
    a_labels = ["later_symptom"] * 20 + ["missing_check"] * 14
    b_labels = (
        ["later_symptom"] * 18 + ["missing_check"] * 2 + ["missing_check"] * 12
        + ["later_symptom"] * 2
    )
    result = mod.compare(
        sheet(tmp_path / "a.csv", a_labels), sheet(tmp_path / "b.csv", b_labels),
        expected_ids=ids(),
    )
    assert result.n_both == 34
    assert result.agreed == 30
    assert result.counts_a == {"later_symptom": 20, "missing_check": 14}
    assert result.counts_b == {"later_symptom": 20, "missing_check": 14}
    observed, expected = 30 / 34, 596 / 1156
    assert result.kappa == pytest.approx((observed - expected) / (1 - expected))
    assert result.kappa == pytest.approx(0.7571, abs=1e-4)


# ------------------------------------------------------------------ the report


def test_the_report_lists_every_disagreement_with_both_notes(tmp_path: Path) -> None:
    mod = module()
    a_labels = ["later_symptom"] * 34
    b_labels = ["later_symptom"] * 32 + ["missing_check", "format_rule"]
    notes_a = [""] * 32 + ["I read it as a bad inference", ""]
    notes_b = [""] * 32 + ["the tool returned nothing", "nobody checked it"]
    result = mod.compare(
        sheet(tmp_path / "a.csv", a_labels, notes_a),
        sheet(tmp_path / "b.csv", b_labels, notes_b),
        expected_ids=ids(),
    )
    assert len(result.differences) == 2
    report = mod.render(result, tmp_path / "a.csv", tmp_path / "b.csv")
    assert "made_up_032" in report and "made_up_033" in report
    assert "I read it as a bad inference" in report
    assert "the tool returned nothing" in report
    assert "nobody checked it" in report
    # A row with no note shows a dash rather than an empty cell.
    assert "| — |" in report


def test_the_command_line_exits_two_on_a_refusal(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 10)
    b = sheet(tmp_path / "b.csv", ["later_symptom"] * 10)
    assert mod.main(["--a", str(a), "--b", str(b)]) == 2


def test_the_command_line_writes_the_report_when_asked(tmp_path: Path) -> None:
    mod = module()
    # The real roster, because `main` checks the real roster and must keep doing so.
    roster = mod.EXPECTED_RUN_IDS
    a = sheet(tmp_path / "a.csv", ["later_symptom"] * 31, n=31, run_ids=roster)
    b = sheet(tmp_path / "b.csv", ["later_symptom"] * 31, n=31, run_ids=roster)
    out = tmp_path / "report.md"
    assert mod.main(["--a", str(a), "--b", str(b), "--out", str(out)]) == 0
    assert "31 of 31 rows" in out.read_text(encoding="utf-8")


# ------------------------------------------------- the real sheets stay untouched


def test_the_two_real_sheets_are_blank_and_nothing_here_fills_them() -> None:
    """Two people must categorise these independently; a prefilled sheet is not a second reading.

    This reads only the two columns that must be EMPTY — never a category anyone has written.
    """
    for who in ("rehman", "umair"):
        path = REPO / "data" / "exports" / f"error_analysis_{who}.csv"
        if not path.exists():
            pytest.skip("data/exports/ is git-ignored; the sheets are not in a fresh clone")
        with path.open(encoding="utf-8-sig", newline="") as handle:
            rows = list(csv.DictReader(handle))
        assert len(rows) == 31
        assert "note" in rows[0]
        assert all(row["reason_category"] == "" for row in rows), (
            f"{path.name} has a category in it already — it must be filled by a person, "
            "and never by this repository"
        )


def test_the_script_cannot_write_a_sheet_at_all() -> None:
    """Structural: it reads two CSVs and writes a markdown report. It never writes a CSV.

    The strongest version of "it never fills anything in" is that it has no way to: no
    `csv.writer`, no `DictWriter`, no `writerow` anywhere in the file.
    """
    source = (REPO / "scripts" / "compare_error_analysis.py").read_text(encoding="utf-8")
    for forbidden in ("writerow", "DictWriter", "csv.writer"):
        assert forbidden not in source, f"the script can write a CSV ({forbidden})"


# --------------------------------------------------------- the real-error set


def real_ids() -> tuple[str, ...]:
    path = REPO / "data" / "splits" / "error_analysis_real_runs.txt"
    return tuple(
        line.strip()
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip() and not line.startswith("#")
    )


def test_the_real_roster_is_thirty_committed_test_a_runs() -> None:
    """The roster is committed BEFORE anybody labels, so it is a fact the sheets are held to.

    Reading it is not reading a label: it lists which runs are to be read, not what anyone said
    about them.
    """
    picked = real_ids()
    assert len(picked) == 30
    assert len(set(picked)) == 30, "a run is in the roster twice"
    assert sum(1 for r in picked if r.startswith("ww_hc_")) == 15
    assert sum(1 for r in picked if r.startswith("ww_ag_")) == 15
    testa = set((REPO / "data" / "splits" / "testA.txt").read_text(encoding="utf-8").split())
    assert set(picked) <= testa, "a roster run is not in Test A"


def test_the_real_set_uses_its_own_file_names_and_its_own_row_count() -> None:
    mod = module()
    planted, real = mod.sheet_set("planted"), mod.sheet_set("real")
    assert real.min_rows == 30
    assert real.run_ids == real_ids()
    assert "real" in real.path_a.name and "real" in real.path_b.name
    assert {real.path_a, real.path_b}.isdisjoint({planted.path_a, planted.path_b}), (
        "the real sheets must not be the planted ones under another name"
    )


def test_an_unknown_set_is_refused() -> None:
    mod = module()
    with pytest.raises(mod.NotEnoughRows):
        mod.sheet_set("whatever")


def fake_sets(mod, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, n: int = 4) -> None:
    """Point both sets at invented sheets, so --cross can be exercised without real labels."""
    roster = tmp_path / "roster.txt"
    roster.write_text(
        "# invented\n" + "".join(f"made_up_{i:03d}\n" for i in range(n)), encoding="utf-8"
    )
    monkeypatch.setattr(mod, "REAL_ROSTER", roster)
    monkeypatch.setattr(mod, "REAL_ROWS", n)
    monkeypatch.setattr(mod, "MIN_ROWS", n)
    monkeypatch.setattr(mod, "EXPECTED_RUN_IDS", ids(n))
    monkeypatch.setattr(mod, "DEFAULT_A", tmp_path / "planted_a.csv")
    monkeypatch.setattr(mod, "DEFAULT_B", tmp_path / "planted_b.csv")
    monkeypatch.setattr(mod, "REAL_A", tmp_path / "real_a.csv")
    monkeypatch.setattr(mod, "REAL_B", tmp_path / "real_b.csv")


def test_cross_refuses_while_either_set_is_unfinished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mod = module()
    fake_sets(mod, tmp_path, monkeypatch)
    full = ["cut_off"] * 4
    sheet(tmp_path / "planted_a.csv", full, n=4)
    sheet(tmp_path / "planted_b.csv", full, n=4)
    sheet(tmp_path / "real_a.csv", ["cut_off"] * 3, n=4)  # one row still blank
    sheet(tmp_path / "real_b.csv", full, n=4)

    assert mod.main(["--cross"]) == 2
    message = capsys.readouterr().err
    assert "the real set is not ready" in message
    assert "cannot be compared yet" in message


def test_cross_compares_both_readers_of_both_sets_once_they_are_done(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    mod = module()
    fake_sets(mod, tmp_path, monkeypatch)
    sheet(tmp_path / "planted_a.csv", ["cut_off"] * 4, n=4)
    sheet(tmp_path / "planted_b.csv", ["cut_off"] * 4, n=4)
    sheet(tmp_path / "real_a.csv", ["later_symptom"] * 4, n=4)
    sheet(tmp_path / "real_b.csv", ["later_symptom"] * 2 + ["cut_off"] * 2, n=4)

    out = tmp_path / "cross.md"
    assert mod.main(["--cross", "--out", str(out)]) == 0
    report = out.read_text(encoding="utf-8")
    # Eight readings a side: four runs, two readers.
    assert "planted (8 readings)" in report
    assert "real (8 readings)" in report
    # cut_off: 8 of 8 planted, 2 of 8 real -> 25.0% against 100.0%, down 75 points.
    assert "| cut_off | 8 (100.0%) | 2 (25.0%) | -75.0 pts |" in report
    assert "| later_symptom | 0 (0.0%) | 6 (75.0%) | +75.0 pts |" in report
    assert "No significance test is run" in report


def test_cross_will_not_take_a_hand_picked_pair_of_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """--cross is about the two real sets. Letting --a point anywhere makes the label a lie."""
    mod = module()
    fake_sets(mod, tmp_path, monkeypatch)
    assert mod.main(["--cross", "--a", str(tmp_path / "planted_a.csv")]) == 2
    assert "drop --a and --b" in capsys.readouterr().err


# ------------------------------------------- the kappa interval (TASK 4, 1 January 2027)


def test_the_kappa_interval_is_a_row_level_bootstrap_at_the_projects_convention() -> None:
    """A kappa reported without an interval invites 0.745 to be read as a measurement."""
    assert module().KAPPA_RESAMPLES == 10_000
    assert module().KAPPA_SEED == 42


def test_the_interval_brackets_the_point_estimate_and_is_deterministic() -> None:
    pairs = [("a", "a")] * 20 + [("a", "b")] * 5 + [("b", "b")] * 5
    point = module().cohens_kappa(pairs)
    low, high = module().kappa_interval(pairs)
    assert low <= point <= high
    assert (low, high) == module().kappa_interval(pairs), "fixed seed"


def test_perfect_agreement_gives_an_interval_with_no_width() -> None:
    pairs = [("a", "a")] * 15 + [("b", "b")] * 15
    assert module().kappa_interval(pairs) == (1.0, 1.0)


def test_thirty_rows_give_a_wide_interval_and_that_is_the_point() -> None:
    """The real round-one shape: 24 of 30 agreed over six categories."""
    pairs = (
        [("different_mistake", "different_mistake")] * 8
        + [("later_symptom", "later_symptom")] * 5
        + [("format_rule", "format_rule")] * 4
        + [("missing_check", "missing_check")] * 3
        + [("cut_off", "cut_off")] * 3
        + [("no_answer", "no_answer")] * 1
        + [("different_mistake", "cut_off")] * 3
        + [("later_symptom", "different_mistake")] * 1
        + [("cut_off", "different_mistake")] * 1
        + [("missing_check", "different_mistake")] * 1
    )
    assert len(pairs) == 30
    low, high = module().kappa_interval(pairs)
    assert high - low > 0.2, "30 rows cannot pin kappa, and the interval must show it"


def test_the_round_one_report_is_anonymous_and_carries_both_hashes() -> None:
    """TASK 4: reader A and reader B, never the names, and the sha256 of both sheets."""
    from agentdoctor.paths import REPORTS_DIR

    path = REPORTS_DIR / "error_analysis_planted_round1.md"
    if not path.is_file():
        pytest.skip("the round-one report has not been written on this machine")
    text = path.read_text(encoding="utf-8")
    assert "reader A" in text and "reader B" in text
    for name in ("error_analysis_rehman", "error_analysis_umair", "Umair"):
        assert name not in text, f"{name!r} re-identifies a reader"
    assert text.count("`c0c0d75e") == 1 and text.count("`f39c6623") == 1, "both sha256"
    assert "**0.745** [0.533, 0.914]" in text
    assert "24" in text and "30" in text
    for limit in (
        "exploratory (DEC-105)",
        #: ⛔ **Corrected 1 Jan 2027.** This pinned "31 selected planted runs", and the sentence it
        #: pinned said the roster was "the Test B runs" — which it is not. The `set` column says
        #: `routerfit` and `promptdev`, and the 31 ids are 22 router-fit and 9 prompt-dev with none
        #: in either test set. The old wording described a DEC-060 violation that did not happen.
        "31 selected ROUTER-FIT and PROMPT-DEV runs",
        "before choosing",
    ):
        assert limit in text, f"the report must state: {limit}"
    #: The claim itself, not the word: the correction quotes the old sentence and names the sets
    #: the roster is **not** drawn from, so both have to keep mentioning Test B.
    assert "roster is the Test B runs" not in text
    assert "22 router-fit and 9 prompt-dev" in text
    #: The blindness limit may not be restated as a bound on a number: nothing on either sheet says
    #: which runs, so there is nothing to correct — only a limit on how the figures may be read.
    assert "upper bound" not in text
    #: Reader A's confirmation of the empty row, which arrived after the round was locked and
    #: therefore does **not** enter the 30-row agreement.
    assert "gaia_magentic-one_0031" in text
    assert "does not enter the 30-row agreement" in text.replace("**", "")
    assert "NOT in the paper" in text
