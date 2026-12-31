# RQ3 readiness — one page

**Updated 31 December 2026. $0, no API call, nothing run.** DEC-091's metric, primary test and
success rule are untouched; its **regression side-condition is replaced by DEC-112** (§2a).
Everything below is read from stored calls, from the config, or from the providers' own pages.

⛔ **Three corrections landed on 31 December, all of them against our own earlier numbers.**

1. **DEC-112 — the regression rule.** `rq3.py` failed the whole study if **one** patch broke both
   of its clean seed tasks. A "stable" task is only declared stable on 3 agreeing runs, and the
   stored trial calls say such a task fails a later run **10.8% [4.5, 20.0]** of the time — so
   **over 100 patches the old rule failed a perfectly clean study 69.0% of the time.** The new
   rule is a **5% ceiling on the share of patches breaking both**, which fires on a clean study
   **0.12%** of the time. §2a has the arithmetic.
2. **DEC-107 — the re-ask was already happening.** Every refused `researchdesk` 400 carries
   `failed_generation`, so DEC-034's repair retry already fires on all of them: **the budget in
   force today is two attempts, not one.** The accepted change is **one more**, and it costs
   **$0.00** rather than the $0.51 the proposal quoted. §2 has the audit.
3. **DEC-109 — Option A accepted as a plan**, and the **OpenAI batch transport is now built**
   (mocked, flag off). §5's "no command line" row is also cleared: §6 is now real commands.

## 1. Where the technical failures come from

`scripts/rq3_failure_scan.py`, over the stored `researchdesk` calls:

| | 24 Dec (first pilot, old prompt) | **25 Dec (trial, temperature 0.7)** |
|---|---:|---:|
| refused calls | 713 of 1,615 — **44.15%** | **200 of 1,173 — 17.05%** |
| `tool_use_failed` · `output_parse_failed` · other | 617 · 1 · 95 | **186 · 14 · 0** |
| the refused turn was the **Researcher** | 46 + 8 abandoned (7.6%) | **89 + 15 abandoned (52.0%)** |
| …the **Planner** | 337 + 1 (47.4%) | **64 + 12 (38.0%)** |
| …the **Verifier-Writer** | 99 + 5 (14.6%) | **14 (7.0%)** |
| unknown | 217 (30.4%) | 6 (3.0%) |

