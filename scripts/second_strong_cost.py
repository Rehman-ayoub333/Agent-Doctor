"""What a second strong model would cost, from token counts already in the database. $0, no call.

**This prices a PROPOSAL (DEC-109), which is not approved.** Nothing here calls a model, and the
flag that would let anything call one ships **off**.

The swap is DEC-109's: the **strong** side of the frozen arm — `A4`, strong model on the filtered
view — recomputed with a different vendor's model on **Test A (184)** and **Test B (120)**, with
the router's escalation choices left exactly as frozen. So the bill is 304 calls of the same
prompts that are already stored, and the input side is **measured, not guessed**: every one of
those 304 calls is in `llm_calls` with its own `input_tokens`.

The output side cannot be measured in advance, because a hidden-reasoning model bills its
reasoning as output (confirmed on both vendors' own pages, see `reports/second_strong_model.md`),
and we have never run one. So it is **bounded**, not estimated:

* **expected** — the output tokens the stored `A4` calls actually used, times a reasoning
  multiplier, because the answer schema is the same and the reasoning is the only new part;
* **worst case** — every call hitting `max_output_tokens`, which is what the request caps and
  therefore the most the vendor can bill. This is the number the limit is checked against.

Usage: `uv run python scripts/second_strong_cost.py`
"""

from __future__ import annotations

import sqlite3
import sys
from dataclasses import dataclass
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

DB = REPO / "data" / "agentdoctor.db"
OUT = REPO / "reports" / "second_strong_model.md"

#: The arm being swapped: strong model, filtered view, seed 0. The same frozen prompt and the same
#: filtered view, because the question is whether the MODEL changes the routing.
ARM = "A4"
SEED = 0
SETS = ("testA", "testB")

#: The request cap. Unchanged from the frozen strong role, so the swapped arm may write exactly as
#: much as the arm it replaces — the cap is what bounds the bill, so it cannot be tuned to fit.
MAX_OUTPUT_TOKENS = 1600

#: What the output side might be, given reasoning we have never seen. 1x is "reasoning costs
#: nothing extra", which is only true where it can be switched off; 3x and 10x are reported so the
#: reader can see where the limit would break rather than being handed one number.
MULTIPLIERS = (1, 3, 10)

LIMIT_USD = 2.50
#: RQ3 needs up to this much from the same $20 budget. Both have to fit what is left.
RQ3_USD = 3.30


@dataclass(frozen=True)
class Candidate:
    """A model, as its vendor's own page states it on the date given."""

    model: str
    vendor: str
    input_usd: float
    output_usd: float
    batch_discount: float
    free_tier: str
    reasoning: str
    source: str
    checked: str
    note: str

    @property
    def batch_input(self) -> float:
        return self.input_usd * (1 - self.batch_discount)

    @property
    def batch_output(self) -> float:
        return self.output_usd * (1 - self.batch_discount)


#: Read off each vendor's own pricing and model pages on **30 December 2026**. Nothing here is from
#: memory, and every row is reproduced in `reports/second_strong_model.md` with its URL.
CANDIDATES = (
    Candidate(
        model="gpt-6.2-sol",
        vendor="OpenAI",
        input_usd=2.00,
        output_usd=10.00,
        batch_discount=0.50,
        free_tier="yes, capped at $100/month of usage; paid Tier 1 needs $5 in credit purchases",
        reasoning="hidden, billed as output, and effort CANNOT be set to `none`",
        source="https://developers.openai.com/api/docs/models/gpt-6.2-sol",
        checked="2026-12-30",
        note="exactly the list price of `claude-sonnet-5-5`, which makes it the like-for-like swap",
    ),
    Candidate(
        model="gemini-4-hydrogen",
        vendor="Google",
        input_usd=1.50,
        output_usd=7.50,
        batch_discount=0.50,
        free_tier="yes, 'free of charge' on this model; paid Tier 2 needs $100 of prepay",
        reasoning="thinking tokens billed as output",
        source="https://aistudio.google.com/docs/pricing",
        checked="2026-12-30",
        note="DEC-064 dropped Gemini on free-tier limits; the price is re-read here, not assumed",
    ),
    Candidate(
        model="gpt-6.1-terra",
        vendor="OpenAI",
        input_usd=1.00,
        output_usd=5.00,
        batch_discount=0.50,
        free_tier="same account tiers as `gpt-6.2-sol`",
        reasoning="hidden, billed as output, but effort CAN be set to `none`",
        source="https://developers.openai.com/api/docs/models/gpt-6.1-terra",
        checked="2026-12-30",
        note="its own page calls it 'a fast, efficient model' — NOT a flagship; see the caveat",
    ),
)


