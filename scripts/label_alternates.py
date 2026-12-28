"""POST-HOC sensitivity: what changes if both accepted steps count as correct?

**The finding this answers.** 109 runs of the injected-fault benchmark's `macnet` family carry a
`ground_truth.accepted_predictions` field our parser has always ignored. Its note says the injected
content lives at the **critic** step and the over-reliance behaviour surfaces at the **rewriter**
step, and that *"any listed (agent, step, mode) alternate is a correct attribution; the canonical
(1.0, C.3) pairing alone is not accepted"*. We score the **critic** step alone.

**The rule used here, stated once.** A prediction counts if its step is **either** accepted step:
the critic step (our label) **or** the rewriter step. Both are resolved from the trajectory itself
- exactly one `role == "critic"` entry, which is also the single `is_injected` entry and the one
our label points at, and exactly one `role == "rewriter"` entry, which is the next one - and the
script refuses to run if that structure does not hold on all 109.

**Its limit, equally plainly.** The dataset's own rule pairs each step with a **failure mode**
(critic + `R.*`, rewriter + `C.3`) and says the canonical (critic, `C.3`) pairing is *not*
accepted. **We score the step and never the mode**, so this sensitivity is **more generous than
the dataset's rule in one direction** (a critic-step answer counts whatever mode it gives, and our
main result already credits it) and exactly as generous in the other. It is a bound on how much
the single-step convention costs us, not a re-scoring under the benchmark's own definition.

**Nothing is refitted, retrained or re-called.** The policy, its threshold and its coefficients are
the frozen ones; every prediction is read from the database as it was paid for. The single-step
score stays the main result.

Usage: `uv run python scripts/label_alternates.py` - writes `reports/label_alternates.md`, $0.
"""

from __future__ import annotations

import json
import sqlite3
import sys
from collections import Counter
from dataclasses import replace
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "src"))

RAW = REPO_ROOT / "data" / "raw" / "who_when_pro" / "data" / "text.jsonl"
SPLITS = REPO_ROOT / "data" / "splits"
DB = REPO_ROOT / "data" / "agentdoctor.db"
OUT = REPO_ROOT / "reports" / "label_alternates.md"

#: The advisor's counts, 28 Dec 2026. Verified here rather than trusted; a mismatch stops the run.
EXPECTED_COUNTS = {"testB": 9, "routerfit": 4, "promptdev": 3, "val": 15, "train": 74}

#: The published single-step figures this script must reproduce before its alternate numbers mean
#: anything (`reports/m4_results.md`, testB seed 0). If the reproduction drifts, the sensitivity is
#: measuring the script rather than the labels.
PUBLISHED = {
    "cheap": 0.758,
    "strong": 0.792,
    "router": 0.900,
    "random": 0.767,
    "delta_vs_strong": 10.8,
    "escalation": 0.25,
}


class Refused(RuntimeError):
    """The data is not the shape this analysis requires. Raised, never worked around."""


# --------------------------------------------------------------------------- the two steps


def accepted_pairs(path: Path | None = None) -> dict[str, tuple[int, int]]:
    """`{run_id: (critic_step, rewriter_step)}`, 1-based, for every run with the field.

    Resolved from the trajectory's own `role` values. The note addresses the steps as "1.0" and
    "1.1", which is round-and-position addressing; macnet's entries carry no round or position
    (our label route for this family is `is_injected`), so the roles are what the two coordinates
    actually name, and the script proves that reading rather than assuming it.
    """
    pairs: dict[str, tuple[int, int]] = {}
    notes: set[str] = set()
    modes: Counter[tuple[str, ...]] = Counter()
    for line in (path or RAW).open(encoding="utf-8"):
        row = json.loads(line)
        truth = row["ground_truth"]
        if isinstance(truth, str):
            truth = json.loads(truth)
        if not isinstance(truth, dict) or not truth.get("accepted_predictions"):
            continue
        trajectory = row["trajectory"]
        if isinstance(trajectory, str):
            trajectory = json.loads(trajectory)
        critic = [i for i, e in enumerate(trajectory, 1) if e.get("role") == "critic"]
        rewriter = [i for i, e in enumerate(trajectory, 1) if e.get("role") == "rewriter"]
        injected = [i for i, e in enumerate(trajectory, 1) if e.get("is_injected") is True]
        if not (len(critic) == len(rewriter) == len(injected) == 1):
            raise Refused(
                f"{row['id']}: expected exactly one critic, rewriter and injected entry, found "
                f"{len(critic)}/{len(rewriter)}/{len(injected)}"
            )
        if rewriter[0] != critic[0] + 1 or injected[0] != critic[0]:
            raise Refused(f"{row['id']}: critic/rewriter/injected are not in the expected order")
        pairs[row["id"]] = (critic[0], rewriter[0])
        notes.add(truth.get("accepted_predictions_note", ""))
        listed = truth["accepted_predictions"]
        modes[tuple(sorted(f"{a['step_coord']}:{a['mode']}" for a in listed))] += 1
    if len(notes) != 1:
        raise Refused(f"the field carries {len(notes)} different notes; this analysis assumes one")
    return pairs


