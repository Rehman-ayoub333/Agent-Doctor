"""What M6 would cost at current list prices. **Projection only — it spends nothing.**

Reads `configs/pricing.yaml`, the same dated price list the ledger uses, so a projection cannot
quietly use a stale number. Every figure is tokens x list price, the convention of DEC-014.

03 §3.6 puts the whole of M6 at "about $3-5 on gpt-oss-20b/120b". This module replaces that
estimate with an itemised arithmetic one at the prices in force, and prices a **smaller option**
beside the full plan so the decision is a choice rather than a single number.

**Nothing here may be read as permission to run.** DEC-090 allows the build only; DEC-091 lists the
preconditions a real run needs, and a dry run against the remaining budget is one of them.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import date
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[3]
PRICING = REPO / "configs" / "pricing.yaml"

AGENT_MODEL = "openai/gpt-oss-20b"
INJECTOR_MODEL = "openai/gpt-oss-120b"

#: Measured from the app's own prompts on the test fixtures, rounded up to a round number so the
#: projection errs high. A real run replaces these with ledger figures.
TOKENS_PER_AGENT_CALL_IN = 1_200
TOKENS_PER_AGENT_CALL_OUT = 180
TOKENS_PER_INJECTOR_CALL_IN = 900
TOKENS_PER_INJECTOR_CALL_OUT = 220
TOKENS_PER_FIXER_CALL_IN = 1_500
TOKENS_PER_FIXER_CALL_OUT = 260

#: ⛔ **Fault 9, corrected 1 January 2027. This was the round number 5** — "1 planner + ~3
#: researcher + 1 verifier" — while the ledger has the answer: the 25 December trial made **1,173
#: calls over 200 runs**, so a run is **5.865** calls. Five understates every agent line by 17%,
#: and it understated them in the direction that made the plan look affordable.
CALLS_PER_RUN = 1173 / 200

#: **Measured, not assumed** (`scripts/rq3_failure_scan.py`, 29 Dec 2026): of the 1,173 stored
#: ResearchDesk calls made on 25 December at temperature 0.7, **200 were refused** by the provider
#: — 17.05% per call.
MEASURED_REFUSAL_RATE = 200 / 1173

#: ⛔ **AUDITED 31 December 2026 (DEC-107 as accepted), and this is the correction.** PROPOSED
#: DEC-107 was written on the belief that "a 400 is deliberately not retryable in the shared
#: client, so today a single refusal ends the turn". **That is false.** Every one of the **818**
#: refused `researchdesk` 400s in the ledger carries a `failed_generation` field, so
#: `ProviderError.is_schema_failure` is true for all of them and `client._call_with_retries_inner`
#: already grants each one **a repair retry** (`MAX_JSON_REPAIRS = 1`, DEC-034). The attempt budget
#: in force today is therefore **two**, not one.
EXISTING_ATTEMPTS = 2

#: The **conditional** refusal rate of a re-asked turn, derived from the trial rather than assumed.
#: The trial lost **6 of 200 runs** to a refusal the harness never recovered from, and refused
#: calls = rescued + 2 x lost, so 188 of 194 refused turns were rescued by the existing retry and
#: 6 were not: **3.09%**. An independence model would use 17.05% here and predicts 15.9% of runs
#: lost at two attempts, against the **3.0% actually measured** — so independence is not just an
#: assumption, it is one the data rejects.
MEASURED_SECOND_ATTEMPT_REFUSAL_RATE = 6 / 194

#: Agent calls per run, from the same trial: 1,173 calls over 200 runs. Used to turn a per-turn
#: loss rate into a per-run one, which is the figure DEC-091 cares about (it drops whole pairs) —
#: and, since 1 Jan 2027, it **is** `CALLS_PER_RUN`. They were two different numbers, 5.865 here
#: and a round 5 in the projection, which is fault 9.
MEASURED_CALLS_PER_RUN = CALLS_PER_RUN

#: **DEC-107 as accepted: three attempts in total**, which is **one more than today's two**. At the
#: measured conditional that leaves 0.10% of runs lost, inside the 1% ceiling the decision asks
#: for; two attempts leave 3.05%. A fourth attempt would be needed only under the independence
#: model the data rejects, and the run reports its real attempt counts either way.
REASK_ATTEMPTS = 3

#: The ceiling DEC-107 is sized against: at most this share of runs may be lost to a refusal.
MAX_LOST_RUN_SHARE = 0.01


def _attempt_refusal(attempt: int, rate: float, conditional: float | None) -> float:
    """Probability that attempt `n` (1-based) is refused, given every earlier one was."""
    if attempt <= 1:
        return rate
    return rate if conditional is None else conditional


def lost_turn_rate(
    attempts: int = REASK_ATTEMPTS,
    *,
    rate: float = MEASURED_REFUSAL_RATE,
    conditional: float | None = MEASURED_SECOND_ATTEMPT_REFUSAL_RATE,
) -> float:
    """Share of turns still refused after the last attempt.

    `conditional=None` is the independence model (`p ** attempts`), kept so the pessimistic case
    can be quoted beside the measured one rather than argued about.
    """
    out = 1.0
    for attempt in range(1, max(1, attempts) + 1):
        out *= _attempt_refusal(attempt, rate, conditional)
    return out


def lost_run_rate(
    attempts: int = REASK_ATTEMPTS,
    *,
    rate: float = MEASURED_REFUSAL_RATE,
    conditional: float | None = MEASURED_SECOND_ATTEMPT_REFUSAL_RATE,
    calls_per_run: float = MEASURED_CALLS_PER_RUN,
) -> float:
    """Share of **runs** lost, since one refused turn ends the run (DEC-091 drops the pair)."""
    return 1.0 - (1.0 - lost_turn_rate(attempts, rate=rate, conditional=conditional)) ** (
        calls_per_run
    )


def smallest_attempts_for(
    ceiling: float = MAX_LOST_RUN_SHARE,
    *,
    rate: float = MEASURED_REFUSAL_RATE,
    conditional: float | None = MEASURED_SECOND_ATTEMPT_REFUSAL_RATE,
    limit: int = 10,
) -> int:
    """The fewest total attempts that bring lost runs to `ceiling` or less."""
    for attempts in range(1, limit + 1):
        if lost_run_rate(attempts, rate=rate, conditional=conditional) <= ceiling:
            return attempts
    return limit


def retry_factor(
    rate: float = MEASURED_REFUSAL_RATE,
    attempts: int = REASK_ATTEMPTS,
    *,
    conditional: float | None = MEASURED_SECOND_ATTEMPT_REFUSAL_RATE,
) -> float:
    """Expected **attempts** per turn — what the provider's quota is charged, not the bill."""
    out = 1.0
    reached = 1.0
    for attempt in range(1, max(1, attempts)):
        reached *= _attempt_refusal(attempt, rate, conditional)
        out += reached
    return out