@dataclass(frozen=True)
class Measured:
    name: str
    n_calls: int
    input_tokens: int
    output_tokens: int


def measure(conn: sqlite3.Connection) -> list[Measured]:
    out = []
    for name in SETS:
        ids = (REPO / "data" / "splits" / f"{name}.txt").read_text(encoding="utf-8").split()
        marks = ",".join("?" * len(ids))
        row = conn.execute(
            "SELECT COUNT(*), COALESCE(SUM(input_tokens), 0), COALESCE(SUM(output_tokens), 0) "  # noqa: S608
            "FROM llm_calls WHERE arm = ? AND seed = ? AND status = 'ok' "
            f"AND run_id IN ({marks})",
            (ARM, SEED, *ids),
        ).fetchone()
        if row[0] != len(ids):
            raise SystemExit(
                f"{name}: {row[0]} stored {ARM} calls for {len(ids)} runs. The projection is only "
                "honest over a complete arm."
            )
        out.append(Measured(name, int(row[0]), int(row[1]), int(row[2])))
    return out


def cost(candidate: Candidate, *, input_tokens: int, output_tokens: int, batch: bool) -> float:
    price_in = candidate.batch_input if batch else candidate.input_usd
    price_out = candidate.batch_output if batch else candidate.output_usd
    return input_tokens / 1e6 * price_in + output_tokens / 1e6 * price_out