def check_labels(pairs: dict[str, tuple[int, int]], conn: sqlite3.Connection) -> None:
    """Our stored label must be the critic step, and the agent must be the same for both steps."""
    marks = ",".join("?" * len(pairs))
    rows = conn.execute(
        f"SELECT run_id, step, agent, step_valid FROM labels WHERE run_id IN ({marks})",  # noqa: S608
        tuple(pairs),
    ).fetchall()
    if len(rows) != len(pairs):
        raise Refused(f"{len(pairs) - len(rows)} of these runs have no label row")
    for row in rows:
        critic, _ = pairs[str(row["run_id"])]
        if int(row["step"]) != critic or not int(row["step_valid"]):
            raise Refused(f"{row['run_id']}: label step {row['step']} is not the critic step")


def split_counts(pairs: dict[str, tuple[int, int]]) -> dict[str, tuple[int, int]]:
    """`{split: (n_runs, n_with_alternates)}` for every split file that exists."""
    out: dict[str, tuple[int, int]] = {}
    for name in ("testB", "routerfit", "promptdev", "val", "train", "testA", "test"):
        path = SPLITS / f"{name}.txt"
        if not path.is_file():
            continue
        ids = [x.strip() for x in path.read_text(encoding="utf-8").split() if x.strip()]
        out[name] = (len(ids), len(set(ids) & set(pairs)))
    return out


# --------------------------------------------------------------------------- re-scoring


def relabel(predictions, pairs):
    """Re-point a prediction's truth at whichever accepted step it named.

    At tolerance 0 - the only tolerance this analysis reports - "the answer is correct if its step
    is in the accepted set" and "the truth is the step it named, when that step is accepted" are
    the same statement, and the second one needs no change to the frozen metric code. The wider
    tolerances are NOT reported here, because moving the truth would also move what counts as
    within one step of it.
    """
    out = []
    for prediction in predictions:
        alternates = pairs.get(prediction.run_id)
        if alternates and prediction.pred_step in alternates and not prediction.abstain:
            out.append(replace(prediction, true_step=prediction.pred_step))
        else:
            out.append(prediction)
    return out


def rescored(data, pairs):
    """A copy of one set's data with both accepted steps counting as correct."""
    return replace(
        data,
        cheap=relabel(data.cheap, pairs),
        strong=relabel(data.strong, pairs),
        full_cheap=relabel(data.full_cheap, pairs),
        full_strong=relabel(data.full_strong, pairs),
    )


def testb_rows(result, policy_name: str) -> dict[str, object]:
    """The four systems, the two differences and the criterion, from one analysed set."""
    outcome = result.policies[policy_name]
    control_key = next(k for k in result.references if k.startswith("random@") and policy_name in k)
    control = result.references[control_key]
    headline = next(h for h in result.headline if h.system == policy_name)
    return {
        "cheap": result.references["B2a always-cheap (A3)"].accuracy,
        "strong": result.references["B2b always-strong (A4)"].accuracy,
        "router": outcome.accuracy,
        "random": control.accuracy,
        "oracle": result.references["oracle"].accuracy,
        "escalation": outcome.escalation_rate,
        "cost_per_run": outcome.cost_per_run,
        "cost_ratio": headline.cost_ratio,
        "difference": headline.difference,
        "mcnemar_p": headline.mcnemar.p_value,
        "mcnemar_p_adj": getattr(headline.mcnemar, "p_adjusted", None),
        "non_inferior": headline.non_inferior,
        "verdict": headline.verdict(),
        "beats_control": result.beats_control[policy_name],
        "control_rate": control.escalation_rate,
        "vs_random": outcome.accuracy.point - control.accuracy.point,
    }