def paid_call_factor(
    rate: float = MEASURED_REFUSAL_RATE,
    attempts: int = REASK_ATTEMPTS,
    *,
    conditional: float | None = MEASURED_SECOND_ATTEMPT_REFUSAL_RATE,
) -> float:
    """Expected **paid** calls per turn, which is what the dollar projection should multiply by.

    ⛔ **A refused call is free, and this is measured rather than hoped:** all **913** refused
    `researchdesk` rows in the ledger carry `input_tokens = 0`, `output_tokens = 0`,
    `list_price_usd = 0` and `billed_usd = 0`, because the provider returns no usage block with a
    400. So a turn costs money only on the attempt that **succeeds** — which makes the factor
    *below* 1.0, not above it, since a turn refused on every attempt costs nothing at all.

    ⚠️ **The generation did happen** (the 400 carries `failed_generation`), so a provider that
    started reporting usage for it would change this figure. What a re-ask really costs is
    **quota**: the pacer reserves input + output tokens for every attempt, refused or not, and on
    a free tier with a 200,000-token daily limit that is the binding cost. `retry_factor` is the
    figure for quota; this one is the figure for dollars.
    """
    out = 0.0
    reached = 1.0
    for attempt in range(1, max(1, attempts) + 1):
        refused = _attempt_refusal(attempt, rate, conditional)
        out += reached * (1.0 - refused)
        reached *= refused
    return out


