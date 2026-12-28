"""`scripts/compare_error_analysis.py`, tested on MADE-UP data only.

**Why made-up data and nothing else.** The two real sheets must be filled by two people
independently. A test that read them — even to assert their shape — would be a reason to look at
them, and the first thing a test failure would invite is a glance at what the other person wrote.
Every fixture here is invented in the test itself.

The two things worth pinning are the refusal and the arithmetic:

* it **refuses** below 34 rows filled in both, and says how many are missing on each side;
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


def sheet(path: Path, labels: list[str], notes: list[str] | None = None, n: int = 40) -> Path:
    """A made-up sheet: `n` rows, the first `len(labels)` carrying a category."""
    notes = notes or [""] * len(labels)
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["run_id", "task", "reason_category", "note"])
        writer.writeheader()
        for index in range(n):
            writer.writerow(
                {
                    "run_id": f"made_up_{index:03d}",
                    "task": f"invented task {index}",
                    "reason_category": labels[index] if index < len(labels) else "",
                    "note": notes[index] if index < len(notes) else "",
                }
            )
    return path


# ------------------------------------------------------------------ the refusal


def test_it_refuses_below_34_rows_and_says_what_is_missing(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["x"] * 33)
    b = sheet(tmp_path / "b.csv", ["x"] * 33)
    with pytest.raises(mod.NotEnoughRows) as caught:
        mod.compare(a, b)
    message = str(caught.value)
    assert "only 33" in message
    assert "34 are needed" in message
    assert "Nothing is computed" in message


def test_a_row_filled_on_one_side_only_does_not_count(tmp_path: Path) -> None:
    """34 filled on each side, but only 30 of them the SAME rows — and 30 is not enough.

    This is the case the floor exists for. Counting "34 filled" on either sheet would pass; what
    can actually be compared is the overlap, and here it is 30.
    """
    mod = module()
    a = sheet(tmp_path / "a.csv", ["x"] * 34)  # rows 0..33
    b = sheet(tmp_path / "b.csv", [""] * 4 + ["x"] * 34, n=40)  # rows 4..37
    with pytest.raises(mod.NotEnoughRows) as caught:
        mod.compare(a, b)
    message = str(caught.value)
    assert "only 30 of 40" in message
    # ...and the refusal says what each side is missing, so the two of them know who owes what.
    assert "a.csv: 34 filled, 6 blank" in message
    assert "b.csv: 34 filled, 6 blank" in message


def test_it_refuses_when_the_two_sheets_are_not_the_same_runs(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["x"] * 40)
    b = sheet(tmp_path / "b.csv", ["x"] * 40)
    rows = b.read_text(encoding="utf-8-sig").replace("made_up_000", "a_different_run")
    b.write_text(rows, encoding="utf-8-sig")
    with pytest.raises(mod.NotEnoughRows, match="not the same runs"):
        mod.compare(a, b)


def test_a_missing_sheet_refuses_rather_than_crashes(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["x"] * 40)
    with pytest.raises(mod.NotEnoughRows, match="no sheet at"):
        mod.compare(a, tmp_path / "there_is_no_such.csv")


# ------------------------------------------------------------------ the arithmetic


def test_perfect_agreement_over_two_categories_is_kappa_one(tmp_path: Path) -> None:
    mod = module()
    labels = ["reasoning", "tool"] * 20
    result = mod.compare(sheet(tmp_path / "a.csv", labels), sheet(tmp_path / "b.csv", labels))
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
    a_labels = ["reasoning"] * 20 + ["tool"] * 20
    b_labels = (["reasoning"] * 10 + ["tool"] * 10) * 2
    result = mod.compare(sheet(tmp_path / "a.csv", a_labels), sheet(tmp_path / "b.csv", b_labels))
    assert result.percent == pytest.approx(50.0)
    assert result.kappa == pytest.approx(0.0, abs=1e-9)


def test_one_category_everywhere_does_not_divide_by_zero(tmp_path: Path) -> None:
    """Both wrote the same single category 40 times. Agreement is total and kappa is undefined."""
    mod = module()
    labels = ["reasoning"] * 40
    result = mod.compare(sheet(tmp_path / "a.csv", labels), sheet(tmp_path / "b.csv", labels))
    assert result.kappa == 1.0
    assert result.categories == ["reasoning"]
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
    a_labels = ["reasoning"] * 20 + ["tool"] * 14
    b_labels = ["reasoning"] * 18 + ["tool"] * 2 + ["tool"] * 12 + ["reasoning"] * 2
    result = mod.compare(sheet(tmp_path / "a.csv", a_labels), sheet(tmp_path / "b.csv", b_labels))
    assert result.n_both == 34
    assert result.agreed == 30
    assert result.counts_a == {"reasoning": 20, "tool": 14}
    assert result.counts_b == {"reasoning": 20, "tool": 14}
    observed, expected = 30 / 34, 596 / 1156
    assert result.kappa == pytest.approx((observed - expected) / (1 - expected))
    assert result.kappa == pytest.approx(0.7571, abs=1e-4)


# ------------------------------------------------------------------ the report


def test_the_report_lists_every_disagreement_with_both_notes(tmp_path: Path) -> None:
    mod = module()
    a_labels = ["reasoning"] * 34
    b_labels = ["reasoning"] * 32 + ["tool", "verification"]
    notes_a = [""] * 32 + ["I read it as a bad inference", ""]
    notes_b = [""] * 32 + ["the tool returned nothing", "nobody checked it"]
    result = mod.compare(
        sheet(tmp_path / "a.csv", a_labels, notes_a),
        sheet(tmp_path / "b.csv", b_labels, notes_b),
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
    a = sheet(tmp_path / "a.csv", ["x"] * 10)
    b = sheet(tmp_path / "b.csv", ["x"] * 10)
    assert mod.main(["--a", str(a), "--b", str(b)]) == 2


def test_the_command_line_writes_the_report_when_asked(tmp_path: Path) -> None:
    mod = module()
    a = sheet(tmp_path / "a.csv", ["reasoning"] * 34)
    b = sheet(tmp_path / "b.csv", ["reasoning"] * 34)
    out = tmp_path / "report.md"
    assert mod.main(["--a", str(a), "--b", str(b), "--out", str(out)]) == 0
    assert "34 of 40 rows" in out.read_text(encoding="utf-8")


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
        assert len(rows) == 34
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
