# RQ3 readiness — one page

**Updated 31 December 2026. $0, no API call, nothing run.** DEC-091's metric, primary test and
success rule are untouched; its **regression side-condition is replaced by DEC-112** (§2a).
Everything below is read from stored calls, from the config, or from the providers' own pages.

⛔ **CORRECTION, 1 January 2027 — THIS PAGE SAID RQ3 WAS READY. IT WAS NOT.** The advisor read
`desk.py`, `cli.py`, `inject.py`, `verify.py` and `rq3.py` at commit `bc62899` and found **nine
faults**, every one of which is confirmed in the code of that commit. The reason none of them was
caught here is worth stating plainly: the five commands were tested **as commands** — the dry run,
the limit, the resume — and **nothing tested that the five of them, run in order, produce a
study**. A readiness report is not evidence of readiness; an end-to-end run is, and there was none.

**The nine, and what each one did:** (1) the clean traces were thrown away, so `inject` had nothing
to inject and the CLI passed it an empty tuple; (2) every *admissible* candidate was kept, with no
replay to show the fault broke the run, which `inject.py`'s own docstring says is required; (3)
`repair` ran with no clean seeds, so every regression count was 0 and **DEC-112's side-condition
passed with nothing tested**; (4) `sorted(...)[:cap]` selects by file name and the names start
`F1`…`F6`, so **F5 and F6 would never have been repaired**; (5) the human check was exported only
after every trace was built; (6) a refused call or a `TECHNICAL_FAILURE` was scored as a wrong
answer and a provider error would have ended the study mid-run; (7) the right/wrong diagnosis was
keyed on `run_id`, which repeats across fault types; (8) the bootstrap resampled traces where one
question yields up to six (**DEC-114**); (9) the projection used 5 calls per run where the ledger
measures **5.865**, and injection's replay was not priced at all.

**All nine are fixed, each with a test that failed first** (`tests/test_rq3_pipeline_faults.py`),
and `Desk.live()` is now built and driven end to end through the **real command line** against a
provider injected below the shared client (`tests/test_rq3_live_end_to_end.py`), including a refused
call, an empty reply, a killed-and-resumed run, and every reachable fault type reaching table T8.

---

⛔ **SECOND CORRECTION, 1 January 2027, LATER THE SAME DAY — EIGHT MORE PROBLEMS, AND THE FIRST
ROUND'S TESTS COULD NOT HAVE CAUGHT ANY OF THEM.** The advisor then drove the live seams with
`tests/fake_provider.py` and confirmed **eight further problems by running the code**. Every one is
a fault in what the seams actually *do* — which prompt reached the provider, which seed the cache was
keyed on, whether a live turn was made at all — and `tests/test_rq3_pipeline_faults.py` drives a
**mocked desk**, which cannot see any of that. That is the lesson of the second round, and it is a
different lesson from the first: **round one's tests asked whether the five commands fit together;
they did not ask what the harness sent.**

**The eight, and what each one did.** Four of them would have produced a **result that looked good
while the fix did nothing**:

1. 🔴 **The regression arm was empty.** `verify_trace` called `run(seed, seed.n_steps, patch, 0)`,
   which replays every turn of the clean trace out of storage: **no model call, the patch never
   applied, the stored correct answer returned.** `regressions` was 0 for every patch, including a
   patch that destroys the app — and DEC-112's side-condition, replaced on 31 December for being
   untestable, reads exactly that count. **A nonsense patch passed.**
2. 🔴 **The wrong trace was stored.** `cmd_inject` saved the *candidate*: the injected step followed
   by the **original clean steps and the correct final answer**. 03 §3.4 needs the replayed failing
   run. The diagnoser and the Fixer were being shown a run that ends correctly and asked to explain
   a failure that is not in it.
3. 🔴 **Control attempt 0 was the cached gate run.** The gate replays to `injected step − 1` with no
   patch at seed 0; on a correct diagnosis the control arm's first attempt sends the **same request,
   at the same seed** — so the cache returned the run that had been kept *because it answered
   wrongly*. The control arm had two real tries against the fix arm's three, and the difference the
   success rule reads leaned towards the fix.
4. 🔴 **Too few questions.** The fault loop sat *inside* the trace loop, so one question was given
   all six fault types before the next was touched — **24 traces from 4 questions** in the advisor's
   run, the opposite of DEC-114. Since DEC-114 makes the interval resample questions, that is not
   cosmetic: at 96 traces from 4 questions the effective *n* is 4 and the smallest detectable effect
   is **74 points**, i.e. nothing.
