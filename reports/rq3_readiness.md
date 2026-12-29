# RQ3 readiness — one page

**29 December 2026. $0, no API call, nothing run.** DEC-091's metric, test and success rule are
untouched. Everything below is read from stored calls, from the config, or from Groq's own
documentation.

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

## 2. Three fixes, with cost and risk

Groq's API reference (read 29 Dec 2026) states that **`tool_choice` defaults to `none` when no
tools are sent**, and that `none` means *"the model will not call any tool and instead generates a
message"*. We send no tools. **So the request is already the strictest the API offers, and the
refusal is a property of the sample.** Its error page documents 400 as "the server could not
understand the request" and does not list `tool_use_failed` at all; `429` is the only code it tells
you to retry, with "implement request throttling and respect rate limits".

| | what it is | cost | risk |
|---|---|---|---|
| **A — bounded re-ask (recommended)** | ask the same prompt again, up to 3 attempts, on `tool_use_failed` and `output_parse_failed` only | **+20.0% of agent calls**: full plan **$2.7680 → $3.2823**, smaller **$1.1765 → $1.3900** | it can **hide** a prompt that is genuinely broken — answered by counting and reporting every attempt; and the ×1.1996 factor assumes attempts are independent, which the run itself will check |
| B — temperature 0.3 | halve the sampling that causes the refusal | **$0 extra per run**, but needs its own trial first (~$0.12, 40 questions × 5) | the **pair rate** is what the whole design needs and is unmeasured at 0.3; at temperature 0 it collapsed to 1 question in 40 |
| C — a JSON-schema contract for the Researcher | a tool-shaped reply becomes a schema failure, which already has a one-shot repair | one extra call per repair | **rewrites every prompt** three weeks before the run: the measured 45% pair rate, the 97.8% evidence rate and every DEC-091 precondition would have to be re-established |

**Recommended: A**, built behind `researchdesk.reask_on_refusal`, **off by default**, with B named
as the fallback if A's measured factor comes in worse than projected.

**What A is projected to do:** turns still refused fall from 17.05% to **0.50%**, so roughly
**2.4% of runs** rather than 11.0–14.5%.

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
| *(not DEC-091's, but material)* the harness loses 11–14.5% of runs | 🟡 **OPEN** — PROPOSED DEC-107 is the answer and is **not approved** |
| *(not DEC-091's, and the largest gap)* the pipeline has **no command line** | 🔴 **NOT READY.** `agentdoctor researchdesk` has two subcommands, `cost` and `pilot`. Seed sampling, injection, diagnosis, the arms and the table exist as tested library code and **none of them is wired to the CLI** (§6) |

**So RQ3 is not ready. Two items bind, and neither is a decision:** the dev/test seed split cannot
exist until seed sampling runs, and seed sampling has no command to run it with.

## 6. The exact commands for 11 January, in order

🔴 **Read this first: only two of the steps below have a command today.** `agentdoctor
researchdesk` has exactly two subcommands, `cost` and `pilot`. Seed sampling, injection, diagnosis,
the RQ3 arms and the table **exist as library code** — `seeds.py`, `inject.py`, `fixer.py`,
`replay.py`, `rq3.py`, all tested — but **none of them is wired to the command line**, so steps 3
to 6 cannot be typed on 11 January as they stand. That is a readiness finding in its own right and
it is listed in §5's table as such.

**None of these was run.** Steps 1 and 2 are real commands; steps 3 to 6 name what has to be built
first and what it must then do, in order, so the gap is explicit rather than discovered on the day.

```bash
# 0. Decide PROPOSED DEC-107 first. If it is approved, set `enabled: true` in configs/models.yaml
#    and commit that change - there is no flag and no environment variable.

# 1. Re-check the projection against the budget as it is on the day. Runs nothing, spends nothing.
uv run agentdoctor researchdesk cost

# 2. Smoke test: 5 questions, 1 run each, dev seeds, dry-run first. $0.0081 projected.
uv run agentdoctor researchdesk pilot --questions 5 --runs 1 --temperature 0.7 --dry
uv run agentdoctor researchdesk pilot --questions 5 --runs 1 --temperature 0.7 --limit-usd 0.05
```

**Steps 3 to 6 need a CLI that does not exist yet.** Each one is a wrapper over code that is
already written and tested; what is missing is the entry point, its budget dry-run and its report.

| step | what it must do | the code it would call |
|---|---|---|
| 3. seed sampling | 300 questions x 3 clean runs on dev seeds, keep the stable tasks | `seeds.stable_tasks`, `seeds.split_seeds` |
| 4. commit the split | write and **commit** the dev/test split - DEC-091's first precondition is met here, not before | `seeds.SeedSplit` |
| 5. injection, diagnosis, the arms | 25 kept per fault type, 150 diagnosed, 100 traces x (3 fix + 3 control + 2 regression) | `inject.build_candidate`, `fixer.propose_fix`, `replay` |
| 6. the table and the verdict | T8 pooled and per fault type, with DEC-091's success rule applied and every dropped pair listed | `rq3.analyse`, `rq3.analyse_by_fault`, `rq3.verdict` |

**If step 2's refusal rate is worse than the 2.4% of runs projected in §2, stop and say so** rather
than building step 3: that is the number this whole page exists to make checkable.
