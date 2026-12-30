# How early could a bad router have been caught?

**30 December 2026. $0, no model call, nothing refitted.** Post-hoc and exploratory under
DEC-108. **10,000 random orders** of each set, because "how early" depends entirely on
which runs happen to arrive first.

## 0. The interval used below, and why it is not a bootstrap

Δ — the router's accuracy minus a matched random control's — is **exactly a covariance**:
with `e` the escalation indicator and `g = strong − cheap`,
`Δ = mean(e·g) − mean(e)·mean(g) = Cov(e, g)`. That gives a closed-form standard error
from its influence function, and a nested bootstrap at six prefixes over 10,000 orders
would be 12 million resamples for the same answer. **Checked against the 10,000-draw
bootstrap on each full set before anything else was computed:**

| set | closed form | bootstrap |
|---|---|---|
| `testB` | [+8.4, +18.2] | [+8.3, +18.0] |
| `testA` | [-3.2, +1.4] | [-3.2, +1.3] |
| `third_test` | [-1.4, +2.0] | [-1.4, +2.0] |

## 1. Without labels — DEC-093 §(h)'s rule

> *After the first n runs of a deployment, stop if the exact one-sided 95% lower
> confidence bound on the realised escalation rate exceeds the half-cost limit of 37.0%.*

Break-even is **87.0%**: above that a cascade costs more than always calling the strong
model. The bound is Clopper-Pearson, and the rule is not allowed to fire before
**n = 5**. **This needs no labels at all**, which is what makes it usable the
day a deployment starts.

| set | limit | fires at all | median n | 10th–90th percentile |
|---|---|---:|---:|---|
| `testB` | half-cost 37.0% | **0.8%** | **8** | 5–14 |
| `testB` | break-even 87.0% | **0%** | — | never |
| `testA` | half-cost 37.0% | **100.0%** | **5** | 5–8 |
| `testA` | break-even 87.0% | **33.4%** | **58** | 22–127 |
| `third_test` | half-cost 37.0% | **100.0%** | **5** | 5–8 |
| `third_test` | break-even 87.0% | **66.9%** | **108** | 22–246 |

**The false-alarm rate is the planted set's row**, where the router escalates 25% and the
rule must not fire.

## 2. With labels

Two rules at each prefix. **Strict:** reject the router if the 95% interval on Δ over the
runs seen so far lies **entirely below zero**. **Loose:** reject if Δ ≤ 0 as a point
estimate. A rejection on a real set is **correct**; on the planted set it is **wrong**.

| n | planted (wrong rejections) | Test A (correct) | third set (correct) |
|---:|---|---|---|
| 20 | strict **0.0%** · loose 1.1% | strict **0.4%** · loose 58.5% | strict **0.2%** · loose 45.6% |
| 40 | strict **0.0%** · loose 0.0% | strict **0.4%** · loose 62.3% | strict **0.1%** · loose 42.1% |
| 60 | strict **0.0%** · loose 0.0% | strict **0.7%** · loose 69.4% | strict **0.1%** · loose 44.2% |
| 80 | strict **0.0%** · loose 0.0% | strict **0.7%** · loose 75.4% | strict **0.1%** · loose 43.9% |
| 100 | strict **0.0%** · loose 0.0% | strict **0.6%** · loose 80.2% | strict **0.0%** · loose 41.6% |
| 150 | n/a | strict **0.0%** · loose 94.1% | strict **0.0%** · loose 37.5% |

## 3. Three plain lines of advice, each with its limit

1. **Watch the escalation rate from the first day. It needs no labels, and here it
   caught both real sets at the earliest prefix the rule allows — a median of n = 5,
   in 100% of orders — while firing on the planted set in under 1%.** *Limit:* it
   catches a router that escalates too much, which is the failure we had. It is blind
   to a router that escalates the wrong runs at the right rate, which is the failure it
   cannot see by construction.
2. **Do not wait for labels to settle it.** Even on a real set where the router is
   worth nothing, the strict rule fires at most 0.7% of the time at any prefix up to
   150: an interval that excludes zero on both sides needs far more runs than that when
   the true effect is about zero. *Limit:* "we could not reject it" is not "it
   works", and at these sizes it never will be.
3. **Read the loose rule as a prompt to look, never as a verdict — and read its error
   rate against the truth it is facing.** On the planted set, where the router really
   does help by 13 points, it wrongly rejects in at most 1.1% of orders. On the third
   set, where the true effect is about +0.3, it fires in roughly 42% — which is what a
   coin does when the truth is zero. *Limit:* its error rate is a property of the
   effect size it meets, not of the rule, so a low false-alarm rate here says nothing
   about a borderline router elsewhere.

**And the limit on all three:** these are retrospective rates on three specific sets
with one frozen router. They describe what would have happened here, not an operating
characteristic of the rules in general.