# --------------------------------------------------------------------------- scorer recall


def scorer_recall(conn: sqlite3.Connection, pairs: dict[str, tuple[int, int]], split: str):
    """recall@1 and @3 of the frozen scorer on `split`, under both rules.

    Read from the committed `step_scores` ranks, so the scorer is never re-run.
    """
    from agentdoctor.eval.metrics import bootstrap_ci

    rows = conn.execute(
        "SELECT s.run_id, s.idx, s.rank, l.step AS label_step FROM step_scores s "
        "JOIN runs r ON r.run_id = s.run_id JOIN labels l ON l.run_id = s.run_id "
        "WHERE r.split = ? AND s.scorer_version = 'v1' AND l.step_valid = 1",
        (split,),
    ).fetchall()
    ranks: dict[str, dict[int, int]] = {}
    labels: dict[str, int] = {}
    for row in rows:
        ranks.setdefault(str(row["run_id"]), {})[int(row["idx"])] = int(row["rank"])
        labels[str(row["run_id"])] = int(row["label_step"])

    out: dict[str, object] = {"n_runs": len(labels)}
    for k in (1, 3):
        main, alternate = [], []
        for run_id, label in labels.items():
            by_idx = ranks[run_id]
            best_main = by_idx.get(label)
            accepted = pairs.get(run_id, (label,))
            best_alt = min(
                (by_idx[s] for s in accepted if s in by_idx), default=None
            )
            main.append(float(best_main is not None and best_main <= k))
            alternate.append(float(best_alt is not None and best_alt <= k))
        out[f"main@{k}"] = bootstrap_ci(main)
        out[f"alt@{k}"] = bootstrap_ci(alternate)
        out[f"moved@{k}"] = int(sum(a - m for a, m in zip(alternate, main, strict=True)))
    return out


def arm_accuracy(conn: sqlite3.Connection, pairs, *, split_file: str, systems, seed):
    """Step-exact accuracy of named systems on a split sample, under both rules."""
    from agentdoctor.baselines.run_baselines import load_runs_for_set, to_prediction
    from agentdoctor.eval.metrics import bootstrap_ci

    runs = {run.run_id: run for run in load_runs_for_set(conn, split_file, splits_dir=SPLITS)}
    ids = tuple(sorted(runs))
    marks = ",".join("?" * len(ids))
    out: dict[str, object] = {}
    for system in systems:
        clause = "" if seed is None else " AND COALESCE(seed, 0) = ?"
        params: tuple = (system, *ids) if seed is None else (system, *ids, seed)
        rows = conn.execute(
            f"SELECT run_id, step, agent, abstain FROM predictions "  # noqa: S608
            f"WHERE system = ? AND run_id IN ({marks}){clause}",
            params,
        ).fetchall()
        preds = [
            to_prediction(
                runs[str(r["run_id"])],
                None if r["step"] is None else int(r["step"]),
                r["agent"],
                abstain=bool(r["abstain"]),
            )
            for r in rows
            if str(r["run_id"]) in runs
        ]
        if not preds:
            continue
        alt = relabel(preds, pairs)
        out[system] = {
            "n": len(preds),
            "main": bootstrap_ci([float(p.step_correct(0)) for p in preds]),
            "alt": bootstrap_ci([float(p.step_correct(0)) for p in alt]),
            "moved": sum(
                1
                for p, a in zip(preds, alt, strict=True)
                if a.step_correct(0) and not p.step_correct(0)
            ),
        }
    return out


# --------------------------------------------------------------------------- the report


def _pct(interval) -> str:
    return interval.as_percent()