5. **Technical failures counted as wrong answers.** `liveseams._replay` dropped
   `AppResult.technical_failure`, and `run_app` returns **no answer at all** on one — so
   `desk._technical_failure_guard`, which looks for the marker in the answer *text*, never fired once
   in the live path, the one path it was written for. At the gate that **kept** traces whose fault
   had never been shown to break anything.
6. **A budget stop was saved as dropped pairs.** `except Exception` in `cmd_repair` caught
   `BudgetExceeded`, `SpendFrozen` and `MissingApiKey`, wrote **every remaining trace as a dropped
   pair** and exited 0. A study of drops would then have been analysed, and the resume would have
   had nothing left to do. An exhausted **rate limit** was the same: a permanent drop for a
   condition that clears itself in a minute.
7. **Counts were lost.** `tried`, `rejected` and `inadmissible` were rebuilt from zero on each call
   while `kept` carried over, and nothing recorded that a candidate had been rejected — so a resumed
   call **paid the injector again** for the same rewrite of the same step.
8. **Nothing was left to repair (DEC-115).** F5 was *exempted* from the "leave a later step" rule,
   so it could be injected into the final step: empty continuation, the injected answer **is** the
   final answer, neither arm can ever pass.

**Also:** the `inject` projection priced the injector calls only and **not the admissibility replay**
— the larger half, about 5.865 agent calls per attempt — so `--limit-usd`, the step cap and the day
guard were all reading about a quarter of the real price.

**All eight are reproduced and fixed** (`tests/test_rq3_live_faults_round2.py`, 16 tests, every one
failing first), each against **`agentdoctor researchdesk …` or `Desk.live()`** with a provider below
the shared client, asserting on the prompts that really left the harness.

⛔ **And DEC-115 costs two fault types.** F5 and F6 both need a Verifier message that is not the last
step, which on this app means the Verifier must have sent the work back — it did so in **1 of the
trial's 200 runs**, so **1.0% [0.1, 3.6]** of clean traces have an eligible target for either. **24
per fault type is not reachable for them, and not for want of money.** The largest honest design is
**four fault types (F1–F4), 36 kept each, 96 RQ3 traces, $3.2881, MDE 15.1 points** — the same money,
traces and power as the six-type plan. `reports/rq3_eligible_targets.md` has the measurement, the
supply arithmetic and the pre-registered fallback.

⛔ **A NINTH, FOUND BY ASKING THAT QUESTION OF THE ANALYSIS ITSELF: one lucky pair read as a PASS.**
`rq3._paired_bootstrap` returned `low = high = point` for fewer than two pairs, so a single trace
whose fix arm passed and whose control arm failed came out as *"PASS … difference 100.0% [100.0,
100.0], lower bound above 0"* — and DEC-091's rule reads exactly that lower bound. A zero-width
interval on one observation is not a narrow interval, it is **no interval**. It is reachable rather
than theoretical: a `repair` step stopped by a refusal leaves a handful of outcomes on disk and
`analyse` reads whatever is there. Under two pairs the interval is now the whole range of a paired
difference, **[−100, +100]**, which excludes nothing, and the verdict says **TOO FEW PAIRS** — not a
null and not a pass, because "we could not measure it" and "we measured it and it was zero" are
different findings and only one of them is about the Fixer.

⛔ **The whole path was then asked one question at every step — "could this give a good-looking
result when the fix does nothing?" — and the answer is now measured.** Over **1,000 simulated
studies** in which the patch does nothing and both arms succeed by chance at the same rate, DEC-091's
success rule fires on **1.9% / 2.4% / 3.0%** of studies at per-run success rates of 0.20 / 0.35 /
0.50, against the one-sided 2.5% the rule is supposed to give. Where the patch really helps — 34
points on the primary metric — the study finds it in **99.8%** of studies.
`tests/test_rq3_null_study.py` runs both, through the real arms and the real analysis.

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