def still_refused(rate: float = MEASURED_REFUSAL_RATE, attempts: int = REASK_ATTEMPTS) -> float:
    """Share of turns still refused after the last attempt, under the independence model.

    Kept for the pessimistic quotation only; `lost_turn_rate` is the measured one.
    """
    return lost_turn_rate(attempts, rate=rate, conditional=None)


def list_price(model: str, *, on: date | None = None) -> tuple[float, float]:
    """(input, output) USD per 1M tokens in force on `on`. Raises if the model is not priced."""
    data = yaml.safe_load(PRICING.read_text(encoding="utf-8")) or {}
    entry = (data.get("models") or {}).get(model)
    if not entry:
        raise KeyError(f"{model!r} is not in {PRICING.name}; a projection must not invent a price")
    when = on or date.today()
    applicable = [
        price
        for price in entry["prices"]
        if date.fromisoformat(str(price["effective_from"])) <= when
    ]
    if not applicable:
        raise KeyError(f"{model!r} has no price effective on {when}")
    newest = max(applicable, key=lambda p: date.fromisoformat(str(p["effective_from"])))
    return float(newest["input"]), float(newest["output"])


def _usd(model: str, calls: int, tokens_in: int, tokens_out: int, on: date | None = None) -> float:
    price_in, price_out = list_price(model, on=on)
    return calls * (tokens_in * price_in + tokens_out * price_out) / 1_000_000


@dataclass(frozen=True)
class Line:
    stage: str
    model: str
    calls: int
    usd: float


@dataclass(frozen=True)
class Plan:
    """One costed plan. `name` distinguishes the full plan from the smaller option."""

    name: str
    lines: tuple[Line, ...]
    note: str

    @property
    def total_usd(self) -> float:
        return sum(line.usd for line in self.lines)

    @property
    def total_calls(self) -> int:
        return sum(line.calls for line in self.lines)


def build_plan(
    *,
    name: str,
    seed_questions: int,
    stability_runs: int,
    kept_per_fault: int,
    fault_types: int,
    attribution_cap: int,
    rq3_traces: int,
    on: date | None = None,
    note: str = "",
    retries: float = 1.0,
) -> Plan:
    """Itemise one plan. Arithmetic only; every count is an argument, nothing is hidden.

    `retries` scales the **agent-call** lines only — the turns that were actually refused — and
    never the injector or the Fixer, which make one call each and were not part of that
    measurement.

    ⛔ **Which factor to pass depends on what is being counted.** For **dollars** it is
    `paid_call_factor`, which is just **under** 1.0: a refused call is billed nothing (all 913
    refused rows in the ledger carry zero tokens and $0.00), so a turn costs money only on the
    attempt that succeeds, and a turn refused on every attempt costs nothing at all. For provider
    **quota** it is `retry_factor`, which is above 1.0, because the pacer reserves tokens for every
    attempt. `1.0` is the plan as originally published, which assumed one paid call per turn.
    """
    agent_calls = lambda n: math.ceil(n * retries)  # noqa: E731 - one expression, used six times
    injections_attempted = kept_per_fault * fault_types * 2  # ~50% kept (03 §3.4 step 5)
    #: ⛔ **Fault 9/2.** Every attempted injection now runs an **admissibility replay** — the gate
    #: that decides whether the fault broke the run — and a replay makes live calls from the
    #: injected step onward. It was not priced at all, because it was not being done.
    replay_calls = agent_calls(injections_attempted * CALLS_PER_RUN)
    lines = (
        Line(
            "seed sampling: clean runs for stability",
            AGENT_MODEL,
            agent_calls(seed_questions * stability_runs * CALLS_PER_RUN),
            _usd(
                AGENT_MODEL,
                agent_calls(seed_questions * stability_runs * CALLS_PER_RUN),
                TOKENS_PER_AGENT_CALL_IN,
                TOKENS_PER_AGENT_CALL_OUT,
                on,
            ),
        ),
        Line(
            "injection: rewriting one step",
            INJECTOR_MODEL,
            injections_attempted,
            _usd(
                INJECTOR_MODEL,
                injections_attempted,
                TOKENS_PER_INJECTOR_CALL_IN,
                TOKENS_PER_INJECTOR_CALL_OUT,
                on,
            ),
        ),
        Line(
            "injection: the admissibility replay that decides whether the fault broke the run",
            AGENT_MODEL,
            replay_calls,
            _usd(
                AGENT_MODEL,
                replay_calls,
                TOKENS_PER_AGENT_CALL_IN,
                TOKENS_PER_AGENT_CALL_OUT,
                on,
            ),
        ),
        Line(
            "attribution: diagnosing the kept traces",
            AGENT_MODEL,
            agent_calls(attribution_cap),
            _usd(
                AGENT_MODEL,
                agent_calls(attribution_cap),
                TOKENS_PER_AGENT_CALL_IN * 3,
                TOKENS_PER_AGENT_CALL_OUT,
                on,
            ),
        ),
        Line(
            "RQ3: one Fixer patch per trace",
            AGENT_MODEL,
            rq3_traces,
            _usd(
                AGENT_MODEL,
                rq3_traces,
                TOKENS_PER_FIXER_CALL_IN,
                TOKENS_PER_FIXER_CALL_OUT,
                on,
            ),
        ),
        Line(
            "RQ3: 3 fix runs + 3 control runs + 2 regression runs",
            AGENT_MODEL,
            agent_calls(rq3_traces * 8 * CALLS_PER_RUN),
            _usd(
                AGENT_MODEL,
                agent_calls(rq3_traces * 8 * CALLS_PER_RUN),
                TOKENS_PER_AGENT_CALL_IN,
                TOKENS_PER_AGENT_CALL_OUT,
                on,
            ),
        ),
    )
    return Plan(name=name, lines=lines, note=note)


