# A second strong model: what it would cost, and what it would answer

⛔ **UPDATED 31 December 2026 — DEC-109: Rehman accepted OPTION A** (`gpt-6.1-terra`, Test A and Test B, limit $2.50, worst case $2.058), **recorded as PLANNED and NOT cleared to spend.** The flag stays `second_strong.enabled: false`, `--arm A8` still refuses before pricing anything, and DEC-100 still refuses an OpenAI client until 11 January 2027. **The one thing §7 listed as not built is now built:** `src/agentdoctor/llm/openai_batch.py` speaks the OpenAI Batch API — JSONL upload, file-backed submission, polling, and **both** the output and the error file read so an item the API rejected becomes a ledger row rather than a silent gap — with **22 tests, every one against a fake client and none able to construct a real one**. `require_batch_transport` is now a list of the transports that exist rather than a special case for one vendor, and a provider without one is still refused. **Nothing below was recomputed**, because nothing below depends on the transport.

**30 December 2026. $0 spent writing this — no model was called.** This prices **PROPOSED DEC-109, which is not approved**. The flag that would let any of it run ships **off** (`second_strong.enabled: false` in `configs/models.yaml`).

## 1. The bill is 304 calls, and their input side is already measured

The swap recomputes arm **A4** — the strong model on the frozen filtered view — at seed 0. Same frozen prompt, same filtered view, **same escalation choices**: only the strong model's answers change. Every one of those calls is already in `llm_calls`, so its input is a count, not a forecast.

| set | calls | input tokens | output tokens (stored, `claude-sonnet-5-5`) |
|---|---:|---:|---:|
| `testA` | 184 | 1,078,559 | 28,536 |
| `testB` | 120 | 605,849 | 18,469 |
| **both** | **304** | **1,684,408** | **47,005** |

**The output side is the risk, and it is bounded rather than guessed.** Both vendors bill hidden reasoning as output tokens — their own pages say so, quoted below — and we have never run a model that does. So the worst case is every call hitting `max_output_tokens` = **1600**, i.e. **486,400 output tokens**, which is the most the vendor can bill for a request capped there. **The cap is the frozen strong role's own cap and is not tuned to make a candidate fit.**

## 2. The candidates, from their own pages on 30 December 2026

Anthropic is excluded by **DEC-101 (a)**: Rehman dropped the Opus side comparison, and the point of a second strong model is a **different vendor**, not a second Claude.

| model | vendor | std in/out per 1M | batch | free tier | hidden reasoning |
|---|---|---|---|---|---|
| `gpt-6.2-sol` | OpenAI | $2.00 / $10.00 | −50% → $1.00 / $5.00 | yes, capped at $100/month of usage; paid Tier 1 needs $5 in credit purchases | hidden, billed as output, and effort CANNOT be set to `none` |
| `gemini-4-hydrogen` | Google | $1.50 / $7.50 | −50% → $0.75 / $3.75 | yes, 'free of charge' on this model; paid Tier 2 needs $100 of prepay | thinking tokens billed as output |
| `gpt-6.1-terra` | OpenAI | $1.00 / $5.00 | −50% → $0.50 / $2.50 | same account tiers as `gpt-6.2-sol` | hidden, billed as output, but effort CAN be set to `none` |

Sources, each read on 30 Dec 2026:

- `gpt-6.2-sol` — <https://developers.openai.com/api/docs/models/gpt-6.2-sol> — exactly the list price of `claude-sonnet-5-5`, which makes it the like-for-like swap
- `gemini-4-hydrogen` — <https://aistudio.google.com/docs/pricing> — DEC-064 dropped Gemini on free-tier limits; the price is re-read here, not assumed
- `gpt-6.1-terra` — <https://developers.openai.com/api/docs/models/gpt-6.1-terra> — its own page calls it 'a fast, efficient model' — NOT a flagship; see the caveat

## 3. The arithmetic, and which candidates fit

**The limit is $2.50**, and **RQ3 needs up to $3.30 from the same budget**, so both have to fit what is left. Batch prices are used throughout: the frozen strong arm already runs on a batch transport, so a standard-price swap would be paying for a property the comparison does not need.

| model | input | output ×1 | ×3 | ×10 | **worst case (cap)** | fits? |
|---|---:|---:|---:|---:|---:|---|
| `gpt-6.2-sol` | $1.684 | $1.919 | $2.389 | $4.035 | **$4.116** | ❌ **no** |
| `gemini-4-hydrogen` | $1.263 | $1.440 | $1.792 | $3.026 | **$3.087** | ❌ **no** |
| `gpt-6.1-terra` | $0.842 | $0.960 | $1.195 | $2.017 | **$2.058** | ✅ yes |

**The like-for-like swap does not fit, and that is reported rather than engineered around.** `gpt-6.2-sol` is the clean comparison — it costs **exactly** what `claude-sonnet-5-5` costs, so a difference in the result is the model and not the budget — and at worst case it is **$4.116**, over the $2.50 limit. Split by set it is **$1.566** for Test B alone (fits) and **$2.551** for Test A alone (does not, on its own).

## 4. The two options, and what each buys