⛔ **This table was wrong twice over and is replaced (1 January 2027).** Its `with re-ask` rows
charged **$3.2823** for attempts that were already happening (§2's audit), and **every** row priced
a clean run at **5** model calls where the ledger measures **1,173 over 200 runs = 5.865**, and
priced injection with **no replay at all** — the gate that decides whether a fault broke the run.

| plan | calls | USD | share of what is left | RQ3 traces | per fault type |
|---|---:|---:|---:|---:|---:|
| 03 §3.2 as written, re-priced | 12,624 | **$3.5271** | 43.1% | 100 | ~17 |
| **the largest balanced plan that FITS the $3.30 day** | **11,788** | **$3.2881** | **40.2%** | **96** | **16** |
| the smaller option, re-priced | ~5,200 | ~$1.46 | 17.8% | 40 | ~7 |

⛔ **03 §3.2 as written no longer fits, and the cap is not raised to make it fit.** The response was
fixed in advance: shrink the plan and say what it can still detect.
`cost.largest_plan_that_fits($3.30)` is the quoted plan — **24 kept traces per fault type, 96 RQ3
traces** — and its smallest detectable effect is **15.1 points** against the 14.8 of the full 100,
extrapolated from DEC-091's own pre-registered power table at ψ = 0.3 (ψ has never been measured,
because RQ3 has never run).

⛔ **"Every fault type keeps a T8 row" is withdrawn (DEC-115, later on 1 January 2027), and not for
money.** F5 and F6 need a Verifier message that is **not the last step**, which **1.0% [0.1, 3.6]**
of clean traces have, so they are unobtainable at any budget —
`reports/rq3_eligible_targets.md`. The plan is therefore **four fault types (F1–F4), 36 kept each,
144 kept, 144 diagnosed, 96 RQ3 traces**, which is **the same $3.2881 and the same 15.1-point floor**,
because the cost depends on `kept × types` and on the trace count rather than on how many rows the
table has. A plan that fitted by dropping fault types to save money would be a different experiment;
this one drops two that were never there, and reports them as not reachable with the measurement
beside them.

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

⛔ **THIS PAGE DOES NOT SAY RQ3 IS READY, AND WILL NOT SAY IT AGAIN.** It said so on 31 December;
nine faults said otherwise the next morning, and **eight more said otherwise the same afternoon** —
four of which would have produced a result that looked good while the fix did nothing. A readiness
report is not evidence of readiness. The two sentences that mean anything here are:
`tests/test_rq3_live_end_to_end.py` and `tests/test_rq3_live_faults_round2.py` drive the **real
command line** against a provider below the shared client, and `tests/test_rq3_null_study.py`
measures the success rule's false-positive rate over a thousand simulated studies in which the patch
does nothing (**1.9–3.0%**, against the one-sided 2.5% the rule claims).

⛔ **DEC-116, 1 January 2027: THE PAID RQ3 RUN MOVES TO FEBRUARY 2027, AFTER THE PAPER IS
SUBMITTED, AND NOTHING FOR RQ3 RUNS ON 11 JANUARY.** This agrees with **DEC-085**, which put RQ3
after the paper, and it was the plan before 11 January became a date anyone was counting down to.
DEC-100's lock lifting on 11 January is permission to spend, not an instruction to; and two rounds of
faults in two days is not a standing on which to spend the only RQ3 budget there is. **The run starts
with a pilot of at most $0.30 whose traces are read by a person** before the rest of the plan is
released.

The one precondition still outstanding is the dev/test seed split, which **cannot** exist until seed
sampling runs — and seed sampling now has a command. **Nothing has been run: no paid call before
11 January 2027 (DEC-100), refused at the provider constructor — and since 1 January that refusal is
no longer swallowed into a technical failure. After 11 January, DEC-116 is what holds RQ3, and it
holds it until February.**

## 6. The exact commands for the day, in order

⛔ **The day is February 2027, not 11 January (DEC-116).** The heading said "for 11 January"; the
paid run now follows the paper's submission, and it **opens with a pilot of at most $0.30 whose
traces a person reads** before step 2 is released. The commands themselves are unchanged.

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

# 1. DEC-116's PILOT, and a PERSON READS ITS TRACES BEFORE STEP 2 IS RELEASED. Dry-run first.
#    5 questions x 3 clean runs plus one injection per reachable fault type and its replay prices
#    at $0.0318 of DEC-116's $0.30 ceiling: 5x3x5.865 + 4x5.865 = 112 agent calls at $0.0300 and
#    4 injector calls at $0.0018. The ceiling is a ceiling, not a target.
#    >>> A GREEN TEST SUITE IS WHAT 31 DECEMBER HAD. What releases step 2 is a person having read
#    >>> the traces, and nothing else.
uv run agentdoctor researchdesk pilot --questions 5 --runs 3 --temperature 0.7 --dry
uv run agentdoctor researchdesk pilot --questions 5 --runs 3 --temperature 0.7 --limit-usd 0.30