def _suffix(retries: float) -> str:
    """Name the allowance in the plan's own title, including when it makes the total go down."""
    if retries == 1.0:
        return ""
    return f", with DEC-107's third attempt (x{retries:.4f} paid calls per turn)"


def full_plan(on: date | None = None, *, retries: float = 1.0) -> Plan:
    """03 §3.2 and §3.6 as written: 300 seeds x 3, 25 kept per fault, 150 diagnosed, 100 RQ3."""
    suffix = _suffix(retries)
    return build_plan(
        name=f"full plan (03 §3.2, §3.6 as written){suffix}",
        seed_questions=300,
        stability_runs=3,
        kept_per_fault=25,
        fault_types=7,
        attribution_cap=150,
        rq3_traces=100,
        on=on,
        retries=retries,
        note=(
            "Every count is the spec's own. The replayed prefix of each RQ3 run is re-read from "
            "cache and costs nothing, so only the live continuation is priced."
        ),
    )


def smaller_plan(on: date | None = None, *, retries: float = 1.0) -> Plan:
    """A reduced option: fewer seeds, 15 kept per fault, 60 diagnosed, 40 for RQ3.

    **What it costs in evidence, stated plainly:** 15 traces per fault type is below 03 §3.6's
    target of 25 and would make a per-fault-type T8 row an illustration rather than a result; 40
    traces makes the pooled RQ3 interval roughly 1.6x wider than 100 would. It is a real option,
    not a free one.
    """
    suffix = _suffix(retries)
    return build_plan(
        name=f"smaller option (reduced seeds and traces){suffix}",
        seed_questions=120,
        stability_runs=3,
        kept_per_fault=15,
        fault_types=7,
        attribution_cap=60,
        rq3_traces=40,
        on=on,
        retries=retries,
        note=(
            "Below 03 §3.6's >= 25 per fault type, so per-fault rows become illustrative and the "
            "pooled interval widens by roughly 1.6x. Choose it for budget, not for speed."
        ),
    )


#: DEC-091's own power calculation, as `reports/rq3_readiness.md` §4 tabulates it: the smallest
#: paired difference a plan can detect at 80% power with the lower bound above 0, as a function of
#: the discordant-pair rate. The middle column (psi = 0.3) is quoted, because psi has never been
#: measured — RQ3 has never run — and the middle of the three is the honest default.
#:
#: The table is for n = 100 and n = 40; between and below them the floor scales as 1/sqrt(n), which
#: is what `mde_points` uses. ⚠️ **It is an extrapolation of a pre-registered table, not a new
#: calculation**, and it is labelled so wherever it is printed.
MDE_AT_100_TRACES_PSI_030 = 14.8