**Option A — `gpt-6.1-terra`, both sets, worst case $2.058.** It fits with room, and it is the only candidate whose reasoning effort can be set to `none`, which is the closest thing to the determinism the frozen setup was built for. **Its caveat is stated, not buried:** OpenAI's own page calls it *a fast, efficient model*, not a flagship, so a null result on it does **not** rule out that a stronger model would route better. That weaker reading is what the report would say.

**Option B — `gpt-6.2-sol`, Test B only, worst case $1.566.** A true like-for-like swap at the same price as the model it replaces, but on the **planted** set only — which is the half of the result that already works, and the least interesting half to re-test. Test A would need a second, separately approved tranche.

**Recommendation: Option A.** The question DEC-109 asks is whether the real-error failure is a property of *our* strong model or of the task, and Option A asks it on **both** sets within the limit. Option B asks a sharper question on the wrong set.

## 5. What would be reported, fixed now

Written before any call, so none of it can be chosen after seeing the numbers:

1. **Top-1 step accuracy** of the swapped strong answers on each set, beside `claude-sonnet-5-5`'s stored accuracy on the same runs.
2. **Router accuracy with the frozen escalation choices unchanged** — escalated runs take the new strong answer, the rest keep the cheap one — beside the frozen router's number.
3. **Δ against a matched random control** on each set, with a percentile bootstrap, 10,000 resamples, seed 42, resampling runs (DEC-025), exactly as every other table here.
4. **The cost actually billed**, against the projection above, including whether the reasoning multiplier landed inside the ×1–×10 range.

**And the readings, also fixed now:**

- If the new model **raises** router accuracy on the real sets, that is reported, and the paper's claim that escalation does not help on real errors is **weakened and said to be weakened** — it would mean the failure is partly our strong model's.
- If it **does not**, that is reported as the strong model's identity not being the explanation, which **strengthens** the current reading.
- If the new model is **worse on the planted set**, that is reported too, and it is the result most against us: it would mean the headline planted-set gain depends on which strong model was used, which is not how the paper currently reads.
- **A single seed, a single swap, post-hoc and exploratory.** It changes no frozen value, refits nothing, and does not become a new arm in any pre-specified table.

## 6. Budget

- Option A worst case: **$2.058** · RQ3 up to **$3.30** · together **$5.358**.
- Read what is actually left with `agentdoctor budget`; this file does not restate the ledger, because a copied balance is the one number that goes stale silently.
- **Nothing may run before 11 January 2027 (DEC-100), flag or no flag.** The spend freeze is enforced where a provider client is constructed, and the new provider is enforced the same way.

## 7. What is NOT built, and it blocks the run

✅ **BUILT 31 December 2026 — `src/agentdoctor/llm/openai_batch.py`.** This entry read *"there is no OpenAI batch transport"* until then, and that was the right refusal: everything above is priced at **batch** rates, at standard rates even `gpt-6.1-terra` is **$4.12** for both sets — over the limit — so the standard path was never a fallback, it was a budget overrun. The transport now exists, mirrors the Anthropic runner's contract (cache first, project and check the budget before submitting, one ledger row per item whatever happened to it, resume an already-submitted batch rather than pay twice), and differs only where the API does: a **JSONL file** is uploaded, the batch references it, and **both** `output_file_id` and `error_file_id` are downloaded. **22 tests, all against a fake client; one of them asserts no test in the file can build a real one**, and the spend freeze is pinned separately. `require_batch_transport` is now a list of built transports rather than a special case, so a *third* vendor would still be refused.

What **is** built and tested, behind the off flag: the provider, the gated arm `A8`, the role under `roles_proposed:`, the prices, the spend-freeze coverage and 20 mocked tests.

## 8. The run commands, smallest first

In this order, and **not before 11 Jan 2027**. Each step is checked before the next.

```bash
# 0. Approve it: set second_strong.enabled: true in configs/models.yaml and commit that
#    change. There is no environment variable and no --force, deliberately.

# 1. Dry run only. Calls nothing, prints the projection, and must agree with section 3.
uv run agentdoctor arms run --arm A8 --set testB --seeds 0 --dry-run

# 2. FIVE RUNS, for real, on the planted set. ~$0.03 worst case. Stop and read the
#    output tokens: if the hidden reasoning is not off, this is where it shows.
#    (omitting --dry-run is what makes it real; there is no --no-dry-run flag)
uv run agentdoctor arms run --arm A8 --set testB --seeds 0 --limit 5 \
    --purpose test_arms --approve

# 3. Check the smoke test before spending the rest.
uv run agentdoctor budget
uv run python scripts/second_strong_cost.py   # re-projects from what was just billed

# 4. The planted set (120), then the real set (184), as two separate commands - so a
#    surprise in the first does not spend the second.
uv run agentdoctor arms run --arm A8 --set testB --seeds 0 \
    --purpose test_arms --approve
uv run agentdoctor arms run --arm A8 --set testA --seeds 0 \
    --purpose test_arms --approve

# 5. The report, written against the plan in section 5 and not against the numbers.
uv run python scripts/second_strong_cost.py
```

**Step 2 is the gate.** Five runs cost about a cent and answer the one thing the projection cannot: whether `reasoning.effort: none` actually silences the hidden channel on this model. If those five come back near the 1600-token cap, the ×10 column is the real price and **the proposal fails its own limit** — which is a stop, not a re-plan.