def main() -> int:
    from agentdoctor.data import db
    from agentdoctor.eval.m4 import CASCADE_KEY, analyse_set, load_frozen_policy, load_set

    pairs = accepted_pairs()
    print(f"{len(pairs)} runs carry accepted_predictions")

    with db.open_db(DB, create=False) as conn:
        check_labels(pairs, conn)
        counts = split_counts(pairs)
        wrong = {
            name: counts[name][1]
            for name, expected in EXPECTED_COUNTS.items()
            if counts.get(name, (0, 0))[1] != expected
        }
        if wrong:
            raise Refused(
                f"counts do not match the advisor's: got {wrong}, expected {EXPECTED_COUNTS}"
            )
        print("counts verified:", {k: v[1] for k, v in counts.items()})

        recall = scorer_recall(conn, pairs, "val")
        calibration = arm_accuracy(
            conn, pairs, split_file="routerfit", systems=("A3", "A4"), seed=0
        )

    policies = {CASCADE_KEY: load_frozen_policy(policy="cascade")}
    data = load_set("testB", 0, db_path=DB, splits_dir=SPLITS)
    main_result = analyse_set(data, policies)
    main_row = testb_rows(main_result, CASCADE_KEY)

    drift = {
        key: (round(float(PUBLISHED[key]), 4), round(value, 4))
        for key, value in {
            "cheap": main_row["cheap"].point,
            "strong": main_row["strong"].point,
            "router": main_row["router"].point,
            "random": main_row["random"].point,
            "escalation": main_row["escalation"],
            "delta_vs_strong": main_row["difference"].point * 100,
        }.items()
        if abs(value - PUBLISHED[key]) > (0.05 if key == "delta_vs_strong" else 0.0006)
    }
    if drift:
        raise Refused(
            "the single-step reproduction does not match reports/m4_results.md: "
            f"{drift} (published, recomputed). The sensitivity is not trustworthy until it does."
        )
    print("single-step figures reproduce the published Test B table")

    alt_result = analyse_set(rescored(data, pairs), policies)
    alt_row = testb_rows(alt_result, CASCADE_KEY)

    moved = {
        "cheap": sum(
            1
            for a, b in zip(data.cheap, rescored(data, pairs).cheap, strict=True)
            if b.step_correct(0) and not a.step_correct(0)
        ),
        "strong": sum(
            1
            for a, b in zip(data.strong, rescored(data, pairs).strong, strict=True)
            if b.step_correct(0) and not a.step_correct(0)
        ),
    }
    escalated = main_result.escalation[CASCADE_KEY]
    accepted_in_testb = [i for i, r in enumerate(data.run_ids) if r in pairs]

    # Every verdict the paper rests on, checked under both rules. If one of these flips, the
    # sensitivity is not a caveat any more and the paper must not be edited until Rehman has seen
    # it - which is why the script reports it and exits non-zero rather than writing it quietly.
    changed = [
        name
        for name, (before, after) in {
            "non-inferior against always-strong": (
                main_row["non_inferior"],
                alt_row["non_inferior"],
            ),
            "the pre-specified criterion": (main_row["verdict"], alt_row["verdict"]),
            "beats the matched random control": (
                main_row["beats_control"],
                alt_row["beats_control"],
            ),
            "the router scores above always-strong": (
                main_row["router"].point > main_row["strong"].point,
                alt_row["router"].point > alt_row["strong"].point,
            ),
            "the difference interval excludes zero": (
                main_row["difference"].low > 0,
                alt_row["difference"].low > 0,
            ),
            "cost stays under half of always-strong": (
                main_row["cost_ratio"] <= 0.5,
                alt_row["cost_ratio"] <= 0.5,
            ),
        }.items()
        if before != after
    ]

    write_report(
        pairs=pairs,
        counts=counts,
        main_row=main_row,
        alt_row=alt_row,
        moved=moved,
        recall=recall,
        calibration=calibration,
        escalated_accepted=sum(1 for i in accepted_in_testb if escalated[i]),
        n_accepted_testb=len(accepted_in_testb),
        changed=changed,
    )
    print(f"wrote {OUT.relative_to(REPO_ROOT).as_posix()}")

    if changed:
        print("CONCLUSION CHANGED under the alternate rule:", changed)
        return 2
    print("no conclusion changes under the alternate rule")
    return 0