@dataclass(frozen=True)
class FittedPlan:
    """The largest balanced plan that fits a budget, with what it can still detect."""

    plan: Plan
    kept_per_fault: int
    rq3_traces: int
    mde_points: float

    @property
    def total_usd(self) -> float:
        return self.plan.total_usd


def mde_points(rq3_traces: int) -> float:
    """The smallest detectable paired difference at `rq3_traces`, scaled from DEC-091's table."""
    if rq3_traces <= 0:
        return float("inf")
    return MDE_AT_100_TRACES_PSI_030 * math.sqrt(100 / rq3_traces)


def largest_plan_that_fits(
    budget_usd: float,
    *,
    on: date | None = None,
    retries: float | None = None,
    fault_types: int = 6,
) -> FittedPlan:
    """The biggest **balanced** plan inside `budget_usd`. **The cap is never raised to fit a plan.**

    ⛔ **Fault 9.** Re-priced with the measured 5.865 calls per run and with injection's
    admissibility replay, 03 §3.2's full plan no longer fits the $3.30 day. The response fixed in
    advance is to shrink the plan and say what it can still detect — not to raise the cap, which
    would be choosing the answer.

    "Balanced" means the same `kept_per_fault` for every fault type, so table T8 keeps six rows:
    a plan that fits by dropping two fault types is a different experiment, not a smaller one.
    """
    factor = paid_call_factor() if retries is None else retries
    best: FittedPlan | None = None
    for kept in range(1, 26):
        #: 03 §3.6's own ratios, held: 150 diagnosed for 25 kept per type, 100 RQ3 traces for 150
        #: diagnosed. Scaling them together is what keeps the plan a smaller version of the same
        #: design rather than a different one.
        diagnosed = kept * fault_types
        traces = max(1, round(diagnosed * 100 / 150))
        candidate = build_plan(
            name=(
                f"largest balanced plan inside ${budget_usd:.2f} "
                f"({kept} per fault type, {traces} RQ3 traces)"
            ),
            seed_questions=max(traces * 3, 60),
            stability_runs=3,
            kept_per_fault=kept,
            fault_types=fault_types,
            attribution_cap=diagnosed,
            rq3_traces=traces,
            on=on,
            retries=factor,
            note=(
                "Scaled from 03 §3.6's own ratios, so every fault type keeps a T8 row. The "
                "smallest detectable effect is extrapolated from DEC-091's pre-registered power "
                "table at psi = 0.3, which has never been measured because RQ3 has never run."
            ),
        )
        if candidate.total_usd > budget_usd:
            break
        best = FittedPlan(
            plan=candidate,
            kept_per_fault=kept,
            rq3_traces=traces,
            mde_points=mde_points(traces),
        )
    if best is None:
        raise ValueError(
            f"not even one trace per fault type fits ${budget_usd:.2f}; the plan cannot shrink "
            "further and the budget is the thing that has to change"
        )
    return best


