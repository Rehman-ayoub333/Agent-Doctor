"""Compare two filled error-analysis sheets. $0, no model, no network.

**What this is for.** `data/exports/error_analysis_rehman.csv` and `error_analysis_umair.csv` are
the same **31 runs**, to be read and categorised by **two people independently**. This script says
how far they agree, and lists every row where they do not — which is the list the two of them then
sit down with.

**It was 34 until 29 December 2026 (DEC-105).** Three runs were removed because **the cheap model's
answer is accepted by the dataset's own rule**: `humaneval_macnet_0001`, `humaneval_macnet_0015` and
`bigcodebench_macnet_0145` all name the **rewriter** step, which that benchmark's
`accepted_predictions` field lists as a correct attribution beside the critic step our label
records. Asking two people *why the cheap model was wrong* on a run where it was arguably right is
asking the wrong question, and a category written in answer to it would be noise in the kappa.

**Three rules it enforces rather than trusts.**

1. **It requires exactly the 31 run ids below, in both sheets.** Not "at least 31" and not "the same
   set as each other": the exact list, so neither a row quietly dropped nor one of the three removed
   runs quietly restored can reach an agreement figure.
2. **It refuses below 31 rows filled in both**, and the refusal names how many are missing on each
   side. A kappa computed on a handful of rows is a number with no standing, and the easiest way to
   produce one is to run this before the work is done.
3. **It never fills anything in.** It reads two files and writes a report; nothing here chooses a
   category, suggests one, or copies one sheet onto the other. The source sheet was exported with
   `reason_category` empty, and the two copies keep it that way.

**Only seven categories are allowed**, listed in `REASONS` below, and `other` must carry a note.
**DEC-105 records that the seven were written after reading the cheap model's explanations and
before any run was labelled**, which is what makes this analysis **exploratory**: the category set
was shaped by the data it is used on, so it describes these 31 runs and is not a taxonomy with
standing beyond them.

**Cohen's kappa**, not raw agreement, because the categories are not equally common: two people who
both write `reasoning` most of the time will agree often by chance alone, and kappa is agreement
after that chance is taken out. Both figures are reported, because they answer different
questions — "how often did they write the same thing" and "how much of that was more than luck".

    uv run python scripts/compare_error_analysis.py
    uv run python scripts/compare_error_analysis.py --a sheet1.csv --b sheet2.csv --out report.md
"""

from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DEFAULT_A = REPO / "data" / "exports" / "error_analysis_rehman.csv"
DEFAULT_B = REPO / "data" / "exports" / "error_analysis_umair.csv"

#: The whole sheet. Fewer than this filled in both and the script refuses: the sheets have 31
#: runs, and a kappa on a subset of a 31-row sample is not a measurement of anything.
MIN_ROWS = 31

#: The exact 31 runs, in the order the sheets carry them. Hard-coded rather than read from one of
#: the sheets, because the sheets are the thing being checked: reading the list from file A and
#: comparing file B against it would accept any pair of files that agree with each other.
EXPECTED_RUN_IDS = (
    "bigcodebench_macnet_0001",
    "bigcodebench_macnet_0040",
    "bigcodebench_macnet_0090",
    "bigcodebench_macnet_0091",
    "gaia_magentic-one_0031",
    "gaia_magentic-one_0040",
    "gaia_magentic-one_0047",
    "gaia_magentic-one_0051",
    "gaia_magentic-one_0290",
    "gaia_magentic-one_0302",
    "math_mathchat_0214",
    "math_mathchat_0286",
    "mmlu_pro_mathchat_0029",
    "mmlu_pro_mathchat_0139",
    "mmlu_pro_mathchat_0178",
    "simpleqa_verified_magentic-one_0068",
    "simpleqa_verified_magentic-one_0101",
    "simpleqa_verified_magentic-one_0120",
    "simpleqa_verified_magentic-one_0166",
    "simpleqa_verified_magentic-one_0349",
    "simpleqa_verified_magentic-one_0353",
    "simpleqa_verified_magentic-one_0355",
    "bigcodebench_macnet_0005",
    "bigcodebench_macnet_0117",
    "bigcodebench_metagpt_0024",
    "gaia_magentic-one_0100",
    "math_mathchat_0108",
    "scibench_mathchat_0246",
    "scibench_mathchat_0264",
    "simpleqa_verified_magentic-one_0465",
    "simpleqa_verified_magentic-one_0507",
)

#: Removed on 29 Dec 2026 under DEC-105, with the reason, so the three cannot drift back in
#: unexplained. On each of them the cheap model named the **rewriter** step, which the benchmark's
#: `accepted_predictions` field lists as correct beside the critic step our label records.
REMOVED_RUN_IDS = {
    "humaneval_macnet_0001": "cheap answer is the accepted rewriter step (DEC-105)",
    "humaneval_macnet_0015": "cheap answer is the accepted rewriter step (DEC-105)",
    "bigcodebench_macnet_0145": "cheap answer is the accepted rewriter step (DEC-105)",
}

