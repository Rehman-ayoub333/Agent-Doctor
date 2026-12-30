# The same system, planted errors against real ones

**30 December 2026. $0, no model call, nothing refitted.** Post-hoc and exploratory under
DEC-108, which fixed the comparison and its reading rule before any of it was computed.

## 1. The counts, verified

| claim | checked | result |
|---|---|---|
| 47 planted Magentic-One runs in Test B | `runs.framework` over the split | **47** ✅ |
| …18 GAIA | `runs.benchmark` | **18** ✅ |
| …29 SimpleQA | `runs.benchmark` | **29** ✅ |
| 58 real runs in Who&When Hand-Crafted | the split file and the raw corpus | **58** ✅ |

**Hand-Crafted *is* Magentic-One, confirmed in the source paper and not from memory.**
Who&When (arXiv:2505.00212) §3.1, *Hand-Crafted Agentic Systems*: *"Who&When also
includes
a meticulously hand-crafted, mature multi-agent system, Magnetic-One (Fourney et al.,
2024)… We evaluate Magnetic-One using the validation set from the AssistantBench
benchmark…
We also test Magnetic-One on a randomly sampled subset of 30 instances from the GAIA"*.
(The paper spells it *Magnetic-One* in its body text and *Magentic-One* in its reference
list; they are the same system.)

**The 58 split 30 GAIA / 28 AssistantBench**, recovered from the raw question ids:
GAIA's
are UUIDs, AssistantBench's are 64-character digests — and **the 30 matches the
paper's own
sentence exactly**, which is what makes the GAIA-only comparison below possible.

🔴 **The two sides do not share a task mix.** Planted is GAIA + SimpleQA; real is GAIA +
AssistantBench. **Only GAIA is common to both**, which is why §3 exists.

## 2. Magentic-One on both sides

| side | n | cheap | strong | router | matched random | router − random | router − strong | escalation | cost share |
|---|---:|---:|---:|---:|---:|---|---|---:|---:|
| planted | 47 | 66.0% | 76.6% | **78.7%** | 69.8% | **+8.9 [+1.5, +15.6]** | +2.1 [-4.3, +10.6] | 36% | 49% |
| real | 58 | 8.6% | 6.9% | **6.9%** | 7.0% | **-0.1 [-0.7, +0.4]** | +0.0 [+0.0, +0.0] | 91% | 105% |

**The real side is the hardest slice in the corpus, and the source paper says so
itself:** Who&When reports that *"the best-performing method achieved only 8.77%
accuracy in identifying decisive error steps within the hand-crafted agentic system"*.
Our strong arm gets **6.9%** there. The planted side of the *same system* is **76.6%**.

## 3. GAIA only — the one benchmark both sides share

| side | n | cheap | strong | router | matched random | router − random | router − strong | escalation | cost share |
|---|---:|---:|---:|---:|---:|---|---|---:|---:|
| planted, GAIA only | 18 | 66.7% | 72.2% | **77.8%** | 69.1% | **+8.6 [-5.6, +22.2]** | +5.6 [-11.1, +22.2] | 44% | 58% |
| real, GAIA only | 30 | 10.0% | 6.7% | **6.7%** | 7.0% | **-0.3 [-1.3, +0.0]** | +0.0 [+0.0, +0.0] | 90% | 103% |

## 4. Length, which is the obvious confounder

Median step count: **6 planted, 32 real** — and the ranges barely overlap (planted 4–16,
real 5–130). Below, every band where **both** sides have runs.

| band · side | n | cheap | strong | router | matched random | router − random | router − strong | escalation | cost share |
|---|---:|---:|---:|---:|---:|---|---|---:|---:|
| 1–8 steps · planted | 38 | 68.4% | 84.2% | **84.2%** | 74.2% | **+10.0 [+1.1, +17.6]** | +0.0 [-7.9, +7.9] | 37% | 50% |
| 1–8 steps · real | 4 | 0.0% | 0.0% | **0.0%** | 0.0% | **+0.0 [+0.0, +0.0]** | +0.0 [+0.0, +0.0] | 50% | 63% |
| 9–16 steps · planted | 9 | 55.6% | 44.4% | **55.6%** | 51.9% | **+3.7 [+0.0, +12.3]** | +11.1 [+0.0, +33.3] | 33% | 46% |
| 9–16 steps · real | 5 | 40.0% | 40.0% | **40.0%** | 40.0% | **+0.0 [+0.0, +0.0]** | +0.0 [+0.0, +0.0] | 80% | 93% |

⚠️ **The overlapping bands are tiny on the real side — 4 and 5 runs — so they carry no
weight on their own.** That is not a failure of the cut: the two length distributions
barely intersect, and **the near-disjointness is itself the finding**. Planted runs of
this system are 4–16 steps long and real ones are 5–130, so "same system, same length"
is a comparison this corpus cannot supply.

**Bands with runs on one side only, so not compared:** 17+ steps.

## 5. The scorer, which five of the nine signals depend on

**n is runs with a scoreable label**: three of the 58 real runs carry a label that
cannot be resolved to a step (DEC-053), and they are excluded from recall rather than
counted as misses.

| runs | n | recall@1 | recall@3 |
|---|---:|---|---|
| planted (Test B, Magentic-One) | 47 | 76.6 [63.8, 87.2] | 89.4 [80.8, 97.9] |
| real (Test A, Hand-Crafted) | 55 | 1.8 [0.0, 5.5] | 18.2 [9.1, 29.1] |
| planted validation (all frameworks) | 914 | 84.6 [82.2, 86.9] | 97.0 [95.8, 98.1] |

## 6. What this rules out, and what it does not

🔴 **The sharpest number in this report is the scorer's.** On the *same framework* its
recall@1 goes from **76.6%** on planted runs to **1.8%** on real ones, and recall@3 from
**89.4%** to **18.2%**. Five of the nine escalation signals read that scorer.

**Ruled out: that the gap is entirely a framework effect.** The same system, the same
frozen policy and the same prompt are on both sides, and the gap is still there.

**Narrowed, not explained.** Holding the framework fixed leaves **length, task mix,
annotation procedure and fault origin** all varying together: the real side is six times
longer, drawn from a different pair of benchmarks, annotated by three human annotators
rather than generated, and its failures happened rather than being injected. **Any one of
those could produce the whole difference, and this comparison cannot separate them.**

**This is not proof of a cause, and it is not offered as one.** It is one confounder
removed out of at least four.
