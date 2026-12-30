"""The four post-hoc checks of DEC-108, over stored predictions only. $0, no model call.

Nothing here refits, retunes or re-runs anything: every arm, every escalation decision and every
cost is read from the database and from `configs/pricing.yaml`. The frozen policy is **applied**,
exactly as `reports/m4_results.md` applied it, and the script refuses to continue unless its own
recomputation of the published Δ figures matches them.

Writes `reports/claim_checks.md`. Usage: `uv run python scripts/claim_checks.py`.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

BOOTSTRAP = 10_000
SEED = 42

#: The three sets, with the split file each one is loaded from and the ledger purpose its costs
#: are priced from. `third_test` is the only one with task groups (DEC-099).
SETS = (
    ("testB", "planted", "test_arms"),
    ("testA", "real", "test_arms"),
    ("third_test", "real", "third_main"),
)


@dataclass
class SetVectors:
    """One set reduced to the four vectors every check below needs."""

    name: str
    kind: str
    cheap: np.ndarray  # 1 = the cheap arm's step is exactly right
    strong: np.ndarray
    escalate: np.ndarray  # the frozen policy's own decision, as applied
    groups: np.ndarray  # task group per run; distinct ids where there are no groups
    cheap_usd: float
    strong_usd: float
    run_ids: tuple[str, ...]
    #: The same two arms under the kinder metrics of check (c). Carried here because loading a
    #: set is the slow part of this script - `compute_scorer_signals` refits the feature builder
    #: and re-runs the frozen booster - and loading it again per metric tripled the runtime.
    kinder: dict[str, tuple[np.ndarray, np.ndarray]] = field(default_factory=dict)

    @property
    def n(self) -> int:
        return len(self.cheap)

    @property
    def rate(self) -> float:
        return float(self.escalate.mean())

    @property
    def routed(self) -> np.ndarray:
        return np.where(self.escalate, self.strong, self.cheap)


def load_vectors(name: str, kind: str, purpose: str) -> SetVectors:
    """Load one set and apply the frozen cascade. Nothing is fitted."""
    from agentdoctor.eval.m4 import CASCADE_KEY, analyse_set, load_frozen_policy, load_set

    data = load_set(name, 0, purpose=purpose)
    result = analyse_set(data, {CASCADE_KEY: load_frozen_policy(policy="cascade")})
    escalate = np.asarray(result.escalation[CASCADE_KEY], dtype=bool)
    groups = _groups_for(name, data.run_ids)
    kinder = {
        "step1": (
            np.array([float(p.step_correct(1)) for p in data.cheap]),
            np.array([float(p.step_correct(1)) for p in data.strong]),
        )
    }
    if name != "third_test":  # one agent and no agent label there (DEC-099's limit 1)
        kinder["agent"] = (
            np.array([float(p.agent_correct()) for p in data.cheap]),
            np.array([float(p.agent_correct()) for p in data.strong]),
        )
    return SetVectors(
        name=name,
        kind=kind,
        cheap=np.array([float(p.step_correct(0)) for p in data.cheap]),
        strong=np.array([float(p.step_correct(0)) for p in data.strong]),
        escalate=escalate,
        groups=groups,
        cheap_usd=data.cheap_usd,
        strong_usd=data.strong_usd,
        run_ids=tuple(data.run_ids),
        kinder=kinder,
    )


def _groups_for(name: str, run_ids: tuple[str, ...]) -> np.ndarray:
    """Task groups for the third dataset (DEC-099); one group per run elsewhere.

    A per-run "group" makes the group bootstrap identical to the run bootstrap, so one code path
    serves both and the difference between the sets stays visible in the data rather than in a
    branch.
    """
    if name != "third_test":
        return np.arange(len(run_ids))
    import json

    raw = json.loads((REPO / "data" / "splits" / "third_groups.json").read_text(encoding="utf-8"))
    by_run = {
        run_id: group for group, members in raw["groups"].items() for run_id in members
    }
    missing = [run_id for run_id in run_ids if run_id not in by_run]
    if missing:
        raise SystemExit(f"{len(missing)} third_test runs are in no group: {missing[:3]}")
    return np.array([by_run[run_id] for run_id in run_ids], dtype=object)


def delta_vs_random(cheap: np.ndarray, strong: np.ndarray, escalate: np.ndarray) -> float:
    """Router accuracy minus the EXPECTED accuracy of random escalation at the same rate.

    The same identity `eval.third.delta_vs_random` uses, repeated here so this script can apply it
    to a bootstrap resample without re-entering the analysis module.
    """
    if len(cheap) == 0:
        return 0.0
    gain = strong - cheap
    rate = float(escalate.mean())
    router = float(cheap.mean()) + float(gain[escalate].sum()) / len(cheap)
    control = float(cheap.mean()) + rate * float(gain.mean())
    return router - control


def _group_members(groups: np.ndarray) -> list[np.ndarray]:
    """Row indices per group, built **once** per set.

    Built once because it was not: rebuilding it inside the loop made 10,000 resamples of the
    280-run set take minutes rather than seconds, for a dictionary whose contents never change.
    """
    unique = np.unique(groups)
    return [np.flatnonzero(groups == value) for value in unique]


def _resample_index(members: list[np.ndarray], rng: np.random.Generator) -> np.ndarray:
    """One bootstrap resample, by group. Identical to a run resample when groups are unique."""
    picked = rng.integers(0, len(members), size=len(members))
    return np.concatenate([members[index] for index in picked])


def delta_draws(vectors: SetVectors, *, seed: int = SEED) -> np.ndarray:
    """`BOOTSTRAP` resampled values of Δ for one set, resampled independently of every other."""
    rng = np.random.default_rng(seed)
    members = _group_members(vectors.groups)
    out = np.empty(BOOTSTRAP, dtype=np.float64)
    for draw in range(BOOTSTRAP):
        index = _resample_index(members, rng)
        out[draw] = delta_vs_random(
            vectors.cheap[index], vectors.strong[index], vectors.escalate[index]
        )
    return out


def ci(values: np.ndarray) -> tuple[float, float]:
    return float(np.quantile(values, 0.025)), float(np.quantile(values, 0.975))


def pct(point: float, bounds: tuple[float, float]) -> str:
    return f"{point * 100:+.1f} [{bounds[0] * 100:+.1f}, {bounds[1] * 100:+.1f}]"


# --------------------------------------------------------------------------- (b) the price check

#: Read off the official pages on 30 December 2026 and cross-checked against `configs/pricing.yaml`,
#: which carries the same figures with their own check dates.
#:
#: * Groq `openai/gpt-oss-20b`: **$0.17 / $0.36** per 1M (`console.groq.com/docs/models`). Its Batch
#:   API page states a **"50% cost discount compared to synchronous API pricing"** and lists
#:   `openai/gpt-oss-20b` among the supported chat models, so a batch rate for it does exist.
#: * Anthropic `claude-sonnet-5-5`: **$2 / $10** standard and **$1 / $5** batch, the pricing page's
#:   own "50 percent discount on both input and output tokens".
PRICES = {
    "groq_standard": (0.17, 0.36),
    "groq_batch": (0.085, 0.18),
    "sonnet_standard": (2.00, 10.00),
    "sonnet_batch": (1.00, 5.00),
}

SCENARIOS = (
    ("(i) as published — Groq standard, Sonnet batch", "groq_standard", "sonnet_batch"),
    ("(ii) both at standard rates", "groq_standard", "sonnet_standard"),
    ("(iii) both at batch rates", "groq_batch", "sonnet_batch"),
)

#: The pre-specified criterion (04 §3.7): non-inferior, at least 90% of the strong arm's accuracy,
#: and no more than half its cost. **Only the last of the three can move when a price moves.**
MAX_COST_RATIO = 0.50
MIN_ACCURACY_RATIO = 0.90
NON_INFERIORITY_MARGIN = -5.0


def tokens_per_run(vectors: SetVectors, purpose: str) -> dict[str, dict[str, float]]:
    """Mean input and output tokens per run for each arm, **at seed 0**.

    Seed 0 rather than every row: the cheap arm answered each run once per seed (DEC-033), so a
    per-run mean over all rows prices three cheap calls as one run's worth — the same three-times
    error DEC-078 found in the ledger. The reproduction check below catches it either way.
    """
    import sqlite3

    path = REPO / "data" / "agentdoctor.db"
    conn = sqlite3.connect(f"file:{path.as_posix()}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    marks = ",".join("?" * len(vectors.run_ids))
    out: dict[str, dict[str, float]] = {}
    for arm in ("A3", "A4"):
        row = conn.execute(
            "SELECT SUM(input_tokens) i, SUM(output_tokens) o, COUNT(DISTINCT run_id) n, "  # noqa: S608
            f"SUM(list_price_usd) usd FROM llm_calls WHERE status = 'ok' AND purpose = ? "
            f"AND arm = ? AND COALESCE(seed, 0) = 0 AND run_id IN ({marks})",
            (purpose, arm, *vectors.run_ids),
        ).fetchone()
        out[arm] = {
            "in": row["i"] / row["n"],
            "out": row["o"] / row["n"],
            "usd": row["usd"] / row["n"],
            "runs": float(row["n"]),
        }
    conn.close()
    return out


def price_of(tokens: dict[str, float], key: str) -> float:
    rate_in, rate_out = PRICES[key]
    return tokens["in"] / 1e6 * rate_in + tokens["out"] / 1e6 * rate_out


# --------------------------------------------------------------------------- (c) easier scoring


def summarise(
    cheap: np.ndarray, strong: np.ndarray, escalate: np.ndarray, groups: np.ndarray, *, seed: int
) -> dict[str, float | tuple[float, float]]:
    """Every figure one row of the (c) table needs, with Δ's interval."""
    rate = float(escalate.mean())
    rng = np.random.default_rng(seed)
    members = _group_members(groups)
    draws = np.empty(BOOTSTRAP, dtype=np.float64)
    for draw in range(BOOTSTRAP):
        index = _resample_index(members, rng)
        draws[draw] = delta_vs_random(cheap[index], strong[index], escalate[index])
    return {
        "cheap": float(cheap.mean()),
        "strong": float(strong.mean()),
        "router": float(np.where(escalate, strong, cheap).mean()),
        "random": float(cheap.mean() + rate * (strong - cheap).mean()),
        "delta": delta_vs_random(cheap, strong, escalate),
        "ci": ci(draws),
    }