#: The seven allowed categories. **Written after reading the cheap model's explanations and before
#: any run was labelled** (DEC-105), which is why the analysis is exploratory and is described that
#: way everywhere it appears. A category outside this set is a refusal, not a warning: a free-text
#: label defeats the point of measuring agreement at all.
REASONS = (
    "no_answer",
    "cut_off",
    "format_rule",
    "missing_check",
    "later_symptom",
    "different_mistake",
    "other",
)
#: `other` is the escape hatch, and an escape hatch with no explanation is a silent category.
REASON_NEEDING_NOTE = "other"

KEY = "run_id"
LABEL = "reason_category"
NOTE = "note"


class NotEnoughRows(RuntimeError):
    """Raised instead of reporting an agreement figure nobody should quote."""


@dataclass
class Comparison:
    n_rows: int
    n_both: int
    agreed: int
    kappa: float
    categories: list[str]
    differences: list[tuple[str, str, str, str, str]] = field(default_factory=list)
    counts_a: Counter = field(default_factory=Counter)
    counts_b: Counter = field(default_factory=Counter)

    @property
    def percent(self) -> float:
        return 100.0 * self.agreed / self.n_both if self.n_both else 0.0


def read_sheet(path: Path) -> dict[str, dict[str, str]]:
    if not path.exists():
        raise NotEnoughRows(f"no sheet at {path}")
    # utf-8-sig because the exported sheets carry a BOM for Excel's sake.
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        raise NotEnoughRows(f"{path.name} has no rows")
    for required in (KEY, LABEL):
        if required not in rows[0]:
            raise NotEnoughRows(f"{path.name} has no {required!r} column")
    return {str(row[KEY]).strip(): row for row in rows}


def cohens_kappa(pairs: list[tuple[str, str]]) -> float:
    """Cohen's kappa for two raters over the categories they actually used.

    `(observed - expected) / (1 - expected)`, where expected is what two raters with these
    marginal habits would agree on by chance. Returns 1.0 when they agree on everything **and**
    used more than one category; when both used only one category for every row, agreement is
    total but kappa is undefined (`1 - expected` is zero) and this returns 1.0 with that stated
    in the report rather than dividing by zero.
    """
    total = len(pairs)
    if not total:
        return 0.0
    observed = sum(1 for left, right in pairs if left == right) / total
    left_counts = Counter(left for left, _ in pairs)
    right_counts = Counter(right for _, right in pairs)
    expected = sum(
        (left_counts[label] / total) * (right_counts[label] / total)
        for label in set(left_counts) | set(right_counts)
    )
    if abs(1.0 - expected) < 1e-12:
        return 1.0
    return (observed - expected) / (1.0 - expected)