**The prompt rewrite worked, and the sampling undid part of it.** 24 December is the first pilot,
whose Researcher prompt invited native tool calls; rewriting it (and the Planner's) took the
per-call refusal rate from 44.15% to **17.05%**. What remains is spread across all three agents,
with the **Researcher the largest single source** — which is the agent with the most turns per run.

**The attribution is an estimate and is labelled as one.** The ledger stores no prompt, so a
refused turn is attributed by the next successful reply in the same pass, with passes separated on
a gap of more than 60 seconds because 25 December ran three passes into the same run ids. 3% could
not be attributed at all.

## 2. The re-ask, audited and re-sized (DEC-107, accepted with changes)

Groq's API reference (read 29 Dec 2026) states that **`tool_choice` defaults to `none` when no
tools are sent**, and that `none` means *"the model will not call any tool and instead generates a
message"*. We send no tools. **So the request is already the strictest the API offers, and the
refusal is a property of the sample.**

⛔ **The audit that changed the number.** The proposal was written on the belief that *"a 400 is
not retryable in `llm/client.py` by design, so today one refusal ends the turn"*. **All 818 refused
`researchdesk` 400s in the ledger carry a `failed_generation` field**, so
`ProviderError.is_schema_failure` is true for every one of them and **DEC-034's single repair retry
already fires**. Two attempts are already in force, and the trial's measured loss — **6 of 200 runs,
3.0%** — is what two attempts achieve, not what one does.

| budget (total attempts) | runs lost to a refusal | paid calls per turn | attempts per turn |
|---:|---:|---:|---:|
| 1 (what the published plan assumed) | 66.6% | 0.8295 | 1.0000 |
| **2 — in force today** | **3.05%** | 0.9947 | 1.1705 |
| **3 — DEC-107 as accepted** | **0.10%** | 0.9998 | 1.1758 |
| 4 | 0.003% | 1.0000 | 1.1759 |

**The smallest extra limit that brings lost runs to 1% or less is ONE more attempt, a total of
three.** The rates are measured, not assumed: a *first* attempt is refused **17.05%** of the time
and a **re-asked** one only **3.09%** (refused calls = rescued + 2 × lost, so 188 of 194 refused
turns were rescued and 6 were not). The independence model the proposal used predicts **15.9%** of
runs lost at two attempts against the **3.0% measured**, so the data rejects it; under that
pessimistic model the answer would be four attempts, and the run reports its real attempt counts
either way.

**Do refused calls cost anything? No — measured, not assumed.** All **913** refused `researchdesk`
rows carry `input_tokens = 0`, `output_tokens = 0`, `list_price_usd = 0` and `billed_usd = 0`,
because the provider returns no usage block with a 400. A turn therefore costs money only on the
attempt that **succeeds**, which makes the paid-call factor *below* 1.0. ⚠️ **The generation did
happen** (the 400 carries `failed_generation`), so a provider that started reporting usage for it
would change this. And what an extra attempt really costs is **quota**: the pacer reserves input +
output tokens for every attempt, refused or not — **9,800 → 11,446 attempts, +16.8%**, which on a
free tier is calendar time rather than money.

**So the corrected cost of DEC-107 is $0.00**, against the **$3.2823** the proposal quoted. The full
plan is **$2.7680** as published, **$2.7553** as the code actually behaves, and **$2.7680** with the
third attempt.

**The same limit applies in every arm** — fix, control and regression — because a budget that
differed between arms would bias the comparison DEC-091 pairs on.

### 2a. The regression rule, replaced (DEC-112)

DEC-091 said "the regression count <= 1 of 2 clean seeds per patch" and `rq3.py` read that as
`max(regressions) <= 1`: **one** patch breaking **both** of its clean tasks failed the whole study.
A seed task is only *declared* stable — correct on 3 of 3 clean runs — and
`scripts/rq3_regression_rule.py` estimates from the stored trial calls how often such a task fails
a later run by luck.

| answer-less runs treated as | flake rate (95% CI) | opportunities |
|---|---|---:|
| **excluded** (as DEC-091 §3 excludes a technical failure) — the generous reading | **10.8% [4.5, 20.0]** | 30 of 278 |
| **failures** (as the trial counts a `NO-ANSWER` run) — the harsh reading | **24.8% [15.9, 37.8]** | 82 of 330 |

The estimator is nonparametric: over every 3-subset of a question's usable runs whose members
agree — a task that *would have been declared stable* on those three — it counts how many of that
question's remaining runs disagree. The interval resamples **questions**, since subsets within a
question are not independent. Two assumptions, both pushing the estimate **down**, i.e. in the
direction that flatters the rule being replaced: a run passes when it agrees with its question's
**modal** answer (exact by construction on a stable task), and the 34 answer-less runs are bracketed
rather than split, because the trial's own 22/12 split cannot be reproduced from the ledger.

**The chance of a lucky failure, over 100 patches with 2 clean tasks each:**

| flake rate | one patch breaks both | **OLD rule** (any patch) | **NEW rule** (> 5 of 100) |
|---|---:|---:|---:|
| **10.8%** — the generous reading | 0.0116 | **69.0%** | **0.12%** |
| 20.0% — its upper bound | 0.0400 | 98.3% | 21.2% |
| 24.8% — the harsh reading | 0.0617 | 99.8% | 58.8% |
| 37.8% — its upper bound | 0.1427 | 100.0% | 99.7% |

**The old rule tested the harness.** The new one is a **5% ceiling on the share of patches breaking
both**, and **the main rule is untouched**: the lower bound of the 95% CI on (fix − control) above 0
on the pooled set is still what decides the verdict.

⚠️ **The new rule is not unconditionally safe either.** It is a ceiling on a *count*, which scales
with the flake rate, so above about **16.3%** it too false-alarms more than 5% of the time. **The
pre-committed response is to measure the flake rate on the day, report it beside the verdict, and
say the regression arm is uninformative above that — not to raise the ceiling again.**

### 2b. The two alternatives that were not chosen

| | what it is | why not |
|---|---|---|
| temperature 0.3 | halve the sampling that causes the refusal | the **pair rate** is what the whole design needs and is unmeasured at 0.3; at temperature 0 it collapsed to 1 question in 40. Named as the fallback if the measured attempt counts come in worse than §2 projects |
| a JSON-schema contract for the Researcher | a tool-shaped reply becomes a schema failure | **it already is one** — that is the audit above — and rewriting every prompt would force the measured 45% pair rate, the 97.8% evidence rate and every DEC-091 precondition to be re-established |

## 3. How a technical failure is counted, in each arm

Fixed here so it cannot favour an arm after the numbers exist. **A technical failure is never a
pass and never a fail.**

* **Fix and control arms.** DEC-091 pairs on the trace. If **either** arm cannot complete its three
  runs after the retry budget, **the pair is dropped** — dropping one side would bias McNemar
  towards whichever arm failed less often.
* **Regression arm.** A technical failure on a clean seed task is **not** a regression: a refusal is
  not a behaviour the patch caused. It is reported separately, and a trace whose two clean seed
  tasks cannot both complete is dropped from the regression count, with its trace id listed.
* **Every drop is reported with its arm and its reason**, and the success rule is evaluated on the
  traces that survive — which is why the drop count has to be small enough to quote.
* 🔁 **The sensitivity analysis, fixed now (DEC-107).** Every dropped pair is put back **as a fail
  in the arm that broke** — that arm scores 0 of 3, the arm that finished keeps what it measured —
  and T8 is recomputed. **If that flips the verdict, the result is reported as NOT ESTABLISHED**,
  never as a pass: a result that holds only when the runs the harness lost are excluded is a result
  about the harness. The main analysis is still the main analysis and is printed beside it
  (`rq3.sensitivity`, `rq3.reconciled_verdict`).

## 4. Cost at today's prices, with retries

`openai/gpt-oss-20b` $0.17 / $0.36 per 1M, `openai/gpt-oss-120b` $0.33 / $0.71, from
`configs/pricing.yaml`. Remaining under the $20 cap: **$8.1864**.

| plan | calls | USD | share of what is left | RQ3 traces | **per fault type** |
|---|---:|---:|---:|---:|---:|
| full, no re-ask | 9,800 | $2.7680 | 33.8% | 100 | ~14 |
| **full, with re-ask** | **11,668** | **$3.2823** | **40.1%** | 100 | ~14 |
| smaller, no re-ask | 4,130 | $1.1765 | 14.4% | 40 | ~6 |
| **smaller, with re-ask** | **4,906** | **$1.3900** | **17.0%** | 40 | ~6 |

**Smoke test: 5 clean runs = 30 calls = $0.0081**, inside the $0.05 limit.

**Smallest effect each plan could detect** — paired difference, 95% CI lower bound above 0, 80%
power, as a function of the discordant-pair rate ψ, which **has never been measured because RQ3 has
never run**:

| | ψ = 0.2 | ψ = 0.3 | ψ = 0.4 |
|---|---:|---:|---:|
| full, pooled (n = 100) | **12.1 pts** | **14.8** | **17.1** |
| smaller, pooled (n = 40) | 18.1 | 22.2 | 25.6 |
| full, per fault type (n ≈ 14) | 26.8 | 32.8 | 37.9 |
| smaller, per fault type (n ≈ 6) | 33.7 | 41.2 | 47.6 |

**Per-fault-type rows cannot detect anything a reader should act on, in either plan**, which is
what 03 §3.6's own "illustrative" wording already says. The pooled row of the full plan is the only
one with a usable floor.

## 5. DEC-091's preconditions, one by one

| precondition | state |
|---|---|
| the dev/test seed split exists and is **committed** | 🔴 **NOT READY.** `split_seeds` is deterministic given a salt, but it needs the *stable task list*, which only seed sampling produces — and seed sampling has not run. There is no split artefact in the repository |
| the Fixer is **confirmed blind to fault metadata by test** (DEC-027) | ✅ **READY.** `assert_blind` refuses nested fault metadata and an `'is_injected': True` string, and `propose_fix` calls it **before** the client — **7 blindness tests**, all passing |
| the full cost is **dry-run against the remaining budget** first | ✅ **READY today** (§4), and it must be re-run **on the day**, because the budget and the prices can both move |
| *(not DEC-091's, but binding)* no paid call before **11 Jan 2027** | 🔴 **IN FORCE.** DEC-100, enforced at every provider-client constructor; there is no environment variable |
| *(not DEC-091's, but material)* the harness loses runs to refusals | ✅ **ANSWERED.** DEC-107 accepted with changes: **two attempts already happen**, a third brings runs lost to **0.10%**, and it costs **$0.00** (§2). The flag ships **off** |
| *(not DEC-091's)* the regression side-condition is a test of the patches | ✅ **FIXED by DEC-112** (§2a). The old rule failed a clean study **69.0%** of the time at the measured flake rate |
| *(not DEC-091's, and until 31 Dec the largest gap)* the pipeline has **no command line** | ✅ **BUILT, mocked.** `agentdoctor researchdesk` now has `seeds`, `inject`, `diagnose`, `repair` and `analyse` beside `cost` and `pilot`; every paid step has `--dry-run` and `--limit-usd`, prints its projection and resumes without paying twice (§6) |

**RQ3 is ready to be run on 11 January, and nothing about it is a decision any more.** The one
precondition still outstanding is the dev/test seed split, which **cannot** exist until seed
sampling runs — and seed sampling now has a command.

## 6. The exact commands for 11 January, in order

✅ **All five steps have a command now** (31 Dec 2026). `agentdoctor researchdesk` has `seeds`,
`inject`, `diagnose`, `repair` and `analyse` beside `cost` and `pilot`. **Every paid step takes
`--dry-run` and `--limit-usd`, prints its projection whatever happens, and resumes from what is
already on disk** — one artefact per unit of work, so a killed run continues instead of paying
twice. `analyse` calls nothing at all.

⛔ **`diagnose` uses the CHEAP MODEL ONLY, so RQ3 does not test the router.** The command prints
that line, the stored record carries it, and `reports/rq3_results.md` opens with it. RQ3 asks
whether a *Fixer* repairs a trace; the escalation policy the rest of this project reports takes no
part in it, and no RQ3 number is evidence about it.

**None of these has been run.** Every one was exercised end to end on mocked answers
(`tests/test_rq3_cli.py`), and that test asserts **no provider client is constructed**.

```bash
# 0. Re-check the projection against the budget as it is on the day. Runs nothing, spends nothing.
uv run agentdoctor researchdesk cost

# 1. Smoke test: 5 questions, 1 run each, dev seeds, dry-run first. $0.0081 projected.
uv run agentdoctor researchdesk pilot --questions 5 --runs 1 --temperature 0.7 --dry
uv run agentdoctor researchdesk pilot --questions 5 --runs 1 --temperature 0.7 --limit-usd 0.05

# 2. Seed sampling: 300 questions x 3 clean runs, keep the stable tasks, write the split + hash.
uv run agentdoctor researchdesk seeds --dry-run
uv run agentdoctor researchdesk seeds --limit-usd 1.70

# 3. COMMIT THE SPLIT. DEC-091's first precondition is met here and nowhere earlier; step 4
#    refuses an untracked or a dirty file, and the split's own sha256 refuses an edited one.
git add data/splits/rq3_seeds.json && git commit -m "data: RQ3 dev/test seed split"

# 4. Injection: 25 kept per fault type, and 5 per type exported for a human to read.
uv run agentdoctor researchdesk inject --dry-run
uv run agentdoctor researchdesk inject --limit-usd 0.45
#    >>> STOP HERE and read data/exports/rq3_injection_check/. An injected step that does not read
#    >>> as a plausible mistake is a fault the whole of RQ3 would then be measuring.

# 5. Diagnosis: the cheap model names the failing step. 150 traces.
uv run agentdoctor researchdesk diagnose --dry-run
uv run agentdoctor researchdesk diagnose --limit-usd 0.10

# 6. Repair: 1 Fixer patch + 3 fix + 3 control + 2 regression runs per trace, 100 traces.
uv run agentdoctor researchdesk repair --dry-run
uv run agentdoctor researchdesk repair --limit-usd 1.00

# 7. The table and the verdict. Spends nothing and calls nothing.
uv run agentdoctor researchdesk analyse
```

### The cost limits, per step and for the day

| step | cap in code | what it buys | runs nothing if |
|---|---:|---|---|
| `seeds` | **$1.70** | 300 questions x 3 clean runs | the projection is over the cap or over `--limit-usd` |
| `inject` | **$0.45** | ~350 injector calls for 150 kept traces | the split is missing, untracked or dirty |
| `diagnose` | **$0.10** | 150 cheap-model diagnoses | — |
| `repair` | **$1.00** | 100 patches + 800 arm runs | — |
| `analyse` | **$0.00** | T8, the verdict, the drops, the sensitivity | it never calls anything |
| **the whole day** | **$3.30** | | |

The per-step caps sum to **$3.25**, inside the **$3.30** day. They are in the code, not only in this
table, so forgetting `--limit-usd` is not a way past them — and the **$20 global cap** refuses after
all of them anyway. A projection that exceeds a cap refuses **before the first call**, which is a
different thing from a budget guard that refuses mid-run.

### The stop conditions, fixed before the day

1. **If step 1's refusal rate is worse than §2 projects, stop and say so** rather than going on to
   step 2. That figure is what this page exists to make checkable.
2. **If the injected steps do not read as plausible mistakes** (step 4's export), stop. The
   injector prompt is what the remaining traces would be built on.
3. **If seed sampling cannot fill a 20-task dev split and leave a test set**, `split_seeds` raises
   rather than returning an empty test set, and the answer is to sample more seeds — not to shrink
   the dev split.
4. **If the measured seed-task flake rate is above 16.3%**, the regression arm is reported as
   **uninformative** (§2a). DEC-112's ceiling is not raised to fit it.
5. **If the sensitivity analysis flips the verdict**, the result is reported as **NOT ESTABLISHED**
   (§3). It is never reported as a pass.
6. **If any step's projection exceeds its cap**, it refuses and nothing is called. The cap is
   raised only by a committed change, never by a flag.
7. **No paid call before 11 January 2027** (DEC-100), enforced at every provider-client
   constructor, with no environment variable.