# 2. Seed sampling: 300 questions x 3 clean runs, keep the stable tasks, write the split + hash.
uv run agentdoctor researchdesk seeds --dry-run
uv run agentdoctor researchdesk seeds --limit-usd 1.47

# 3. COMMIT THE SPLIT. DEC-091's first precondition is met here and nowhere earlier; step 4
#    refuses an untracked or a dirty file, and the split's own sha256 refuses an edited one.
git add data/splits/rq3_seeds.json && git commit -m "data: RQ3 dev/test seed split"

# 4. Injection: 36 kept per fault type over the FOUR reachable types (DEC-115), and it STOPS at
#    5 per type for the human check. F5 and F6 are not injected: 1.0% [0.1, 3.6] of clean traces
#    have an eligible target for either, so they are reported as not reachable, never as a row.
uv run agentdoctor researchdesk inject --dry-run --limit 36
uv run agentdoctor researchdesk inject --limit 36 --limit-usd 0.63
#    >>> IT STOPS HERE BY ITSELF. Read data/exports/rq3_injection_check/ - 5 per fault type. An
#    >>> injected step that does not read as a plausible mistake is a fault the whole of RQ3 would
#    >>> then be measuring, and after the rest are built it is too late to find out.
uv run agentdoctor researchdesk inject --limit 36 --limit-usd 0.63 --human-check-done

# 5. Diagnosis: the cheap model names the failing step. 144 traces, balanced across fault types.
uv run agentdoctor researchdesk diagnose --dry-run --limit 144
uv run agentdoctor researchdesk diagnose --limit 144 --limit-usd 0.11

# 6. Repair: 1 Fixer patch + 3 fix + 3 control + 2 regression runs per trace, 96 traces.
#    Each patch gets two stable clean TEST-split tasks, neither of them the trace's own question;
#    it REFUSES rather than reporting an untested regression arm as 0 regressions.
uv run agentdoctor researchdesk repair --dry-run --limit 96
uv run agentdoctor researchdesk repair --limit 96 --limit-usd 1.34

# 7. The table and the verdict. Spends nothing and calls nothing.
uv run agentdoctor researchdesk analyse
```

### The cost limits, per step and for the day

| step | cap in code | what it buys, on the plan that fits | runs nothing if |
|---|---:|---|---|
| `seeds` | **$1.47** | 300 questions x 3 clean runs ($1.3620) | over the cap, over `--limit-usd`, or over the day |
| `inject` | **$0.63** | 288 injector calls **plus their replays** ($0.5845) | the split is missing, untracked or dirty |
| | | *288 = 36 per type x 4 reachable types x 2 attempts (DEC-115); the count is unchanged* | |
| `diagnose` | **$0.11** | 144 cheap-model diagnoses ($0.0975) | — |
| `repair` | **$1.34** | 96 patches + 768 arm runs ($1.2442) | fewer than three distinct clean TEST tasks |
| `analyse` | **$0.00** | T8, the verdict, the drops, the sensitivity | it never calls anything |
| **the whole day** | **$3.30** | the plan that fits is **$3.2881** | |

⛔ **"The per-step caps sum to $3.25, inside the day" is withdrawn (1 January 2027).** Re-priced at
the measured 5.865 calls per run and with injection's replay, the plan that fits is **99.6% of the
day**, so a cap that covers its own step cannot also leave room in a sum. The sum was a proxy for
the thing that matters, and the thing itself is now enforced: `assert_day_has_room` refuses a step
whose projection would take the **running total** of everything committed today over $3.30, and
records each step's commitment in `data/rq3/day_spend.json`. A dry run prices the step and does
**not** consume the day.

The caps are in the code, not only in this table, so forgetting `--limit-usd` is not a way past
them — and the **$20 global cap** refuses after all of them anyway. A projection that exceeds a cap
refuses **before the first call**, which is a different thing from a budget guard that refuses
mid-run.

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
8. **No RQ3 call before February 2027** (DEC-116), after the paper is submitted, and the first
   $0.30 of it is a pilot whose traces a person reads before anything else is released. **Nothing
   for RQ3 runs on 11 January.**
9. **If any of the four reachable fault types supplies fewer than 36 kept traces** after seed
   sampling, the design balances at the scarcest type's supply and the smallest detectable effect
   is recomputed and reported (DEC-115). The plan is not unbalanced to keep the number.