def compare(
    path_a: Path,
    path_b: Path,
    *,
    min_rows: int = MIN_ROWS,
    expected_ids: tuple[str, ...] = EXPECTED_RUN_IDS,
) -> Comparison:
    """`expected_ids` is a parameter only so the kappa tests can use invented rows.

    The default is the real roster, and the real sheets are always checked against it; a test about
    arithmetic should not have to carry 31 production run ids to say what 30 agreements make.
    """
    sheet_a, sheet_b = read_sheet(path_a), read_sheet(path_b)

    only_a = sorted(set(sheet_a) - set(sheet_b))
    only_b = sorted(set(sheet_b) - set(sheet_a))
    if only_a or only_b:
        raise NotEnoughRows(
            "the two sheets are not the same runs, so they cannot be compared: "
            f"{len(only_a)} only in {path_a.name}, {len(only_b)} only in {path_b.name}. "
            f"First differences: {(only_a + only_b)[:3]}"
        )

    expected = set(expected_ids)
    for path, sheet in ((path_a, sheet_a), (path_b, sheet_b)):
        missing = sorted(expected - set(sheet))
        extra = sorted(set(sheet) - expected)
        restored = [run_id for run_id in extra if run_id in REMOVED_RUN_IDS]
        if missing or extra:
            detail = [f"{path.name} is not the expected {len(expected)} runs."]
            if missing:
                detail.append(f"missing {len(missing)}: {missing[:3]}")
            if restored:
                detail.append(
                    "REMOVED RUNS ARE BACK: "
                    + "; ".join(f"{r} - {REMOVED_RUN_IDS[r]}" for r in restored)
                )
            if [run_id for run_id in extra if run_id not in REMOVED_RUN_IDS]:
                unknown = [run_id for run_id in extra if run_id not in REMOVED_RUN_IDS]
                detail.append(f"unknown {len(unknown)}: {unknown[:3]}")
            raise NotEnoughRows(" ".join(detail))

    bad_label = [
        f"{run_id}: {str(sheet[LABEL]).strip()!r}"
        for sheet_rows in (sheet_a, sheet_b)
        for run_id, sheet in sheet_rows.items()
        if str(sheet[LABEL]).strip() and str(sheet[LABEL]).strip() not in REASONS
    ]
    if bad_label:
        raise NotEnoughRows(
            f"{len(bad_label)} row(s) use a category that is not one of the seven allowed "
            f"{list(REASONS)}: {bad_label[:5]}"
        )
    no_note = [
        run_id
        for sheet_rows in (sheet_a, sheet_b)
        for run_id, sheet in sheet_rows.items()
        if str(sheet[LABEL]).strip() == REASON_NEEDING_NOTE
        and not str(sheet.get(NOTE, "")).strip()
    ]
    if no_note:
        raise NotEnoughRows(
            f"{len(no_note)} row(s) are marked {REASON_NEEDING_NOTE!r} with no note: "
            f"{sorted(set(no_note))[:5]}. A category nobody can read back is not a category."
        )

    filled_a = {k for k, r in sheet_a.items() if str(r[LABEL]).strip()}
    filled_b = {k for k, r in sheet_b.items() if str(r[LABEL]).strip()}
    both = sorted(filled_a & filled_b)

    if len(both) < min_rows:
        raise NotEnoughRows(
            f"only {len(both)} of {len(sheet_a)} rows are filled in BOTH sheets, and "
            f"{min_rows} are needed before any agreement figure is reported.\n"
            f"  {path_a.name}: {len(filled_a)} filled, {len(sheet_a) - len(filled_a)} blank\n"
            f"  {path_b.name}: {len(filled_b)} filled, {len(sheet_b) - len(filled_b)} blank\n"
            "Nothing is computed. Finish the sheets and run this again."
        )

    pairs = [
        (str(sheet_a[k][LABEL]).strip(), str(sheet_b[k][LABEL]).strip()) for k in both
    ]
    differences = [
        (
            k,
            left,
            right,
            str(sheet_a[k].get(NOTE, "")).strip(),
            str(sheet_b[k].get(NOTE, "")).strip(),
        )
        for k, (left, right) in zip(both, pairs, strict=True)
        if left != right
    ]
    return Comparison(
        n_rows=len(sheet_a),
        n_both=len(both),
        agreed=sum(1 for left, right in pairs if left == right),
        kappa=cohens_kappa(pairs),
        categories=sorted({label for pair in pairs for label in pair}),
        differences=differences,
        counts_a=Counter(left for left, _ in pairs),
        counts_b=Counter(right for _, right in pairs),
    )


def render(result: Comparison, path_a: Path, path_b: Path) -> str:
    lines = [
        "# Error analysis: how far the two readings agree",
        "",
        f"`{path_a.name}` against `{path_b.name}`. $0, no model.",
        "",
        f"- **{result.n_both} of {result.n_rows} rows** filled in both sheets",
        f"- **{result.agreed} agreed, {len(result.differences)} differed** "
        f"— {result.percent:.1f}% raw agreement",
        f"- **Cohen's kappa {result.kappa:.3f}**"
        + (
            "  ⚠️ both readers used a single category for every row, so agreement is total and "
            "kappa is undefined; 1.000 is reported for completeness and means nothing here"
            if len(result.categories) < 2
            else ""
        ),
        "",
        "Kappa is agreement *after chance is taken out*. Two readers who both write the most "
        "common category most of the time will agree often by luck, and the raw percentage "
        "cannot tell that apart from reading the same evidence the same way.",
        "",
        "## What each reader used",
        "",
        "| category | " + path_a.stem + " | " + path_b.stem + " |",
        "|---|---:|---:|",
    ]
    for label in result.categories:
        lines.append(f"| {label} | {result.counts_a[label]} | {result.counts_b[label]} |")

    lines += ["", "## Where they differ", ""]
    if not result.differences:
        lines.append("They agreed on every row. Nothing to settle.")
    else:
        lines += [
            f"**{len(result.differences)} rows.** These are the ones to sit down with.",
            "",
            f"| run | {path_a.stem} | {path_b.stem} | {path_a.stem}'s note | "
            f"{path_b.stem}'s note |",
            "|---|---|---|---|---|",
        ]
        for run_id, left, right, note_a, note_b in result.differences:
            lines.append(
                f"| `{run_id}` | {left} | {right} | {note_a or '—'} | {note_b or '—'} |"
            )
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--a", type=Path, default=DEFAULT_A)
    parser.add_argument("--b", type=Path, default=DEFAULT_B)
    parser.add_argument("--out", type=Path, default=None, help="write the report here as well")
    parser.add_argument(
        "--min-rows",
        type=int,
        default=MIN_ROWS,
        help=f"refuse below this many rows filled in both (default {MIN_ROWS})",
    )
    args = parser.parse_args(argv)

    try:
        result = compare(args.a, args.b, min_rows=args.min_rows)
    except NotEnoughRows as refusal:
        print(f"REFUSED: {refusal}", file=sys.stderr)
        return 2

    report = render(result, args.a, args.b)
    print(report)
    if args.out:
        args.out.write_text(report, encoding="utf-8", newline="\n")
        print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
