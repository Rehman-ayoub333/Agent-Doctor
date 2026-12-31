"""How often does a "stable" seed task fail by luck, and what does that do to RQ3's regression rule?

**$0, no API call, no network.** Reads the stored ResearchDesk trial calls out of the ledger and
nothing else.

**The question this answers.** DEC-091's success rule says a positive result needs the lower bound
of the 95% CI on (fix − control) above 0 **and** "the regression count <= 1 of 2 clean seeds per
patch". `rq3.py` implemented the second half as `max(regressions) <= 1`, so **one** patch breaking
**both** of its clean tasks fails the whole study. A seed task is only *declared* stable — correct
on 3 of 3 clean runs (`seeds.RUNS_FOR_STABILITY`) — and a task that passes 3 of 3 can still fail a
later run by luck. If it can, then with 100 patches the old rule is a coin toss on the harness
rather than a test of the patches.

**How the flake rate is estimated, and the two things it rests on.** The 25 December trial ran
**40 questions x 5 runs at temperature 0.7**, and every call is in the ledger. Per run the final
`ANSWER:` line is recovered. **166 of the 200 runs produced one; 34 did not**, and the trial's own
reader split those 34 into **22 technical failures** (an agent turn never obtained, excluded
everywhere by DEC-091 §3) and **12 `NO-ANSWER` runs** (the app finished and answered nothing, which
is a failure and not an exclusion). ⚠️ **That split cannot be reproduced from the ledger**: the
report was regenerated on the same `run_id`s, so the last row of a run on that day is not
necessarily the last call of the run. Rather than guess it, the flake rate is computed **both
ways** — every answer-less run excluded, and every answer-less run counted as a failure — which
brackets the truth. The **lower** bound is the one the argument is made on, because a smaller flake
rate makes the old rule look better.

Correctness against the gold answer is not recoverable offline — the ledger stores no reference
answer — so **a run counts as passing when its answer agrees with the question's modal answer**.
⚠️ **That is the second assumption.** For a task that is *stable* it is exact by construction
(every run agrees, so mode and truth coincide); where it can err is a question whose majority
answer is wrong, which inflates the pass rate and so **understates** the flake rate — again in the
direction that favours the rule being replaced.

**The estimator.** Nonparametric and combinatorial, with no distributional assumption: over every
question and every 3-subset of its usable runs whose members agree — a task that *would have been
declared stable* on those three runs — count how many of that question's remaining runs disagree.
That is exactly "a task that looked stable on 3 runs fails the next one". The interval resamples
**questions**, since the subsets within a question are not independent.

Usage: `uv run python scripts/rq3_regression_rule.py [--json]`
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import itertools
import json
import math
import re
import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
DB = REPO / "data" / "agentdoctor.db"
PURPOSE = "researchdesk"

#: The trial of record (DEC-098, 25 Dec 2026): 40 questions x 5 runs at temperature 0.7. The
#: 24 December pilot used a different prompt and a different scoring rule and is not comparable.
TRIAL_DAY = "2026-12-25"

#: `seeds.RUNS_FOR_STABILITY` — a task is declared stable on this many agreeing clean runs.
RUNS_FOR_STABILITY = 3
#: DEC-091's regression arm: two clean seed tasks per patch.
CLEAN_TASKS_PER_PATCH = 2
#: DEC-091's full plan: 100 injected traces, so 100 patches.
PATCHES = 100
#: The new rule's ceiling — at most this share of patches may break BOTH clean tasks.
MAX_SHARE_BREAKING_BOTH = 0.05

BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 42

ANSWER = re.compile(r"^ANSWER:\s*(.+)", re.IGNORECASE | re.DOTALL)
#: Answer normalisation, deliberately crude: case, punctuation and article differences are not
#: flakiness. Anything stronger would start deciding correctness, which this script must not do.
ARTICLES = re.compile(r"\b(?:a|an|the)\b")


@dataclass(frozen=True)
class RunOutcome:
    question: str
    run_id: str
    #: `None` when the run produced no `ANSWER:` line at all.
    answer: str | None

    @property
    def answered(self) -> bool:
        return self.answer is not None


def normalise(text: str) -> str:
    first = text.strip().splitlines()[0] if text.strip() else ""
    flat = ARTICLES.sub(" ", first.lower())
    return " ".join(re.sub(r"[^a-z0-9 ]", " ", flat).split())


def load_trial(db: Path = DB) -> list[RunOutcome]:
    """One outcome per run id of the 25 December trial, read from the ledger."""
    conn = sqlite3.connect(db)
    conn.row_factory = sqlite3.Row
    rows = conn.execute(
        "SELECT run_id, call_id, created_at, status, response_json FROM llm_calls "
        "WHERE purpose = ? AND created_at LIKE ? ORDER BY created_at, call_id",
        (PURPOSE, f"{TRIAL_DAY}%"),
    ).fetchall()
    conn.close()

    answers: dict[str, str] = {}
    seen: set[str] = set()
    for row in rows:
        seen.add(row["run_id"])
        if row["status"] != "ok":
            continue
        found = ANSWER.match((row["response_json"] or "").strip())
        if found:
            # The last answer of the day wins: the regeneration pass only re-attempted calls the
            # provider had refused, so a later reply is the same run's final state.
            answers[row["run_id"]] = found.group(1)

    return [
        RunOutcome(
            question=run_id.rsplit("-", 1)[0],
            run_id=run_id,
            answer=normalise(answers[run_id]) if run_id in answers else None,
        )
        for run_id in sorted(seen)
    ]


def by_question(outcomes: list[RunOutcome], *, answerless: str) -> dict[str, list[str]]:
    """Usable answers per question.

    `answerless` is the policy for the 34 runs that produced no `ANSWER:` line, whose split into
    technical failures and `NO-ANSWER` app failures the ledger cannot reproduce:

    * `"exclude"` drops them, as DEC-091 §3 drops a technical failure — the **lower** bound on the
      flake rate, and the one the argument is made on;
    * `"fail"` keeps them as failures, as the trial counts a `NO-ANSWER` run — the **upper** bound.
    """
    assert answerless in {"exclude", "fail"}
    grouped: dict[str, list[str]] = collections.defaultdict(list)
    for outcome in outcomes:
        if outcome.answered:
            assert outcome.answer is not None
            grouped[outcome.question].append(outcome.answer)
        elif answerless == "fail":
            #: A sentinel that can never agree with an answer or form a stable triple.
            grouped[outcome.question].append("")
    return dict(grouped)


def flake_counts(answers: list[str]) -> tuple[int, int]:
    """`(disagreements, opportunities)` over every would-be-stable 3-subset of one question.

    For each 3-subset whose members all agree, every *other* usable run of the question is one
    opportunity for a task that looked stable to fail. A run that answered nothing (`""`) can never
    be part of a stable triple and always counts as a failure when it is the later run.
    """
    disagreements = opportunities = 0
    for triple in itertools.combinations(range(len(answers)), RUNS_FOR_STABILITY):
        picked = {answers[i] for i in triple}
        if len(picked) != 1 or "" in picked:
            continue
        stable_answer = picked.pop()
        for index, answer in enumerate(answers):
            if index in triple:
                continue
            opportunities += 1
            disagreements += int(answer != stable_answer)
    return disagreements, opportunities


def estimate(grouped: dict[str, list[str]]) -> dict[str, float]:
    """The flake rate with a question-level bootstrap interval."""
    per_question = {q: flake_counts(a) for q, a in grouped.items()}
    usable = [q for q, (_, opportunities) in per_question.items() if opportunities]
    total_bad = sum(per_question[q][0] for q in usable)
    total_all = sum(per_question[q][1] for q in usable)
    point = total_bad / total_all if total_all else float("nan")

    rng = np.random.default_rng(BOOTSTRAP_SEED)
    keys = list(usable)
    draws = rng.integers(0, len(keys), size=(BOOTSTRAP_RESAMPLES, len(keys)))
    rates = []
    for row in draws:
        bad = sum(per_question[keys[i]][0] for i in row)
        allo = sum(per_question[keys[i]][1] for i in row)
        if allo:
            rates.append(bad / allo)
    low, high = (float(np.quantile(rates, 0.025)), float(np.quantile(rates, 0.975)))
    return {
        "point": point,
        "low": low,
        "high": high,
        "questions_with_a_stable_triple": len(usable),
        "questions": len(grouped),
        "disagreements": total_bad,
        "opportunities": total_all,
    }


def lucky_failure(flake: float, patches: int = PATCHES) -> dict[str, float]:
    """The chance each rule fails a study in which no patch caused a single regression.

    `both` is the chance one patch's two clean tasks both fail by luck, under independence — which
    is the assumption this whole calculation rests on and is stated as one.
    """
    both = flake**CLEAN_TASKS_PER_PATCH
    old = 1.0 - (1.0 - both) ** patches
    ceiling = math.floor(MAX_SHARE_BREAKING_BOTH * patches)
    # P(Binomial(patches, both) > ceiling), computed exactly.
    tail = 1.0 - sum(
        math.comb(patches, k) * both**k * (1.0 - both) ** (patches - k)
        for k in range(ceiling + 1)
    )
    return {
        "flake": flake,
        "p_patch_breaks_both": both,
        "old_rule_any_patch": old,
        "new_rule_over_ceiling": max(tail, 0.0),
        "ceiling_patches": float(ceiling),
    }


def tolerable_flake(patches: int = PATCHES, alarm: float = 0.05) -> float:
    """The largest flake rate at which the NEW rule still false-alarms less than `alarm`.

    Worth printing because the new rule is not unconditionally safe either: it is a ceiling on a
    *count*, and a count scales with the flake rate. Above this figure the regression arm stops
    being a test of the patches on any rule, and the honest move is to say so rather than to raise
    the ceiling again.
    """
    low, high = 0.0, 1.0
    for _ in range(80):
        middle = (low + high) / 2
        if lucky_failure(middle, patches)["new_rule_over_ceiling"] < alarm:
            low = middle
        else:
            high = middle
    return low


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true", help="machine-readable output")
    args = parser.parse_args(argv)

    if not DB.exists():
        print(f"no ledger at {DB}", file=sys.stderr)
        return 2

    outcomes = load_trial()
    answered = sum(1 for o in outcomes if o.answered)
    flake = {
        policy: estimate(by_question(outcomes, answerless=policy))
        for policy in ("exclude", "fail")
    }
    rules = {
        f"{policy}:{bound}": lucky_failure(flake[policy][bound])
        for policy in ("exclude", "fail")
        for bound in ("point", "high")
    }

    payload = {
        "generated": dt.date.today().isoformat(),
        "trial": {
            "day": TRIAL_DAY,
            "runs": len(outcomes),
            "runs_with_an_answer": answered,
            "runs_without_one": len(outcomes) - answered,
            "questions": flake["exclude"]["questions"],
        },
        "flake": flake,
        "rules": rules,
        "tolerable_flake": tolerable_flake(),
        "assumptions": [
            "a run passes when its answer agrees with the question's modal answer; correctness "
            "against gold is not recoverable offline, and the proxy is exact on a stable task",
            "the 34 answer-less runs are handled both ways, since the trial's 22/12 split into "
            "technical failures and NO-ANSWER runs cannot be reproduced from the ledger",
            "the two clean tasks of a patch fail independently",
            "100 patches, two clean seed tasks each (DEC-091's full plan)",
        ],
    }
    if args.json:
        print(json.dumps(payload, indent=2))
        return 0

    print(
        f"trial {TRIAL_DAY}: {payload['trial']['runs']} runs over "
        f"{payload['trial']['questions']} questions, {answered} with an ANSWER line and "
        f"{payload['trial']['runs_without_one']} without"
    )
    for policy, row in flake.items():
        print(
            f"answer-less runs {policy!r}: a task declared stable on {RUNS_FOR_STABILITY} agreeing "
            f"runs fails a later run in {row['disagreements']} of {row['opportunities']} "
            f"opportunities over {row['questions_with_a_stable_triple']} questions = "
            f"{row['point']:.1%} [{row['low']:.1%}, {row['high']:.1%}]"
        )
    for name, row in rules.items():
        print(
            f"  {name:<14} flake {row['flake']:.1%} -> one patch breaks both by luck with "
            f"p = {row['p_patch_breaks_both']:.4f}; over {PATCHES} patches the OLD rule "
            f"(any patch) fails a clean study {row['old_rule_any_patch']:.1%} of the time, the "
            f"NEW rule (> {int(row['ceiling_patches'])} of {PATCHES}) "
            f"{row['new_rule_over_ceiling']:.2%}"
        )
    print(
        f"the NEW rule false-alarms under 5% of the time only while the flake rate stays below "
        f"{payload['tolerable_flake']:.1%}; above that the regression arm is not a test of the "
        "patches on any rule, and the plan says so rather than raising the ceiling again"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