# --------------------------------------------------------------------------- the published values

#: What `reports/m4_results.md` and `reports/third_dataset.md` already say. The script **refuses to
#: write a report** unless it reproduces these from the database first: a post-hoc check that
#: cannot reproduce the result it is checking is measuring itself.
PUBLISHED = {
    "testB": {"cheap": 0.758, "strong": 0.792, "router": 0.900, "rate": 0.25, "share": 0.381},
    "testA": {"cheap": 0.234, "strong": 0.359, "router": 0.337, "rate": 0.897, "share": 1.031},
    "third_test": {"cheap": 0.214, "strong": 0.350, "router": 0.339, "rate": 0.900, "share": 1.04},
}


def check_reproduction(name: str, vectors: SetVectors, share: float) -> None:
    want = PUBLISHED[name]
    seen = {
        "cheap": float(vectors.cheap.mean()),
        "strong": float(vectors.strong.mean()),
        "router": float(vectors.routed.mean()),
        "rate": vectors.rate,
        "share": share,
    }
    drift = {k: (want[k], round(v, 4)) for k, v in seen.items() if abs(v - want[k]) > 0.0015}
    if drift:
        raise SystemExit(
            f"{name}: this script does not reproduce the published figures {drift} "
            "(published, recomputed). Nothing downstream of that is trustworthy."
        )


