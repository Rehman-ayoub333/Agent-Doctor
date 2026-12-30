# Four checks on the main claim

**30 December 2026. $0, no model call, nothing refitted.** Every figure is recomputed 
from
predictions already in the database and from prices read off the providers' own pages
today. **All of it is post-hoc and exploratory** (DEC-108), which fixed each comparison,
its interval and how every outcome would be read **before any of it was computed**.

The script refuses to write this file unless it first reproduces the published accuracy,
escalation rate and cost share of all three sets. It does.

## (a) Is the difference between the sets actually measurable?

**Δ = router accuracy − the expected accuracy of random escalation at the router's own
rate.** Per set, then the contrast, bootstrapped 10,000 times with each set resampled
**independently** — runs for Test A and Test B, **task groups** for the third set 
(DEC-099).

| set | n | kind | escalation | Δ vs matched random |
|---|---:|---|---:|---|
| `testB` | 120 | planted | 25.0% | **+13.3 [+8.3, +18.0]** |
| `testA` | 184 | real | 89.7% | **-0.9 [-3.2, +1.3]** |
| `third_test` | 280 | real | 90.0% | **+0.3 [-1.4, +2.0]** |

| contrast | difference of the two Δ | excludes zero? |
|---|---|---|
| `testB` − `testA` | **+14.2 [+8.6, +19.5]** | **YES** |
| `testB` − `third_test` | **+13.0 [+7.6, +18.0]** | **YES** |

**Both contrasts exclude zero.** Routing is worth more on the planted set than on either
set of real errors, and the difference is measurable at these sample sizes rather than
merely visible as two different verdicts.

**The paper does not report this.** It reports Δ per set — +13.3 on Test B, the matched
control beating the router on Test A, +0.29 on the third set — and never the contrast
between them. "Passes here and fails there" and "the difference between here and there
is measurable" are different claims, and only the first is currently made.

## (b) Does the cost ratio survive one price regime?

Today's figures mix two regimes: the strong arm is priced at Anthropic's **batch** rate
(half) and Groq at its **standard** rate. Checked on the providers' own pages on
**30 December 2026**:

* `openai/gpt-oss-20b` — **$0.17 / $0.36** per 1M (`console.groq.com/docs/models`).
* **Groq does offer batch for it.** Its Batch API page gives a **"50% cost discount
  compared to synchronous API pricing"** and lists `openai/gpt-oss-20b` among the
  supported chat models, so scenario (iii) **is** applicable: **$0.085 / $0.18**.
* `claude-sonnet-5-5` — **$2 / $10** standard, **$1 / $5** batch, the page's own "50
  percent discount on both input and output tokens".

| set | scenario | cheap $/run | strong $/run | router $/run | cost share | break-even 
rate | criterion |
|---|---|---:|---:|---:|---:|---:|---|
| `testB` | (i) as published — Groq standard, Sonnet batch | $0.000762 | $0.005818 | $0.002216 | **38.1%** | 86.9% | **PASS** |
| `testB` | (ii) both at standard rates | $0.000762 | $0.011637 | $0.003671 | **31.5%** | 93.5% | **PASS** |
| `testB` | (iii) both at batch rates | $0.000381 | $0.005818 | $0.001835 | **31.5%** | 93.5% | **PASS** |
| `testA` | (i) as published — Groq standard, Sonnet batch | $0.000892 | $0.006637 | $0.006844 | **103.1%** | 86.6% | **FAIL** |
| `testA` | (ii) both at standard rates | $0.000892 | $0.013274 | $0.012796 | **96.4%** | 93.3% | **FAIL** |
| `testA` | (iii) both at batch rates | $0.000446 | $0.006637 | $0.006398 | **96.4%** | 93.3% | **FAIL** |
| `third_test` | (i) as published — Groq standard, Sonnet batch | $0.000896 | $0.006395 | $0.006651 | **104.0%** | 86.0% | **FAIL** |
| `third_test` | (ii) both at standard rates | $0.000896 | $0.012790 | $0.012407 | **97.0%** | 93.0% | **FAIL** |
| `third_test` | (iii) both at batch rates | $0.000448 | $0.006395 | $0.006203 | **97.0%** | 93.0% | **FAIL** |

**No verdict moves.** Test B passes under all three, Test A and the third set fail under
all three, and the accuracy half of the criterion cannot move at all because no price
touches it.