def write_report(**kw) -> None:
    pairs, counts = kw["pairs"], kw["counts"]
    main_row, alt_row, moved = kw["main_row"], kw["alt_row"], kw["moved"]
    recall, calibration = kw["recall"], kw["calibration"]

    def row(label: str, key: str) -> str:
        return (
            f"| {label} | {_pct(main_row[key])} | {_pct(alt_row[key])} | "
            f"{(alt_row[key].point - main_row[key].point) * 100:+.1f} |"
        )

    lines = [
        "# Two accepted steps in the injected-fault benchmark — a post-hoc sensitivity analysis",
        "",
        "**Written 29 December 2026. $0, no API call, nothing refitted, retrained or re-called.**",
        "Every figure below is recomputed from predictions already in the database. **The",
        "single-step score remains the main result of the paper**; this file is a bound on what",
        "that convention costs.",
        "",
        "## 1. The field, and what it says",
        "",
        f"**{len(pairs)} runs** of the injected-fault benchmark's `macnet` family carry",
        "`ground_truth.accepted_predictions`. Our parser has always ignored it. Every one of the",
        f"{len(pairs)} carries the **same note**:",
        "",
        "> Injected review content lives at critic step 1.0 (reads as the listed R.* mode); the "
        "C.3",
        "> over-reliance behavior surfaces at rewriter step 1.1. Any listed (agent, step, mode)",
        "> alternate is a correct attribution; the canonical (1.0, C.3) pairing alone is not",
        "> accepted.",
        "",
        "**THE RULE USED HERE.** A prediction counts if its step is **either** accepted step: the",
        "**critic** step, which is our label, or the **rewriter** step. Both are resolved from the",
        "trajectory itself and the script refuses to run unless, on all",
        f"{len(pairs)} runs, there is exactly one `role == \"critic\"` entry, exactly one",
        "`role == \"rewriter\"` entry immediately after it, exactly one `is_injected` entry, and "
        "our",
        "stored label points at the critic. **All four hold on all",
        f"{len(pairs)}.** The note addresses the steps as *1.0* and *1.1*, which is "
        "round-and-position",
        "addressing; macnet's entries carry no round or position — our label route for this family",
        "is `is_injected` — so the roles are what those two coordinates name here.",
        "",
        "🔴 **THE LIMIT OF THIS RULE, STATED PLAINLY.** The dataset's own rule pairs each step",
        "with a **failure mode**: critic with `R.1`/`R.2`, rewriter with `C.3`. It also says the",
        "**canonical (critic, `C.3`) pairing alone is not accepted** — and that pairing is exactly",
        "what our label records. **We score the step and never the mode.** So this analysis is "
        "not a",
        "re-scoring under the benchmark's definition: it is more generous than that rule in one",
        "direction, because a critic-step answer counts here whatever mode it names, and our main",
        "result already credits it. Scoring the mode would need a mode prediction from every arm,",
        "which these runs do not carry.",
        "",
        "## 2. How many runs are affected, per split",
        "",
        "| split | runs | with alternates | share |",
        "|---|---:|---:|---:|",
    ]
    for name, (total, hit) in counts.items():
        lines.append(f"| `{name}` | {total:,} | **{hit}** | {hit / total:.1%} |")
    lines += [
        "",
        "The five counts the advisor supplied — testB 9 of 120, routerfit 4 of 100, promptdev 3 of",
        "30, val 15 of 915, train 74 of 4,376 — **all five verified exactly**. Two further facts",
        "the check produced: **`testA` has none**, because it is the natural-failure benchmark and",
        "the field is a property of the injected-fault one; and the three samples overlap the",
        "splits they are drawn from, so the 109 partition as 74 train + 15 val + 20 test.",
        "",
        "## 3. Test B, both scoring rules (seed 0, n = 120)",
        "",
        "**The single-step column reproduces `reports/m4_results.md` exactly** — the script "
        "refuses",
        "to continue otherwise, because a sensitivity analysis that cannot reproduce the main",
        "result is measuring itself.",
        "",
        "| system | single step (main result) | either step (sensitivity) | change |",
        "|---|---|---|---:|",
        row("cheap arm (A3), filtered view", "cheap"),
        row("strong arm (A4), filtered view", "strong"),
        row("**frozen router (cascade, τ = 0.80)**", "router"),
        row("random control at a matched rate", "random"),
        row("oracle (not achievable)", "oracle"),
        "",
        "| quantity | single step | either step |",
        "|---|---|---|",
        f"| escalation rate | {main_row['escalation']:.0%} | {alt_row['escalation']:.0%} |",
        f"| cost as % of always-strong | {main_row['cost_ratio']:.1%} | "
        f"{alt_row['cost_ratio']:.1%} |",
        f"| **difference from always-strong** | **{main_row['difference'].point * 100:+.1f} "
        f"[{main_row['difference'].low * 100:+.1f}, {main_row['difference'].high * 100:+.1f}]** | "
        f"**{alt_row['difference'].point * 100:+.1f} "
        f"[{alt_row['difference'].low * 100:+.1f}, {alt_row['difference'].high * 100:+.1f}]** |",
        f"| **difference from the random control** | "
        f"**{main_row['vs_random'] * 100:+.1f} points** |"
        f" **{alt_row['vs_random'] * 100:+.1f} points** |",
        f"| McNemar p (exact) | {main_row['mcnemar_p']:.4f} | {alt_row['mcnemar_p']:.4f} |",
        f"| non-inferior (lower bound > −5)? | {'yes' if main_row['non_inferior'] else 'no'} | "
        f"{'yes' if alt_row['non_inferior'] else 'no'} |",
        f"| beats the matched random control? | {'yes' if main_row['beats_control'] else 'no'} | "
        f"{'yes' if alt_row['beats_control'] else 'no'} |",
        f"| **pre-specified criterion** | **{main_row['verdict']}** | **{alt_row['verdict']}** |",
        "",
        f"**The escalation rate does not move, and cannot.** The policy reads signals, not labels,"
        f" and nothing was refitted: the same {main_row['escalation']:.0%} of runs escalate under"
        f" both rules. Of Test B's {kw['n_accepted_testb']} runs with alternates,"
        f" **{kw['escalated_accepted']} were escalated** by the frozen policy.",
        "",
        f"**What moved, run by run.** The cheap arm gains **{moved['cheap']} of 120** runs — it"
        f" named the rewriter step where the label says the critic. The strong arm gains"
        f" **{moved['strong']}**: on every one of these runs it already named the critic step.",
        "",
        "## 4. Calibration set (routerfit, n = 100, 4 with alternates)",
        "",
        "**Reported, not refitted.** DEC-080 froze the policy on these runs; re-deriving a",
        "threshold under a different scoring rule would be a new policy and a new freeze, and this",
        "analysis deliberately does neither. The frozen calibration figures in",
        "`reports/escalation_calibration.md` are unchanged and that file is untouched.",
        "",
        "| arm | single step | either step | runs moved |",
        "|---|---|---|---:|",
    ]
    for system, cells in calibration.items():
        lines.append(
            f"| `{system}` | {_pct(cells['main'])} | {_pct(cells['alt'])} | {cells['moved']} |"
        )
    lines += [
        "",
        f"## 5. Scorer recall on validation (n = {recall['n_runs']:,}, "
        f"{counts['val'][1]} with alternates)",
        "",
        "From the committed `step_scores` ranks of the frozen scorer, so the scorer is not re-run.",
        "Under the alternate rule a run counts as a hit if **either** accepted step is in the top "
        "k.",
        f"The validation split has {counts['val'][0]} runs and this table covers",
        f"{recall['n_runs']:,}: one run's label cannot be resolved to a step (DEC-053) and is",
        "excluded from every scorer metric in the paper for the same reason.",
        "",
        "| metric | single step | either step | runs moved |",
        "|---|---|---|---:|",
        f"| recall@1 | {_pct(recall['main@1'])} | {_pct(recall['alt@1'])} | {recall['moved@1']} |",
        f"| recall@3 | {_pct(recall['main@3'])} | {_pct(recall['alt@3'])} | {recall['moved@3']} |",
        "",
        "## 6. What this changes in the paper",
        "",
    ]
    changed = kw["changed"]
    if changed:
        lines += [
            "🔴 **A CONCLUSION CHANGES, SO NOTHING IN THE PAPER WAS EDITED.** Under the alternate",
            "rule the following no longer hold as they do under the main rule:",
            "",
            *[f"* **{name}**" for name in changed],
            "",
            "This is a decision for Rehman, not an edit: the main result is the single-step score,",
            "and a sensitivity analysis that moves a verdict has to be read before anything is",
            "written around it.",
        ]
    else:
        lines += [
            "**No conclusion changes.** Checked explicitly, both ways: non-inferiority against",
            "always-strong, the pre-specified criterion, beating the matched random control, the",
            "router scoring above always-strong, the difference interval excluding zero, and cost",
            "staying under half of always-strong. **All six hold under either rule.**",
            "",
            "**The out-of-domain half is untouched by construction:** `testA` carries no run with",
            "this field at all, so no number in the negative half of this paper can move for this",
            "reason, and neither can the third dataset's, which is a different benchmark again.",
            "",
            "**What it does change is a caveat.** The single-step convention understates the",
            "affected systems, and it understates the **cheap** arm more than the strong one,",
            "because the cheap model is the one that names the rewriter. A reader should know the",
            "in-domain gap between cheap and strong is measured under a convention the benchmark's",
            "own metadata does not fully endorse.",
        ]
    OUT.write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