def render(plans: tuple[Plan, ...], *, budget_remaining: float | None = None) -> str:
    """A markdown projection. Prints prices and their source date, never a bare total."""
    price_in, price_out = list_price(AGENT_MODEL)
    inj_in, inj_out = list_price(INJECTOR_MODEL)
    lines = [
        "# M6 / ResearchDesk cost projection",
        "",
        "> **Projection only. Nothing was run and no API call was made ($0).** Generated by "
        "`agentdoctor researchdesk cost`, which reads `configs/pricing.yaml` — the same dated "
        "price list the ledger uses — so this cannot quote a stale price. Tokens x list price, "
        "the convention of DEC-014.",
        "",
        f"**Prices in force:** `{AGENT_MODEL}` ${price_in:.2f} / ${price_out:.2f} per 1M tokens "
        f"(in / out) · `{INJECTOR_MODEL}` ${inj_in:.2f} / ${inj_out:.2f}.",
        "",
        "**Per-call token estimates** (rounded up, so the projection errs high): agent call "
        f"{TOKENS_PER_AGENT_CALL_IN} in / {TOKENS_PER_AGENT_CALL_OUT} out; injector "
        f"{TOKENS_PER_INJECTOR_CALL_IN} / {TOKENS_PER_INJECTOR_CALL_OUT}; Fixer "
        f"{TOKENS_PER_FIXER_CALL_IN} / {TOKENS_PER_FIXER_CALL_OUT}. A replayed prefix is re-read "
        "from cache and is **not** priced, because it makes no call.",
        "",
    ]
    for plan in plans:
        lines += [
            f"## {plan.name}",
            "",
            "| stage | model | calls | USD |",
            "|---|---|---:|---:|",
        ]
        for line in plan.lines:
            lines.append(
                f"| {line.stage} | `{line.model}` | {line.calls:,} | ${line.usd:.4f} |"
            )
        lines += [
            f"| **total** | | **{plan.total_calls:,}** | **${plan.total_usd:.4f}** |",
            "",
            plan.note,
            "",
        ]
    if budget_remaining is not None:
        lines += [
            "## Against the remaining budget",
            "",
            f"Remaining under the $20 cap: **${budget_remaining:.4f}**.",
            "",
        ]
        for plan in plans:
            share = 100.0 * plan.total_usd / budget_remaining if budget_remaining else float("inf")
            fits = "fits" if plan.total_usd <= budget_remaining else "**DOES NOT FIT**"
            lines.append(
                f"* {plan.name}: ${plan.total_usd:.4f} = {share:.1f}% of what is left — {fits}."
            )
        lines.append("")
    lines += [
        "## The re-ask allowance, audited (DEC-107 as accepted, 31 December 2026)",
        "",
        "⛔ **DEC-107 as proposed was sized against a belief that turned out to be false.** "
        "It said a "
        "400 is not retryable in the shared client, so a single refusal ended the turn. **All 818 "
        "refused `researchdesk` 400s in the ledger carry a `failed_generation` field**, so "
        "`ProviderError.is_schema_failure` is true for every one and DEC-034's single repair retry "
        f"already fires: **the budget in force today is {EXISTING_ATTEMPTS} attempts, not one.**",
        "",
        "| budget (total attempts per turn) | runs lost to a refusal | paid calls per turn "
        "(dollars) | attempts made per turn (quota) |",
        "|---:|---:|---:|---:|",
    ]
    for attempts in (1, EXISTING_ATTEMPTS, REASK_ATTEMPTS, REASK_ATTEMPTS + 1):
        label = {
            1: f"{attempts} (as the plan above assumes)",
            EXISTING_ATTEMPTS: f"{attempts} **(in force today)**",
            REASK_ATTEMPTS: f"{attempts} **(DEC-107 as accepted)**",
        }.get(attempts, str(attempts))
        lines.append(
            f"| {label} | {lost_run_rate(attempts):.3%} | "
            f"{paid_call_factor(attempts=attempts):.4f} | "
            f"{retry_factor(attempts=attempts):.4f} |"
        )
    lines += [
        "",
        f"**The smallest total that brings runs lost to {MAX_LOST_RUN_SHARE:.0%} or less is "
        f"{smallest_attempts_for()}**, which is "
        f"{smallest_attempts_for() - EXISTING_ATTEMPTS} more than today's "
        f"{EXISTING_ATTEMPTS}. Measured rather than assumed: a *first* attempt is refused "
        f"{MEASURED_REFUSAL_RATE:.2%} of the time, a **re-asked** one only "
        f"{MEASURED_SECOND_ATTEMPT_REFUSAL_RATE:.2%} — the trial lost 6 of 200 runs with two "
        "attempts, and the independence model that DEC-107 used predicts 15.9%, so the data "
        "rejects it. Under that pessimistic model the answer would be "
        f"{smallest_attempts_for(conditional=None)} attempts, and the run reports its real attempt "
        "counts either way.",
        "",
        "⚠️ **What the extra attempt costs is quota, not money.** The dollar total above moves by "
        "less than a cent, because the provider sends no usage block with a 400. The pacer still "
        "reserves input plus output tokens for every attempt, and on a free tier with a "
        "200,000-token daily limit that is the binding cost.",
        "",
        "## What this does not authorise",
        "",
        "DEC-090 permits the **build** only. A real run additionally needs DEC-091's "
        "preconditions: the dev/test seed split committed, the Fixer confirmed blind to fault "
        "metadata by test, and this projection re-run against the budget at the time. **The "
        "numbers above are not a decision to spend.**",
        "",
    ]
    return "\n".join(lines) + "\n"