**(ii) and (iii) give identical ratios, and that is arithmetic rather than coincidence.**
The cost share is `cheap/strong + escalation rate`, so only the **ratio** of the two
prices matters; halving the cheap side and doubling the strong side are the same move.

**What does move is the headline figure itself**: Test B's cost share goes **38.1% →
31.5%** under a uniform regime, and Test A's **103.1% → 96.4%** — which crosses 100%, so
the sentence "more expensive than the model it exists to avoid" is true only under the
mixed regime the paper actually uses.

**Sentences in `docs/paper/submission.md` that hold only under (i).** Line numbers as of
30 December 2026. **Nothing was edited; this is a list for Rehman.**

| line | what it says | under a uniform regime |
|---:|---|---|
| 28 | abstract: "costs **103%** of always-strong" | 96.4% — still worse, no longer 
over 100% |
| 349 | results table: "cost as % of always-strong — **38.1%** / **103.1%**" | 31.5% / 
96.4% |
| 358 | "at **38.1%** of its cost" | 31.5% |
| 364 | "makes it **more expensive than always-strong** (103.1%…)" | **no longer 
true**: 96.4% |
| 367 | "non-inferiority at **103%** of the cost is not a result worth having" | the 
argument survives, the number does not |
| 506 | "**$0.006844** (103.1%)" | $0.006398 (96.4%) |
| 648 | conclusion: "at **38.1%** of its cost" | 31.5% |
| 651 | conclusion: "**103.1%** of always-strong's cost" | 96.4% |
| 1479 | appendix: "33.7% at **103.1%**" | 96.4% |
| 1650 | Appendix O: "25% · **38.1%**" | 25% · 31.5% |

Line 227 ("a batch API at half the token price") is the disclosure that makes the mixed
regime visible, and it is accurate. What is missing is a sentence saying that the cheap
arm could have had the same discount — **Groq publishes one for this model** — so the
published ratio is the least favourable of the three.

## (c) Does a kinder metric rescue it?

Agent accuracy and step-within-±1, for all four systems. The third set has **one agent**
and no agent label (DEC-099), so it gets ±1 only.

| set | metric | cheap | strong | router | matched random | Δ vs random |
|---|---|---:|---:|---:|---:|---|
| `testB` | step ±1 | 86.7% | 82.5% | **92.5%** | 85.6% | **+6.9 [+3.0, +10.7]** |
| `testB` | agent | 87.5% | 92.5% | **95.0%** | 88.8% | **+6.2 [+2.0, +10.4]** |
| `testA` | step ±1 | 39.1% | 47.8% | **46.2%** | 46.9% | **-0.7 [-3.0, +1.4]** |
| `testA` | agent | 46.7% | 56.0% | **54.9%** | 55.0% | **-0.1 [-3.2, +3.0]** |
| `third_test` | step ±1 | 21.8% | 35.4% | **34.3%** | 34.0% | **+0.3 [-1.5, +2.0]** |

**Nothing is rescued.** On Test B the router beats its matched control on both kinder
metrics with intervals clear of zero; on **both real sets every interval contains zero**,
exactly as the exact-step figures say. The kinder metrics raise every system's score and
leave the routing question where it was.

🔴 **The paper promises these two metrics and never reports them.** §4 line 273 lists
"agent accuracy, step accuracy within ±1" among the secondary metrics; **no results
section gives either for the arms or the router on any test set**. The table above is the
first time they have been computed for the router. That is an unmet promise in the
submission as it stands, and it is Rehman's to fix or to drop from §4.

## (d) What the data rules out

The **upper** end of each interval is the largest routing gain still consistent with what
was measured.

| real set | metric | largest gain over random still possible |
|---|---|---:|
| `testA` | exact step | **+1.3 points** |
| `testA` | step ±1 | +1.4 points |
| `testA` | agent | +3.0 points |
| `third_test` | exact step | **+2.0 points** |
| `third_test` | step ±1 | +2.0 points |

**A sentence Rehman could use, offered as a suggestion and not an edit:**

> On neither set of real errors is the router distinguishable from escalating the same
> share of runs at random, and the data is tight enough to rule out more than about a
> point and a half of gain on the first and two points on the second — so the failure is
> not that the effect was too small to see, but that there is no effect of a size worth
> paying for.

**Its limit, in the same breath:** an upper bound is not a proof of absence, and these
are bounds on *this* router on *these* sets.