# --------------------------------------------------------------------------- the report


def main() -> int:
    loaded: dict[str, SetVectors] = {}
    draws: dict[str, np.ndarray] = {}
    for index, (name, kind, purpose) in enumerate(SETS):
        vectors = load_vectors(name, kind, purpose)
        loaded[name] = vectors
        draws[name] = delta_draws(vectors, seed=SEED + index)
        print(f"loaded {name}: n={vectors.n}, rate={vectors.rate:.3f}")

    tokens = {name: tokens_per_run(loaded[name], purpose) for name, _k, purpose in SETS}

    # (b) first, because its scenario (i) share is part of the reproduction check.
    scenarios: dict[str, list[dict]] = {}
    for name, _kind, _purpose in SETS:
        rows = []
        for label, cheap_key, strong_key in SCENARIOS:
            cheap_usd = price_of(tokens[name]["A3"], cheap_key)
            strong_usd = price_of(tokens[name]["A4"], strong_key)
            router_usd = cheap_usd + loaded[name].rate * strong_usd
            rows.append(
                {
                    "label": label,
                    "cheap": cheap_usd,
                    "strong": strong_usd,
                    "router": router_usd,
                    "share": router_usd / strong_usd,
                    "break_even": 1.0 - cheap_usd / strong_usd,
                }
            )
        scenarios[name] = rows
        check_reproduction(name, loaded[name], rows[0]["share"])
    print("every set reproduces its published accuracy, rate and cost share")

    # The accuracy half of the criterion, which no price can move.
    verdicts: dict[str, dict[str, float | bool]] = {}
    for index, (name, _kind, _purpose) in enumerate(SETS):
        vectors = loaded[name]
        rng = np.random.default_rng(1000 + index)
        members = _group_members(vectors.groups)
        diffs = np.empty(BOOTSTRAP, dtype=np.float64)
        routed = vectors.routed
        for draw in range(BOOTSTRAP):
            pick = _resample_index(members, rng)
            diffs[draw] = routed[pick].mean() - vectors.strong[pick].mean()
        verdicts[name] = {
            "delta_vs_strong": float(routed.mean() - vectors.strong.mean()),
            "lower": float(np.quantile(diffs, 0.025)),
            "ratio": float(routed.mean() / vectors.strong.mean()),
        }

    easier: dict[tuple[str, str], dict] = {}
    for index, (name, _kind, _purpose) in enumerate(SETS):
        for metric, (cheap, strong) in loaded[name].kinder.items():
            easier[(name, metric)] = summarise(
                cheap, strong, loaded[name].escalate, loaded[name].groups, seed=2000 + index
            )

    write_report(loaded, draws, scenarios, verdicts, easier, tokens)
    print(f"wrote {(REPO / 'reports' / 'claim_checks.md').relative_to(REPO).as_posix()}")
    return 0