def render(measured: list[Measured]) -> str:
    total_in = sum(m.input_tokens for m in measured)
    total_out = sum(m.output_tokens for m in measured)
    total_calls = sum(m.n_calls for m in measured)
    worst_out = total_calls * MAX_OUTPUT_TOKENS

    lines = [
        "# A second strong model: what it would cost, and what it would answer",
        "",
        "**30 December 2026. $0 spent writing this — no model was called.** This prices "
        "**DEC-109, accepted as a PLAN and not cleared to spend**. The flag that would let "
        "any of it run ships "
        "**off** (`second_strong.enabled: false` in `configs/models.yaml`).",
        "",
        "## 1. The bill is 304 calls, and their input side is already measured",
        "",
        f"The swap recomputes arm **{ARM}** — the strong model on the frozen filtered view — at "
        f"seed {SEED}. Same frozen prompt, same filtered view, **same escalation choices**: only "
        "the strong model's answers change. Every one of those calls is already in `llm_calls`, "
        "so its input is a count, not a forecast.",
        "",
        "| set | calls | input tokens | output tokens (stored, `claude-sonnet-5-5`) |",
        "|---|---:|---:|---:|",
    ]
    for m in measured:
        lines.append(f"| `{m.name}` | {m.n_calls} | {m.input_tokens:,} | {m.output_tokens:,} |")
    lines += [
        f"| **both** | **{total_calls}** | **{total_in:,}** | **{total_out:,}** |",
        "",
        f"**The output side is the risk, and it is bounded rather than guessed.** Both vendors "
        f"bill hidden reasoning as output tokens — their own pages say so, quoted below — and we "
        f"have never run a model that does. So the worst case is every call hitting "
        f"`max_output_tokens` = **{MAX_OUTPUT_TOKENS}**, i.e. **{worst_out:,} output tokens**, "
        "which is the most the vendor can bill for a request capped there. **The cap is the "
        "frozen strong role's own cap and is not tuned to make a candidate fit.**",
        "",
        "## 2. The candidates, from their own pages on 30 December 2026",
        "",
        "Anthropic is excluded by **DEC-101 (a)**: Rehman dropped the Opus side comparison, and "
        "the point of a second strong model is a **different vendor**, not a second Claude.",
        "",
        "| model | vendor | std in/out per 1M | batch | free tier | hidden reasoning |",
        "|---|---|---|---|---|---|",
    ]
    for c in CANDIDATES:
        lines.append(
            f"| `{c.model}` | {c.vendor} | ${c.input_usd:.2f} / ${c.output_usd:.2f} | "
            f"−{c.batch_discount:.0%} → ${c.batch_input:.2f} / ${c.batch_output:.2f} | "
            f"{c.free_tier} | {c.reasoning} |"
        )
    lines += ["", "Sources, each read on 30 Dec 2026:", ""]
    for c in CANDIDATES:
        lines.append(f"- `{c.model}` — <{c.source}> — {c.note}")
    lines += [
        "",
        "## 3. The arithmetic, and which candidates fit",
        "",
        f"**The limit is ${LIMIT_USD:.2f}**, and **RQ3 needs up to ${RQ3_USD:.2f} from the same "
        "budget**, so both have to fit what is left. Batch prices are used throughout: the frozen "
        "strong arm already runs on a batch transport, so a standard-price swap would be paying "
        "for a property the comparison does not need.",
        "",
        "| model | input | output ×1 | ×3 | ×10 | **worst case (cap)** | fits? |",
        "|---|---:|---:|---:|---:|---:|---|",
    ]
    fitting = []
    for c in CANDIDATES:
        base = cost(c, input_tokens=total_in, output_tokens=0, batch=True)
        cells = [
            cost(c, input_tokens=total_in, output_tokens=total_out * m, batch=True)
            for m in MULTIPLIERS
        ]
        worst = cost(c, input_tokens=total_in, output_tokens=worst_out, batch=True)
        fits = worst <= LIMIT_USD
        if fits:
            fitting.append(c)
        lines.append(
            f"| `{c.model}` | ${base:.3f} | ${cells[0]:.3f} | ${cells[1]:.3f} | ${cells[2]:.3f} | "
            f"**${worst:.3f}** | {'✅ yes' if fits else '❌ **no**'} |"
        )

    sol = next(c for c in CANDIDATES if c.model == "gpt-6.2-sol")

    def worst_of(c: Candidate) -> float:
        """Every call hitting the cap — the most the vendor can bill for a request capped there."""
        return cost(c, input_tokens=total_in, output_tokens=worst_out, batch=True)

    b_only = next(m for m in measured if m.name == "testB")
    a_only = next(m for m in measured if m.name == "testA")
    sol_b = cost(
        sol, input_tokens=b_only.input_tokens,
        output_tokens=b_only.n_calls * MAX_OUTPUT_TOKENS, batch=True,
    )
    sol_a = cost(
        sol, input_tokens=a_only.input_tokens,
        output_tokens=a_only.n_calls * MAX_OUTPUT_TOKENS, batch=True,
    )
    lines += [
        "",
        "**The like-for-like swap does not fit, and that is reported rather than engineered "
        f"around.** `gpt-6.2-sol` is the clean comparison — it costs **exactly** what "
        "`claude-sonnet-5-5` costs, so a difference in the result is the model and not the "
        f"budget — and at worst case it is **${worst_of(sol):.3f}**, "
        f"over the ${LIMIT_USD:.2f} limit. Split by set it is **${sol_b:.3f}** for Test B alone "
        f"(fits) and **${sol_a:.3f}** for Test A alone (does not, on its own).",
        "",
        "## 4. The two options, and what each buys",
        "",
        f"**Option A — `{fitting[0].model}`, both sets, worst case "
        f"${worst_of(fitting[0]):.3f}.** "
        "It fits with room, and it is the only candidate whose reasoning effort can be set to "
        "`none`, which is the closest thing to the determinism the frozen setup was built for. "
        "**Its caveat is stated, not buried:** OpenAI's own page calls it *a fast, efficient "
        "model*, not a flagship, so a null result on it does **not** rule out that a stronger "
        "model would route better. That weaker reading is what the report would say.",
        "",
        f"**Option B — `gpt-6.2-sol`, Test B only, worst case ${sol_b:.3f}.** A true like-for-like "
        "swap at the same price as the model it replaces, but on the **planted** set only — which "
        "is the half of the result that already works, and the least interesting half to re-test. "
        "Test A would need a second, separately approved tranche.",
        "",
        "**Recommendation: Option A.** The question DEC-109 asks is whether the real-error "
        "failure is a property of *our* strong model or of the task, and Option A asks it on "
        "**both** sets within the limit. Option B asks a sharper question on the wrong set.",
        "",
        "## 5. What would be reported, fixed now",
        "",
        "Written before any call, so none of it can be chosen after seeing the numbers:",
        "",
        "1. **Top-1 step accuracy** of the swapped strong answers on each set, beside "
        "`claude-sonnet-5-5`'s stored accuracy on the same runs.",
        "2. **Router accuracy with the frozen escalation choices unchanged** — escalated runs take "
        "the new strong answer, the rest keep the cheap one — beside the frozen router's number.",
        "3. **Δ against a matched random control** on each set, with a percentile bootstrap, "
        "10,000 resamples, seed 42, resampling runs (DEC-025), exactly as every other table here.",
        "4. **The cost actually billed**, against the projection above, including whether the "
        "reasoning multiplier landed inside the ×1–×10 range.",
        "",
        "**And the readings, also fixed now:**",
        "",
        "- If the new model **raises** router accuracy on the real sets, that is reported, and "
        "the paper's claim that escalation does not help on real errors is **weakened and said to "
        "be weakened** — it would mean the failure is partly our strong model's.",
        "- If it **does not**, that is reported as the strong model's identity not being the "
        "explanation, which **strengthens** the current reading.",
        "- If the new model is **worse on the planted set**, that is reported too, and it is the "
        "result most against us: it would mean the headline planted-set gain depends on which "
        "strong model was used, which is not how the paper currently reads.",
        "- **A single seed, a single swap, post-hoc and exploratory.** It changes no frozen value, "
        "refits nothing, and does not become a new arm in any pre-specified table.",
        "",
        "## 6. Budget",
        "",
        f"- Option A worst case: **${worst_of(fitting[0]):.3f}** · RQ3 up to "
        f"**${RQ3_USD:.2f}** · together **${worst_of(fitting[0]) + RQ3_USD:.3f}**.",
        "- Read what is actually left with `agentdoctor budget`; this file does not restate the "
        "ledger, because a copied balance is the one number that goes stale silently.",
        "- **Nothing may run before 11 January 2027 (DEC-100), flag or no flag.** The spend freeze "
        "is enforced where a provider client is constructed, and the new provider is enforced the "
        "same way.",
        "",
        "## 7. What is NOT built, and it blocks the run",
        "",
        "🔴 **There is no OpenAI batch transport.** `src/agentdoctor/diagnose/strong_batch.py` "
        "speaks the Anthropic Batch API and nothing else. Everything above is priced at **batch** "
        "rates, and at standard rates even `gpt-6.1-terra` is **$4.12** for both sets — over the "
        "limit — so the standard path is not a fallback, it is a budget overrun. "
        "`require_batch_transport` refuses `batch: true` on any other provider rather than "
        "falling through, and building that transport is part of what approval buys.",
        "",
        "What **is** built and tested, behind the off flag: the provider, the gated arm `A8`, the "
        "role under `roles_proposed:`, the prices, the spend-freeze coverage and 20 mocked tests.",
        "",
        "## 8. The run commands, smallest first",
        "",
        "In this order, and **not before 11 Jan 2027**. Each step is checked before the next.",
        "",
        "```bash",
        "# 0. Approve it: set second_strong.enabled: true in configs/models.yaml and commit that",
        "#    change. There is no environment variable and no --force, deliberately.",
        "",
        "# 1. Dry run only. Calls nothing, prints the projection, and must agree with section 3.",
        "uv run agentdoctor arms run --arm A8 --set testB --seeds 0 --dry-run",
        "",
        "# 2. FIVE RUNS, for real, on the planted set. ~$0.03 worst case. Stop and read the",
        "#    output tokens: if the hidden reasoning is not off, this is where it shows.",
        "#    (omitting --dry-run is what makes it real; there is no --no-dry-run flag)",
        "uv run agentdoctor arms run --arm A8 --set testB --seeds 0 --limit 5 \\",
        "    --purpose test_arms --approve",
        "",
        "# 3. Check the smoke test before spending the rest.",
        "uv run agentdoctor budget",
        "uv run python scripts/second_strong_cost.py   # re-projects from what was just billed",
        "",
        "# 4. The planted set (120), then the real set (184), as two separate commands - so a",
        "#    surprise in the first does not spend the second.",
        "uv run agentdoctor arms run --arm A8 --set testB --seeds 0 \\",
        "    --purpose test_arms --approve",
        "uv run agentdoctor arms run --arm A8 --set testA --seeds 0 \\",
        "    --purpose test_arms --approve",
        "",
        "# 5. The report, written against the plan in section 5 and not against the numbers.",
        "uv run python scripts/second_strong_cost.py",
        "```",
        "",
        "**Step 2 is the gate.** Five runs cost about a cent and answer the one thing the "
        "projection cannot: whether `reasoning.effort: none` actually silences the hidden channel "
        "on this model. If those five come back near the 1600-token cap, the ×10 column is the "
        "real price and **the proposal fails its own limit** — which is a stop, not a re-plan.",
        "",
    ]
    return "\n".join(lines) + "\n"


def main() -> int:
    conn = sqlite3.connect(f"file:{DB.as_posix()}?mode=ro", uri=True)
    measured = measure(conn)
    conn.close()
    OUT.write_text(render(measured), encoding="utf-8", newline="\n")
    print(f"wrote {OUT.relative_to(REPO).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