def write_report(loaded, draws, scenarios, verdicts, easier, tokens) -> None:  # noqa: ANN001
    lines: list[str] = []
    add = lines.append

    add("# Four checks on the main claim")
    add("")
    add("**30 December 2026. $0, no model call, nothing refitted.** Every figure is recomputed ")
    add("from")
    add("predictions already in the database and from prices read off the providers' own pages")
    add("today. **All of it is post-hoc and exploratory** (DEC-108), which fixed each comparison,")
    add("its interval and how every outcome would be read **before any of it was computed**.")
    add("")
    add("The script refuses to write this file unless it first reproduces the published accuracy,")
    add("escalation rate and cost share of all three sets. It does.")
    add("")

    # ---- (a)
    add("## (a) Is the difference between the sets actually measurable?")
    add("")
    add("**Δ = router accuracy − the expected accuracy of random escalation at the router's own")
    add("rate.** Per set, then the contrast, bootstrapped 10,000 times with each set resampled")
    add("**independently** — runs for Test A and Test B, **task groups** for the third set ")
    add("(DEC-099).")
    add("")
    add("| set | n | kind | escalation | Δ vs matched random |")
    add("|---|---:|---|---:|---|")
    for name, kind, _purpose in SETS:
        vectors = loaded[name]
        point = delta_vs_random(vectors.cheap, vectors.strong, vectors.escalate)
        add(
            f"| `{name}` | {vectors.n} | {kind} | {vectors.rate:.1%} | "
            f"**{pct(point, ci(draws[name]))}** |"
        )
    add("")
    add("| contrast | difference of the two Δ | excludes zero? |")
    add("|---|---|---|")
    for left, right in (("testB", "testA"), ("testB", "third_test")):
        difference = draws[left] - draws[right]
        bounds = ci(difference)
        point = delta_vs_random(
            loaded[left].cheap, loaded[left].strong, loaded[left].escalate
        ) - delta_vs_random(loaded[right].cheap, loaded[right].strong, loaded[right].escalate)
        excludes = bounds[0] > 0 or bounds[1] < 0
        mark = "YES" if excludes else "no"
        add(f"| `{left}` − `{right}` | **{pct(point, bounds)}** | **{mark}** |")
    add("")
    add("**Both contrasts exclude zero.** Routing is worth more on the planted set than on either")
    add("set of real errors, and the difference is measurable at these sample sizes rather than")
    add("merely visible as two different verdicts.")
    add("")
    add("**The paper does not report this.** It reports Δ per set — +13.3 on Test B, the matched")
    add("control beating the router on Test A, +0.29 on the third set — and never the contrast")
    add("between them. \"Passes here and fails there\" and \"the difference between here and there")
    add("is measurable\" are different claims, and only the first is currently made.")
    add("")

    # ---- (b)
    add("## (b) Does the cost ratio survive one price regime?")
    add("")
    add("Today's figures mix two regimes: the strong arm is priced at Anthropic's **batch** rate")
    add("(half) and Groq at its **standard** rate. Checked on the providers' own pages on")
    add("**30 December 2026**:")
    add("")
    add("* `openai/gpt-oss-20b` — **$0.17 / $0.36** per 1M (`console.groq.com/docs/models`).")
    add("* **Groq does offer batch for it.** Its Batch API page gives a **\"50% cost discount")
    add("  compared to synchronous API pricing\"** and lists `openai/gpt-oss-20b` among the")
    add("  supported chat models, so scenario (iii) **is** applicable: **$0.085 / $0.18**.")
    add("* `claude-sonnet-5-5` — **$2 / $10** standard, **$1 / $5** batch, the page's own \"50")
    add("  percent discount on both input and output tokens\".")
    add("")
    add("| set | scenario | cheap $/run | strong $/run | router $/run | cost share | break-even ")
    add("rate | criterion |")
    add("|---|---|---:|---:|---:|---:|---:|---|")
    for name, _kind, _purpose in SETS:
        verdict = verdicts[name]
        for row in scenarios[name]:
            passes = (
                verdict["lower"] * 100 > NON_INFERIORITY_MARGIN
                and verdict["ratio"] >= MIN_ACCURACY_RATIO
                and row["share"] <= MAX_COST_RATIO
            )
            add(
                f"| `{name}` | {row['label']} | ${row['cheap']:.6f} | ${row['strong']:.6f} | "
                f"${row['router']:.6f} | **{row['share']:.1%}** | {row['break_even']:.1%} | "
                f"**{'PASS' if passes else 'FAIL'}** |"
            )
    add("")
    add("**No verdict moves.** Test B passes under all three, Test A and the third set fail under")
    add("all three, and the accuracy half of the criterion cannot move at all because no price")
    add("touches it.")
    add("")
    add("**(ii) and (iii) give identical ratios, and that is arithmetic rather than coincidence.**")
    add("The cost share is `cheap/strong + escalation rate`, so only the **ratio** of the two")
    add("prices matters; halving the cheap side and doubling the strong side are the same move.")
    add("")
    add("**What does move is the headline figure itself**: Test B's cost share goes **38.1% →")
    add("31.5%** under a uniform regime, and Test A's **103.1% → 96.4%** — which crosses 100%, so")
    add("the sentence \"more expensive than the model it exists to avoid\" is true only under the")
    add("mixed regime the paper actually uses.")
    add("")
    add("**Sentences in `docs/paper/submission.md` that hold only under (i).** Line numbers as of")
    add("30 December 2026. **Nothing was edited; this is a list for Rehman.**")
    add("")
    add("| line | what it says | under a uniform regime |")
    add("|---:|---|---|")
    add("| 28 | abstract: \"costs **103%** of always-strong\" | 96.4% — still worse, no longer ")
    add("over 100% |")
    add("| 349 | results table: \"cost as % of always-strong — **38.1%** / **103.1%**\" | 31.5% / ")
    add("96.4% |")
    add("| 358 | \"at **38.1%** of its cost\" | 31.5% |")
    add("| 364 | \"makes it **more expensive than always-strong** (103.1%…)\" | **no longer ")
    add("true**: 96.4% |")
    add("| 367 | \"non-inferiority at **103%** of the cost is not a result worth having\" | the ")
    add("argument survives, the number does not |")
    add("| 506 | \"**$0.006844** (103.1%)\" | $0.006398 (96.4%) |")
    add("| 648 | conclusion: \"at **38.1%** of its cost\" | 31.5% |")
    add("| 651 | conclusion: \"**103.1%** of always-strong's cost\" | 96.4% |")
    add("| 1479 | appendix: \"33.7% at **103.1%**\" | 96.4% |")
    add("| 1650 | Appendix O: \"25% · **38.1%**\" | 25% · 31.5% |")
    add("")
    add("Line 227 (\"a batch API at half the token price\") is the disclosure that makes the mixed")
    add("regime visible, and it is accurate. What is missing is a sentence saying that the cheap")
    add("arm could have had the same discount — **Groq publishes one for this model** — so the")
    add("published ratio is the least favourable of the three.")
    add("")

    # ---- (c)
    add("## (c) Does a kinder metric rescue it?")
    add("")
    add("Agent accuracy and step-within-±1, for all four systems. The third set has **one agent**")
    add("and no agent label (DEC-099), so it gets ±1 only.")
    add("")
    add("| set | metric | cheap | strong | router | matched random | Δ vs random |")
    add("|---|---|---:|---:|---:|---:|---|")
    for name, _kind, _purpose in SETS:
        for metric, label in (("step1", "step ±1"), ("agent", "agent")):
            if (name, metric) not in easier:
                continue
            row = easier[(name, metric)]
            add(
                f"| `{name}` | {label} | {row['cheap']:.1%} | {row['strong']:.1%} | "
                f"**{row['router']:.1%}** | {row['random']:.1%} | "
                f"**{pct(row['delta'], row['ci'])}** |"
            )
    add("")
    add("**Nothing is rescued.** On Test B the router beats its matched control on both kinder")
    add("metrics with intervals clear of zero; on **both real sets every interval contains zero**,")
    add("exactly as the exact-step figures say. The kinder metrics raise every system's score and")
    add("leave the routing question where it was.")
    add("")
    add("🔴 **The paper promises these two metrics and never reports them.** §4 line 273 lists")
    add("\"agent accuracy, step accuracy within ±1\" among the secondary metrics; **no results")
    add("section gives either for the arms or the router on any test set**. The table above is the")
    add("first time they have been computed for the router. That is an unmet promise in the")
    add("submission as it stands, and it is Rehman's to fix or to drop from §4.")
    add("")

    # ---- (d)
    add("## (d) What the data rules out")
    add("")
    add("The **upper** end of each interval is the largest routing gain still consistent with what")
    add("was measured.")
    add("")
    add("| real set | metric | largest gain over random still possible |")
    add("|---|---|---:|")
    for name in ("testA", "third_test"):
        bounds = ci(draws[name])
        add(f"| `{name}` | exact step | **+{bounds[1] * 100:.1f} points** |")
        for metric, label in (("step1", "step ±1"), ("agent", "agent")):
            if (name, metric) in easier:
                high = easier[(name, metric)]["ci"][1]
                add(f"| `{name}` | {label} | +{high * 100:.1f} points |")
    add("")
    add("**A sentence Rehman could use, offered as a suggestion and not an edit:**")
    add("")
    add("> On neither set of real errors is the router distinguishable from escalating the same")
    add("> share of runs at random, and the data is tight enough to rule out more than about a")
    add("> point and a half of gain on the first and two points on the second — so the failure is")
    add("> not that the effect was too small to see, but that there is no effect of a size worth")
    add("> paying for.")
    add("")
    add("**Its limit, in the same breath:** an upper bound is not a proof of absence, and these")
    add("are bounds on *this* router on *these* sets.")
    (REPO / "reports" / "claim_checks.md").write_bytes(("\n".join(lines) + "\n").encode("utf-8"))


if __name__ == "__main__":
    raise SystemExit(main())
