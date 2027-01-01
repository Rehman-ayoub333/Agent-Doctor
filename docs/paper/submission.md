# When Is a Cheap Model Enough? Cost-Aware Escalation for Failure Attribution in LLM Multi-Agent Systems

*Anonymous submission.*

> **A cost-aware escalation policy is only as portable as the signals it escalates on.** The same
> frozen policy saves 62% of the cost of always calling a strong model on one failure benchmark and,
> at the prices we paid, costs **more** than that model on two benchmarks of real errors, because
> the signal it escalates on does not transfer. All three results come from one artefact, frozen
> before **any of the three test sets** was opened, and all three are reported here with equal
> weight.

> **AI-use disclosure.** **[AUTHOR TO CONFIRM]** AI assistants were used substantially in
> producing this work: they wrote and reviewed code, ran and interpreted analyses, and drafted and
> revised the text of this paper, including sections that state and qualify its results. All
> experiments, numbers and decisions were reviewed by the author, who is responsible for the
> content. This note is placed on the first page deliberately and is not qualified further.

---

## Abstract
**A cost-aware escalation policy is only as portable as the signals it escalates on.** We show it
with one pre-specified policy applied unchanged to three benchmarks. A step scorer feeds a logistic
model predicting whether a cheap model's diagnosis is step-exact correct; a run escalates when that
probability falls below a threshold.
Signals, coefficients, threshold and prompt were frozen before any test label was read. **On planted
errors it works:** on a held-out split of its calibration family (n = 120) it reaches **90.0%**
step-exact accuracy against always-strong's **79.2%**, at **38%** of its cost (**32%** priced alike). **On two separate sets of real, human-labelled errors it
fails, both times expensively.** On one (n = 184) it escalates **90%** of runs, costs **103%**
of always-strong (**96%** priced alike) and scores 2.2 points below it. On a
second, disjoint from both, with **one agent and tools rather than a team** (n = 280 of 400), it
escalates **90.0%** at **104%** (**97%** like-for-like) for **+0.29 [−1.44, +2.06]** points of
routing value over a matched random control; **a rule fitted on its own calibration split reaches
+2.81 and is not established**. Post-hoc: the planted-against-real gap is itself
measurable (**+14.2**, **+13.0** points); out of domain the policy beats a matched control at **none**
of 101 thresholds against 71 of 101 in distribution; the scorer collapses from 96% to 35% recall@3;
and its confidence **inverts** on the target that makes escalating pay. Dropping it does not help. **Validate a router on the target distribution, and price it there
too.**

*(250 words)*

---

## 1. The problem

When a multi-agent LLM system fails, somebody has to work out **which agent** made the decisive
mistake and **at which step**. By hand it does not scale, and with a frontier model the diagnosis can
cost more than the run being diagnosed. Published methods are also not yet good at it: the best
reported exact-step accuracy on the first failure-attribution benchmark [1] is around 50–55% [37],
and the
methods that reach it spend more LLM calls, not fewer.

One response follows directly: **send the easy failures to a cheap model and escalate only the hard
ones.** Three weaknesses in how such methods are evaluated shaped this study. **Accuracy gains are
bought with more LLM work and several leading methods report no cost at all** — the current best step
result [9] gives no token or dollar figures, and one benchmark [6] states that its comparisons do
not hold under matched cost. **Where cost is reported it is a single operating point, never a curve with
intervals.** And **these benchmarks can be gamed by position and surface cues, and most papers do not
check**: position rules match several published methods [20], and a TF-IDF classifier recovers the
injected step 95–100% of the time in some frameworks [21]. That audit also reports the result most
relevant here — a classifier right on 65.7% of *injected* failures was right on only 20.0% of
*natural* ones.

### 1.1 What we did, and what happened

We pre-specified an escalation policy — signals, coefficients, threshold and prompt frozen and tagged
before any test label was read — and evaluated it on two sets: a held-out split of the benchmark
family it was calibrated on (**in-domain**, n = 120), and a *different* failure-attribution benchmark
whose failures occur naturally rather than being injected (**out-of-domain**, n = 184). The success
criterion was fixed in advance: keep at least 90% of the strong model's step accuracy at no more than
50% of its cost, with the lower bound of the 95% interval on the difference above −5 points.

**In distribution it works and the saving is large; out of distribution the identical artefact fails
its own criterion, in the most expensive direction.** §5.3 gives both side by side, and neither is
the headline alone: the pair is.

**A third dataset then asks the question the pair raises:** is that failure a property of one
benchmark or of the method? We applied the same frozen artefact, unchanged, to a tool-use benchmark
disjoint from both of the others: **400 human-labelled failures, of which 120 were the calibration
split and the frozen policy was tested on the remaining 280**, labels sealed until the analysis was
frozen. **That benchmark has one agent with tools and a simulated user, not a
multi-agent team**, so only step attribution is measured there. **The story is three parts:** the
router works on planted errors, the same frozen router fails on one set of real ones, and on a second
set of real ones it **fails again** — while a rule fitted on that set's own calibration split improves
on it and **cannot be established** at this sample size (§5.6, Appendix N).

**What "pre-specified" means here bounds every claim in this paper**, and Appendix A.4 states it in
full: the plan was dated in our own version-controlled decision log and **not** lodged with an
external registry, so a reader is trusting commit history rather than a third party's timestamp.
That is why this paper writes **pre-specified** rather than *pre-registered*, everywhere.

**The cause is not the threshold but the escalation signals as a group**, and the one component whose
collapse we measured — the step scorer, 96% to 35% recall@3, which five of nine signals depend on —
**is not thereby established as the cause**: a policy built only from the four signals that never
touch it *also* fails to beat its rate-matched control out of domain (23.9% against 25.9%, §6.3). The
supportable claim is that the signal set as a whole did not transfer.

We think the negative half is the more useful half. **A cost-aware router is a claim about which runs
are hard, and that claim is exactly as portable as the evidence behind it.** What
validating-where-you-fitted hides is not "we saved less than hoped" but "we paid more than the model
we were trying to avoid, and reported non-inferiority while doing it".

### 1.2 The closest prior work, and what is left of our difference

A December 2026 gating study — *"When Should the Judge Be Asked? Gating LLM Judges in Rule-Based
Root-Cause Attribution for Agent Failures"* [34] — is the nearest work to this one and reaches several
places we expected to be first to: a cheap-judge-to-strong-judge cascade on the same natural-failure
benchmark, a comparison against a random gate at equal call budgets, and a gate threshold fixed
before any judge result existed. **We claim no priority**, and three claims an earlier version of
this paper made are withdrawn (Appendix A.5). What remains differs in three narrow ways — a learned policy rather than a
constant, **both** models priced in dollars rather than compared by call count, and **planted as
well as natural** errors — and the first of those is **nearly empty of the decisions**, since §6.5
shows our policy makes the same calls as a one-signal rule. **Appendix G.1** gives that study in
full, including where it corroborates our negative result.

**It also reports a gate that did not transfer, on one of the benchmarks our third dataset is drawn
from**, and reaches §5.6's conclusion by a different route; **two studies arriving there separately
is worth more than either.** Its figures and both of its relevant quotations are in **Appendix G.1**.

### 1.3 Contributions

1. **Evidence that an escalation policy inherits the distribution shift of its signals**, from one
   frozen artefact evaluated on both sides of that shift. Accuracy, escalation rate and *cost* all
   move the wrong way out of domain, invisibly if the policy is only validated where it was fitted.
   Practically: **a cost-aware router must report cost on the target distribution**, because the
   escalation rate is what produces the saving and shift destroys the rate first.
2. **A cost-aware escalation study for failure attribution with both models priced and both planted
   and natural errors**, as a cost–accuracy curve rather than one point, with the success criterion
   fixed before the test data was seen. **This is not the first cost-aware gating study for this
   task** (§1.2), and **we no longer claim the learned policy as a contribution**: §6.5 shows it
   makes the same decisions as a one-signal rule on every in-domain test run and on 180 of 184 out
   of domain. What is left is the pricing and the two error types.
3. **A free step scorer, honestly audited** against position rules, a length-only ablation, a
   text-free ablation and a TF-IDF probe — reporting that **the probe beats it** in domain and that
   **a trivial first-step rule beats it** out of domain.
4. **A label leak in the training benchmark**: the literal string `'is_injected': True` in the step
   text of 9.6% of our training split and 8.2% of validation, always on the labelled step — not a
   stylistic cue but ground truth inside the model's input.
5. **Full cost accounting under a hard budget**, capped at USD 20 in code.

## 2. Related work

Every claim here is **the cited paper's own**, re-checked at its source on 28 December 2026 and
not re-run by us. **Appendix G.2** gives each figure with its paper and marks the unconfirmed.

**Benchmarks bound the task.** Who&When [1] defined it — 184 naturally occurring failed runs
labelled with the guilty agent and the decisive step, on which its own best method finds the agent
53.5% of the time and the exact step 14.2%. Who&When Pro [2] scales to 12,326 runs built by
replaying a successful run and injecting a fault, reaching up to 73.9% step accuracy on the text
subset; that is the planted-error family our policy is calibrated on. TraceElephant [3] adds full
execution traces, reporting up to 76.5% better attribution than partial observation, and MAST [4]
classifies failure *types* instead of localising a step. Three further benchmarks bound what any
method can reach: TRAIL [5]; LongRCA Bench [6], whose authors state their comparisons do not hold
under matched cost; and MP-Bench [7], where only 16.2% of failing steps were chosen by all three
of three expert annotators — a ceiling on every exact-step number here, ours included. A survey of
55 papers [37] puts step-level accuracy on Who&When at 25% to 52%.

**LLM-based attribution buys accuracy with calls.** CHIEF [8], Adaptive Influence Graphs [9],
FALAT [10] and FAMAS [11] read or re-execute a trajectory with a strong model and report accuracy
without a cost–accuracy trade-off. **TRIAGE [19] is the nearest of them to our question and is
still a different question: it cascades *stages* — suspicion scoring, structural impact, then
simulated replay of the top-ranked steps — with one model doing the judging throughout. It does
not choose between a cheap model and a strong model, which is the decision this paper studies.**

**Light scorers** are our step scorer's own family: AgenTracer [12], StepFinder [13], AFANet [14],
ReCast [15] and MASPrism [16]. ReCast reports a figure above our scorer, which is why the scorer
appears here as a free component rather than as a result. Two audits are requirements rather than
background: position rules score close to published methods [20], and injected faults leave a cue
a TF-IDF classifier reads 95–100% of the time in some frameworks [21].

**Cost-aware attribution, and routing.** DuoTrace [17], CoLFA [18] and ModCue [36] report token or
Cost-of-Pass figures at one operating point, never a curve. Routing between models is established
outside this task — FrugalGPT [26], RouteLLM [25], TACIT-Switch [27] — and [28] sets out the
controls a routing study needs, which §4 follows. The closest work [34] gates one judge on a rule
score, and reaches three places we expected to reach first (§1.2, Appendix G.1).

---

## 3. Method

### 3.1 Data and splits

We train and validate on the text subset of an injected-fault multi-agent failure benchmark
(Who&When Pro [2]) and hold a separate natural-failure benchmark (Who&When [1]) back as an untouched
test set. The first's faults are made by replaying a successful run and injecting a fault; the
second's are not. **That distinction is the paper's in-domain / out-of-domain axis, and it was
declared before any model ran.** Loading all 184 natural-failure runs (4,092 steps) and all 6,257
injected-fault text runs (44,212 steps) gave zero parse failures; 2,073 of the latter (33.1%) are
multi-agent. Question overlap was removed by embedding cosine: 23 runs excluded. Splitting is **by
seed task**, not by row, and is stratified by source benchmark.

**A correction to the out-of-domain set's provenance: 21.8% of its questions are verbatim
development-split tasks of a second public web-browsing benchmark, AssistantBench [29].** No number
here changes, but what counts as a *fresh* out-of-domain set does (§7 limitation 1, Appendix A.5).

### 3.2 Scorer, filtered view and prompt

A **LambdaRank gradient-boosted ranker** (LightGBM [32], one query per run) ranks a run's steps with
**no LLM call**, from 44 features per step, of which 20 are static sentence embeddings (model2vec
[33]). **The components and the scaler are fitted on the training split only.** Appendix B.2.

Both arms see either the **full log** or a **filtered view** of the top-scored steps with their
neighbours, at a width **relative** to the run's length, `k = max(2, ceil(0.10 × n_steps))`, keeping
original step indices. **How much the filter removes is measured, and the answer is "less than
expected":** where the median trace is six steps it keeps almost every step, the remainder being the
fixed cost of the instructions and the few-shot block (§7, limitation 5).

Both arms receive the **same prompt**, so the comparison is between models and not between prompts;
it was frozen in December 2026 and is hash-checked before any spend. Prompts are capped at **7,500
metered tokens** because the cheap provider meters 8,000 a minute, and **9 of 184 out-of-domain
prompts (4.9%) are trimmed** to fit — a different question, so every metric is reported split both
ways. **Appendix B.3.**

### 3.3 The two models

**Cheap:** `openai/gpt-oss-20b`, on a provider free tier for most of the study, so the cheap arm ran
**one day's quota at a time** (Appendix H). Three seeds. **Strong:** `claude-sonnet-5-5` on a batch
API at half the token price, one seed; **thinking cannot be disabled on this model**, so the closest
setting is adaptive thinking at low effort. An invalid JSON reply gets one repair retry; a second
failure is an abstention and is **counted as wrong**. An arm is usable only below a 5%
invalid-plus-abstain rate; the cheap arm reached 1.0% on the calibration set.

### 3.4 Escalation policy

Escalation is **per run**, between the two models reading the **filtered view**. An L2-regularised
logistic regression predicts the probability that the cheap answer is step-exact correct, and the
rule is **escalate when that probability is below a threshold**. The **pre-call** variant reads only
what is known before paying for the cheap call, so it pays one model or the other; the **post-call
(cascade)** variant has already paid, so it may also read the cheap answer itself, and its cost is
the cheap call **plus** the strong call when it escalates. **Nine signals for the cascade, five of
them dependent on the step scorer** (Appendix B.4).

Both are fitted on a **100-run calibration set** with **5-fold cross-fitting**, so every probability
is out-of-fold, and the threshold is swept 0 to 1 in steps of 0.01 **offline** over stored answers.
The operating point is the **most accurate threshold costing at most 50% of always-strong that also
beats a rate-matched random escalation control**, then **frozen and applied unchanged**: the
**post-call cascade at a threshold of 0.80**.

> **This selection rule is an amendment to the pre-specified design, disclosed in full in
> Appendix A.1** — recorded before any test label was read, with nothing refitted.

Four reference policies bracket the result, as [28] requires: **always-cheap**, **always-strong**, an
**oracle** escalating exactly when the cheap answer is wrong, and a **random policy at a matched
escalation rate** over 1,000 draws — a policy that does not beat the last of these has spent money
without learning anything.

### 3.5 Cost ledger

Every API call is logged with provider, model, purpose, run, seed, token counts, list price, billed
amount, free-tier flag, latency and status. **Reported cost is tokens × list price regardless of what
was billed**: the cheap arm's free tier bills zero and a curve drawn against zero would make routing
look free, so the cheap arm looks more expensive than it was, never less. A hard **USD 20 cap** is
enforced in code with per-purpose sub-caps, and a call that would breach one is refused before it is
sent.

**A cost share divides by the strong call alone**, because always-strong never makes the cheap one
while a cascade pays `cheap + r·strong`. The third dataset's shares were corrected on this point
(Table N.0, Appendix A.5).

**Two price regimes, and the figures we report are the least favourable of the three.** The strong arm
ran on a batch API at half the token price (§3.3) and the cheap arm at standard price, so every share
here mixes regimes — and **the cheap provider publishes a 50% batch discount for this model too**,
which we did not take. Only the price *ratio* enters a share, so both arms at standard rates and both
at batch rates give **identical** like-for-like figures: **31.5%**, **96.4%** and **97.0%** against
**38.1%**, **103.1%** and **104.0%** as paid. The paid figures stay the main ones, each with its
like-for-like figure beside it. **No verdict moves.** **Appendix P.**

---

## 4. Experimental setup

**Metrics.** The primary metric is **step-exact accuracy**: the predicted step equals the labelled
step. Secondary ones are agent accuracy, step accuracy within ±1 (§5.7 (b)), recall@k, mean reciprocal
rank, abstention rate, dollars per run and escalation rate. Intervals are a **percentile bootstrap
resampling runs** (10,000 resamples, seed 42); paired comparisons use an exact **McNemar** test with
**Holm** correction over a family declared in advance (Appendix H).

**Pre-specified non-inferiority test.** Fixed before any test data was seen: the policy is
non-inferior to always-strong if the lower bound of the 95% interval on the accuracy difference is
above **−5 points**, at **no more than 50%** of always-strong's cost. At n = 184 only differences of
roughly 6–11 points are detectable, which is why the margin, the test and the correction were fixed
in advance and **unit-tested on synthetic data before any test result existed**.

**Baselines, including the four cue controls the two audits [20, 21] require**, plus both models on
both views — the **strong model on the filtered view being the published filtered-diagnosis
baseline** [17] this work compares against. **Appendix C.3** lists all of them and records the one cue
detector we **deliberately did not implement**.

**Seeds and budget** (§3.3, §3.5): three cheap seeds, one strong, USD 20 in code.

## 5. Results

> §5.1 and §5.2 are validation and training data; **§5.3–§5.6 are test-set results**, computed after
> the sets were opened and the policy frozen, **applied and never refitted**. The analysis plan was
> written and unit-tested on synthetic data before any test label existed.

### 5.1 The step scorer in domain, with cue controls (validation)

Validation split: 915 runs, 840 of them leak-free (§5.2). Every row is reported on both, from one code
path, so the two columns cannot drift (**Appendix C.1**, eleven rows at three widths). The frozen
scorer reaches **84.6 [82.2, 86.9]** recall@1 (86.4 leak-free), and three readings must appear beside
any quotation of it:

1. **The TF-IDF probe beats our scorer**, 90.5 against 84.6 with non-overlapping intervals, and 90.1
   against 86.4 leak-free where they still do not overlap. A bag of words over each step's text — no
   position, agent, embeddings or boosting — localises the decisive step better than the 44-feature
   ranker. **Our scorer's recall is therefore not evidence that it understands the failure.** Which
   words the probe reads is in Appendix C.2.
2. **Most of the recall survives with no text at all.** Position, agent and step-kind features alone
   reach 58.4, 69% of the full scorer's recall@1, so text is worth at most 26.1 points on top of
   trace shape — an upper bound, because position is itself a cue.
3. **Position alone is strong here, in one direction.** Always-last reaches 36.3 and always-first
   0.0, because this benchmark's label prior sits at relative position 0.975.

### 5.2 A label leak in the training benchmark (validation and train)

The literal string `'is_injected': True` appears in the step text both the scorer and the LLM arms
are shown: in two frameworks a step's content is a serialised turn list still carrying the injection
harness's flags. It affects **420 of 4,376 training runs (9.6%)**, **75 of 915 validation runs
(8.2%)** and **102 of the 943-run injected-fault test pool (10.8%)**, and in **100%** of those runs
the first flagged step **is** the labelled step.

**Both test sets, and the calibration set, carry zero flagged runs — by construction rather than by
luck**, so **no headline test number here can be contaminated by it**. We **do not strip the flag**,
and a second, weaker leak of the same family is known and **not** covered by it (§7, limitation 4).
**Appendix D** has the per-split table, the mechanism, what the flag is worth as an oracle, and why
reading that figure as inflation in our own numbers would be a mistake.

### 5.3 The escalation result on both test sets (frozen policy applied)

The test sets were opened under a decision committed **before any metric was computed**, and the
policy was frozen and tagged the day before. It is **applied, not refitted**: the probability comes
from the pinned coefficients, compared with the pinned threshold.

| | **in-domain test set** (n = 120) | **out-of-domain test set** (n = 184) |
|---|---|---|
| cheap model, filtered view | 75.8% [68.3, 83.3] at \$0.000762 | 23.4% [17.4, 29.9] at \$0.000892 |
| strong model, filtered view | 79.2% [71.7, 85.8] at \$0.005818 | 35.9% [28.8, 42.9] at \$0.006637 |
| **frozen cascade (τ = 0.80)** | **90.0% [84.2, 95.0]** at \$0.002216 | **33.7% [27.2, 40.8]** at \$0.006844 |
| escalation rate | 25% | 90% |
| cost as % of always-strong | **38.1%** | **103.1%** |
| the same, both arms priced alike (§3.5) | 31.5% | 96.4% |
| Δ accuracy vs always-strong | **+10.8 [+5.0, +16.7]** | **−2.2 [−4.9, +0.0]** |
| McNemar p (Holm-adjusted) | 0.0010 (0.0029) | 0.2188 (0.4375) |
| non-inferior (bound > −5)? | yes | yes |
| beats rate-matched random? | **yes**, 90.0% vs 76.7% [72.5, 80.8] | **no**, 33.7% vs 34.6% [32.6, 37.0] |
| oracle | 91.7% [86.7, 95.8] at 24% | 41.8% [34.8, 49.5] at 77% |
| **pre-specified criterion** | **PASS** | **FAIL** |

**In domain the policy does what the method was designed to do.** It is **10.8 points more accurate
than always-strong** — not merely non-inferior — at **38.1% of its cost** (31.5% priced alike),
escalating a quarter of runs and beating a rate-matched control by 13.3 points against a 91.7%
oracle. Beating always-strong outright is possible because the cheap model gets runs it misses.

**Out of domain it fails its own criterion, and the failure is informative rather than marginal.** It
escalates **90%** of runs, which buys **no saving at all** — 103.1% of always-strong as paid, 96.4%
priced alike, because a cascade pays the cheap call and then the strong one — while scoring 2.2 points
*below* it. **Which side of 100% it lands on depends on the price regime; that it is nowhere near the
50% the criterion requires does not.** It is technically non-inferior — the lower bound of −4.9 clears
the −5 margin — but **non-inferiority at essentially the full cost is not a result worth having**, and
the pre-specified precondition fails too: at a 90% rate a matched random control scores **34.6%**,
*higher* than the policy's 33.7%. **On this set the learned signals carry no evidence of working at
all**, and we report it as a null.

### 5.4 In domain versus out of domain

**Every system scores far lower out of domain.** The cheap model falls from 75.8% to 23.4%, the strong
model from 79.2% to 35.9%, the oracle from 91.7% to 41.8%, the scorer's recall@3 from 96.0% to 35.4%.
What the escalation result adds is narrower: **the policy transfers where its signals do.**

**The scorer out of domain, with the cue controls beside it.** Its **recall@1 is 5.5% [2.2, 8.8]**,
*below* the trivial **always-first-step** baseline at **11.0% [6.6, 16.0]**, and at k = 3 it reaches
35.4% against always-first's 36.5%, against 97.0% in domain. **Out of domain the scorer is
indistinguishable from, or worse than, baselines that read no text at all** — which is the claim the
published audits [20, 21] exist to catch, and ours does not clear it. **The scorer claims of §5.1 are
in-domain claims and we do not generalise them.** Contamination cannot explain it: the out-of-domain
set carries **no leak-marked runs at all** (Appendix C.1).

### 5.5 Trimmed versus untrimmed

Out of domain **9 of 184 runs (4.9%)** are trimmed and **not one is answered correctly**; in domain
none is. **This rules out the convenient assumption that trimming is harmless** (Appendix B.3).


### 5.6 A third dataset of real errors

On a further **400 human-labelled runs** (TrajErrBench [31], the τ²-bench [30] part), disjoint from
both earlier datasets and pre-specified before the first paid call, **the frozen router fails again in
the same expensive direction**. The 400 were split **120 calibration / 280 held out**, and the frozen
policy is tested on the **280**: routing worth **+0.29 [−1.44, +2.06]** points at **104.0%** of
always-strong's cost, which is 1.1 points less accurate for more money. **At the prices we paid** that
is dearer than the model it exists to avoid; priced like-for-like it is **97.0%**, so which side of
100% it falls on is a fact about our batch discount and not about the router (§3.5). A rule fitted on the calibration split reaches **+2.81 [+0.01, +5.59]** at
**77.3%** and is **not established** — below the 3.4-point effect 280 held-out runs could detect.
**Appendix N** carries the table, the pre-specification, every caveat and the five limits.

### 5.7 Five post-hoc checks on the pair, and two metrics §4 promised

> **Computed after all three sets were opened**, under a decision committed first. **Exploratory:
> nothing refitted, no frozen value moved, no §5.3 or §5.6 number changed.** Each check says what it
> does not show; **Appendices Q, R, S and T** carry them in full.

**(a) The gap between planted and real is itself measurable.** §5.3 and §5.6 report a pass here and a
failure there; the stronger claim is that the two differ by more than sampling noise. Routing value
against a rate-matched control is **+13.3 [+8.3, +18.0]** planted against **−0.9 [−3.2, +1.3]** and
**+0.3 [−1.4, +2.0]** real, and the contrasts are **+14.2 [+8.6, +19.5]** and **+13.0 [+7.6, +18.0]**
— **both clear of zero**. *Not shown:* which property of the sets does it.

**(b) The two secondary metrics §4 promises**, which no earlier results section reports for the
router. **A kinder metric rescues nothing:** in domain the router clears its control on both (**+6.9
[+3.0, +10.7]** within ±1, **+6.2 [+2.0, +10.4]** on agent); on **both** real sets **every** interval
holds zero.

**(c) What the data rules out.** The upper end of each interval bounds the largest routing gain still
consistent with what was measured: at most **+1.3 points** on one real set and **+2.0** on the other.
**The failure is not that the effect was too small to see.** *Not shown:* an upper bound is not a
proof of absence.

**(d) The same system on both sides.** The out-of-domain set's Hand-Crafted framework **is**
Magentic-One [1], so 47 planted runs can be set against 58 real ones with the framework held fixed:
**+8.9 [+1.5, +15.6]** against **−0.1 [−0.7, +0.4]**, the scorer's recall@3 falling **89.4% → 18.2%**
on that one framework. *Not shown:* length (median 6 steps against 32), task mix, annotation
procedure and fault origin still vary together, so **a framework effect ALONE cannot explain the
gap** — one confounder removed out of at least four, which is weaker than ruling the framework out.

**(e) How early it showed.** A label-free rule watching only the escalation rate (§6.5) would have
halted both real runs at **n = 5**, the earliest prefix it allows, in **100%** of 10,000 random run
orders, firing on the planted run in **0.8%**; the labelled rule fires at most **0.7%** at any prefix
to 150. *Not shown:* the rate rule is blind to a router that escalates the wrong runs at the right
rate.

---

## 6. Why it failed out of domain

> **Everything here was computed after the test sets were opened and the headline was known. None of
> it was pre-specified, none revises the policy, the threshold or the margin, and no §5 number
> changes.** It is a diagnosis, not a result.

### 6.1 The threshold is not the problem

Swept across the whole pre-specified grid, the best threshold out of domain scores **35.9%** — just
always-strong — while accuracy stays nearly flat and cost climbs steeply. **No threshold recovers the
result**, which is more useful than if some other value had worked: the problem is the signal, not
where the line was drawn. In domain the frozen threshold sits on a broad plateau, at the best
accuracy anywhere on the grid (Appendix F.2).

**The policy's own confidence is the symptom:** its median is **0.925 in domain** and **0.389 out of
it**, so the frozen threshold of 0.80 sits above almost the entire out-of-domain distribution. **A
threshold calibrated where the model is usually confident becomes an escalate-everything rule where it
is usually not.**

### 6.2 One upstream shift we can measure: where failures occur

The guilty step falls in the **last third** of the log for **69.7%** of validation runs and 66.7% of
the in-domain test set — but out of domain **45.3%** are in the **first** third and only 23.8% in the
last, and the logs are longer (median 10 steps against 6). For a ranker whose features include step
position that is close to an inversion of the pattern it was fitted to. **It explains the scorer's
collapse, not the policy's failure**: §6.3 shows the four signals that never touch the scorer fail to
transfer too.

### 6.3 Held to the same escalation rate, the policy does not beat chance

The obvious repair is to drop the five scorer-derived signals and route on the cheap model's own
confidence; fitted with the same estimator, settings, cross-fitting and selection rule, that policy
scores **23.9%** out of domain (9.8 points *below* the frozen policy) and **79.2%** in domain, so
dropping the scorer is not a repair. **The 9.8-point gap is not evidence that the scorer signals
carry information out of domain** (Appendix A.5): the two policies escalate **20.1%** and **89.7%**
there, and the strong arm is 12.5 points better than the cheap one, so the higher-escalating policy
wins whether or not any decision is informative.

We therefore repeated §4's random-escalation control at **every** one of the 101 thresholds, matched
to each point's realised rate over 1,000 draws (**Appendix F.1** has all four rows).

**Out of domain the frozen policy clears its matched control at 0 of 101 thresholds**, and so does the
no-scorer variant: **both are at or below chance once the rate is fixed.** Held to the same 37
escalations their accuracy is **identical** (23.9% each, paired **+0.0 [−2.2, +2.2]**), both below the
25.9% a coin flip returns. **In domain the policy clears its control at 71 of 101 thresholds**
including the frozen one, and beats the no-scorer variant by **+9.2** at a matched 28 escalations —
so the in-domain win is a win of the *choice* of runs, not of the rate.

**What this settles, and what it leaves open.** Because the no-scorer variant is *also* at or below
its control, **the scorer's collapse is not established as the cause**: the four signals that never
touch it do not transfer either. **The supportable claim is that the escalation signal set as a whole
did not transfer**, with the step scorer the one component we quantified. Attributing the failure to
the scorer alone would repeat the mistake this section was written to correct.

### 6.4 Four further findings, moved to the appendix

**The confidence is inverted on the target that matters.** The probability is fitted to rank "cheap
answer is correct", but escalating only pays where the **strong model is right and the cheap one
wrong** — and out of domain its AUROC on that second target is **0.624** [0.527, 0.721], the whole
interval on the wrong side of 0.5. **It spends its escalations on the runs least likely to benefit**,
which is a mechanism for landing *below* a random control rather than level with it. **Appendix U.1.**

**There was something to find, so it is a targeting failure.** A perfect oracle reaches **41.8%** out
of domain, and the frozen policy's *own* 33.7% was attainable by escalating **10.3%** of runs at 23.8%
of always-strong against the **89.7%** and 103.1% it spent — **identical accuracy for 4.3× the
money.** The ceiling is the benchmark: no policy reaches the **107 of 184 runs wrong under both
models**. **Appendix U.2.**

**The shift bites one stage earlier as well.** The guilty step is inside the filtered view for 96.7% of
in-domain test runs but only **65.7%** out of domain, so about a third of that set was unanswerable
before either model was called; on the full log the strong model's accuracy moves **−2.2 points
[−7.6, +3.3]**, an interval spanning zero. **Appendix I.**

**A scorer fitted inside the out-of-domain corpus ranks its guilty steps far better** — **30.7% [±1.4]
recall@1** against the frozen scorer's **5.5%**, *below* a uniform ranking's 9.5%, so the frozen
ordering is actively misleading rather than uninformative. **It is cross-validated on a test set we
had already opened and does not isolate "injected versus natural".** **Appendix J.**

---

### 6.5 A rate-only rule, and the finding that deflates our own claim

Two further results read **no label at all** and are post-hoc like the rest of §6; **Appendix K.4**
has both in full. **(a) A cost limit follows from the two prices alone**: a cascade costs
`cheap + r·strong` and always-strong costs `strong`, so the **half-cost rate is 37.0%**, above which
the policy has already failed §4's cost criterion whatever its accuracy — **knowable from the
escalation rate before a single label is read** (§5.7 (e)). **(b) The learned policy reduces to one
signal.** Escalating iff the cheap arm's step disagrees with the scorer's top step — one binary
feature, no fitting — makes **the same decisions as the frozen nine-signal policy on all 120
in-domain test runs and on 180 of 184 out of domain**. **The in-domain win is reproducible with no
fitting at all**, which is why §1.3 no longer claims the learned policy as a contribution.

## 7. Limitations

> **Every limitation this study has is listed here. The supporting numbers for 1, 1b, 2, 4, 7, 8 and 9
> are in Appendix M**, which is elaboration rather than additional limitations — nothing in it is a
> caveat this section does not state.

**1. The headline result does not transfer, and this is the central limitation.** Every cost-saving
claim here is an **in-distribution** claim: the in-domain win did not survive either move we could
test. §6's diagnosis is **partial** — a policy stripped of every scorer-derived signal fails out of
domain too, so **we cannot say which part of the signal set is responsible.** The obvious next study,
fitting on a calibration set drawn from both sources and freezing again, is new work with a new
pre-specification, and we deliberately did not do it: refitting the threshold after reading the test
sets would destroy what makes the rest of this paper checkable. **It also has nowhere clean to be
run** (Appendices L, M.5).

**1a. Three test sets is still a weak basis for a claim about shift.** They establish that transfer
*can* fail and suggest a mechanism; they cannot characterise *when* it fails or which benchmark
properties predict it. "Escalation policies inherit the shift of their signals" is a hypothesis
supported here by two cases, not an established rate.

**1b. A third of the out-of-domain set was unanswerable by any of our systems, and we did not know
that when we designed the comparison.** The always-strong baseline every non-inferiority test is
measured against is capped at roughly 65.7% there (§6.4). We report the set whole rather than
restricting to the answerable subset. **A pipeline that filters before diagnosing should report this
visibility rate as a matter of course, and we did not plan to** (Appendix M.6).

**2. Injected faults, not natural ones, in the training data**, and nothing trained on
replayed-and-injected failures is guaranteed to transfer to failures that happen on their own. **We
tested the nearest available remedy and it did not work**, and **it also does not separate the
fault's origin from the corpus**. **The limitation stands, unresolved** (Appendix M.1). **The benchmark
also accepts a second step where we score one, on 9 of Test B's 120 runs: counting either lifts the
cheap arm 2.5 points and leaves the router, the criterion and every verdict unchanged (Appendix O).**

**3. A label leak, and what it does and does not do.** It did **not** inflate our scorer's recall
(§5.2). But **the LLM arms see the marker too**, so a validation-split arm answer on an affected run
may be a read rather than a diagnosis; and **the residual risk is in training, not evaluation** —
both models were *fitted* on data containing it, and refitting on a leak-free split is not done here.

**4. Length and position artefacts, and nameable surface cues.** A length-only model reaches 62.8%
recall@1 and position alone 36.3%, so **most of what the scorer knows is trace shape** — the
regularity fault injection creates. Three of the eight cue groups we could name are properties of the
data rather than of the failure, including a harness-written annotation our leak flag does not cover,
and we state that rather than correct it (Appendix M.7).

**5. The filtered view is not a cost lever on these benchmarks.** It was expected to remove a large
share of the prompt and measurably does not (§3.2), so **any cost result here comes from routing**.

**6. Strong-model non-determinism with one seed.** Thinking cannot be disabled, so its output is not
deterministic, and one seed cannot separate run-to-run variance from a real difference.

**7. Provider rate limits shaped the experiment, and changed part-way through.** The cheap model ran
on a free tier for most of the study, so three seeds took weeks of calendar time. The **7,500-token
prompt cap exists because of that tier's per-minute limit**, not because of any methodological
choice, and it is frozen into every result; the **client-side rate limiter was the one frozen value
amended mid-study** (Appendix A.3, M.2).

**8. One strong model, and a second cheap model that answers only half the question.** A larger model
of the **same family and provider** is a better diagnoser on its own and **changes neither verdict**,
so **a bigger cheap model does not rescue the transfer failure** — but both are `openai/gpt-oss-*` on
one provider, so the **choice** of cheap model is untested, as is a second strong model. Appendix M.3.

**9. Small evaluation sets, and a 100-run calibration set carrying more weight than its size.**
**Everything frozen rests on 100 calibration runs**: nine coefficients, a threshold from a 101-point
grid, and the comparison against the random control. **We cannot separate "fitted on too little data
to transfer" from "the signal does not transfer"**, and we did not test it. Appendix M.4 adds the
inter-annotator figure that bounds exact-step accuracy itself.

**10. No novelty guarantee.** The gap claim rests on a literature search made in December 2026, and
the field moves weekly — fast enough that three of this paper's own claims did not survive it
(Appendix A.5).

## 8. Conclusion

We asked when a cheap model is enough to attribute a multi-agent failure, and answered with a policy
frozen before the answer could influence it. **The answer depends entirely on whether the signal
transfers, and ours did not.**

**A third dataset answers the question the pair raises.** Applied unchanged to the **280 held-out runs**
of a 400-run benchmark disjoint from both earlier ones — the other 120 were its calibration split —
the frozen policy **fails again**: 90.0% escalation, 104.0% of always-strong's cost as paid, 1.1 points
below it, +0.29 [−1.44, +2.06] points of routing value. **Two separate sets of real errors, two
failures of the same frozen artefact — what did not transfer is this frozen policy, on these three
benchmarks, and we do not claim more than that.** That benchmark has **one agent with tools and a simulated user, not a
multi-agent team**, so the claim it supports is about step attribution only. A rule fitted on its own
calibration split does better at three-quarters the cost (+2.81) and **still cannot be established** at
280 runs, the effect being smaller than the test was powered to detect. **Local tuning moved the
number in the right direction and proved nothing** — weaker than "it repairs the router", and the
only claim the data supports.

**In distribution, cheap is usually enough and the saving is large.** Escalating a quarter of runs
reached 90.0% [84.2, 95.0] against always-strong's 79.2% [71.7, 85.8] at 38.1% of its cost, 31.5%
priced alike (§3.5) — more
accurate *and* cheaper, beating a rate-matched random control by 13.3 points and clearing it at 71 of
101 thresholds. **Out of distribution the same artefact failed its own criterion, in the most
expensive direction:** 90% escalation, 103.1% of always-strong's cost (96.4% priced alike), 2.2 points below it, and no
threshold at which it beat the matched control. It cleared the non-inferiority margin on a
technicality while delivering no saving — **non-inferiority alone is not a result; a cost-aware
method must clear a cost bar too**, and ours was written in so this case could not be reported as a
success.

**The diagnosis is post-hoc and partial, and both words matter.** The scorer collapses from 96.0% to
35.4% recall@3, the policy's confidence falls from a median of 0.925 to 0.389, and on the only target
that decides whether escalating pays its confidence is **inverted** out of domain — it escalates the
runs least likely to benefit. But dropping the scorer signals neither repairs the failure nor makes
them informative: held to the same rate the two policies are indistinguishable and both sit below
chance. **What we can show is that the signal set as a whole did not transfer**, not which part is
responsible. **An escalation policy is a claim about which runs are hard, and it is exactly as
portable as the signals behind that claim.** Validate a router on the target distribution, and price
it there too.

**Three findings carry forward independently.** A **label leak** — `'is_injected': True` inside the
step text of 9.6% of our training split and 8.2% of validation, always on the labelled step, which
anyone using this benchmark should check for. **Our step scorer is beaten by a TF-IDF probe in domain
and by a trivial first-step rule out of domain.** And **trimming is not free**: the 9 out-of-domain
prompts over the provider's cap scored 0 of 9.

**What we deliberately did not do.** We did **not** refit the threshold after reading the test sets:
doing so would have converted every pre-specification claim here into a story about what we found
afterwards, and the value of the negative half rests entirely on it having been impossible to tune
away.

# Appendix

## A. Protocol deviations, disclosed in full

**Every deviation from our own pre-specified protocol is listed here. The main text points to this
appendix from §3.4 and from limitation 7.** Each entry states what the rule was, what was done
instead, when, why, and the objection against it.

### A.1 The operating-point selection rule was amended before the freeze

Two of our own frozen documents specified the policy's operating point differently, and on the real
calibration data they selected different points. The system specification's rule takes the
**cheapest** threshold whose calibration accuracy is at least 90% *of* the strong model's; the
project's master specification defines success as **non-inferiority** — the lower 95% bound of the
difference against always-strong above −5 points — at **no more than 50%** of always-strong cost.

With the strong model at 82.0% on the calibration set, the 90%-of-strong floor is **73.8%**, and the
cheap model alone scores **75.0%**. The cheapest qualifying threshold is therefore **0.00**, which
escalates nothing. That point is not an escalation policy at all — it is identical to the
always-cheap baseline — it makes the rate-matched random control identical to the policy by
construction at a 0% rate, and its difference against always-strong is **−7.0 points [−16.0, +2.0]**,
a lower bound far below our own −5-point margin. The same pre-specified grid already contained a
passing point: the post-call cascade at **0.80**, scoring **87.0%** at **43%** of always-strong cost
with a difference of **+5.0 [+0.0, +10.0]**.

We resolved the conflict in favour of the master specification and **pre-specified the amendment
before freezing**: the operating point is the most accurate threshold at ≤ 50% of always-strong cost
that also beats the rate-matched random control, and **if none qualifies, nothing is frozen** — the
rule has no "pick something anyway" fallback. Three things make this a disclosure rather than a
result-driven choice, and a reader should check all three:

1. **No test label had been read** when the decision was recorded. The amendment is dated in the
   decision log's version history *before* the policy-freeze tag, and every test-set metric was
   computed after it.
2. **Nothing was refitted.** The logistic model, its signals and coefficients, the fit seed, the
   5-fold cross-fitting and the threshold grid are unchanged, so both operating points existed on
   disk before the rule changed.
3. **Both rules and both policies are reported.** The superseded rule picks a threshold of **0.00**,
   which escalates nothing and is *identical to the always-cheap baseline by construction*:
   **−3.3 [−12.5, +5.8]** in domain and **−12.5 [−19.6, −5.4]** out of it against always-strong
   (moved from §5.3 on 28 Dec 2026, unchanged). So both results are recoverable from the paper
   itself.

**The objection, stated plainly: a selection rule changed after seeing calibration numbers is a
weaker pre-specification than one never changed at all**, and the reason it was changed is that the
original rule's choice failed the project's own definition of success on data the policy was fitted
on.

### A.2 A test-set metric was computed by accident, before the freeze

Our protocol withholds every test-set metric until the policy is frozen. In December 2026 that rule
was broken by accident, and we record it here rather than leave it to be discovered.

Regenerating an early cost report for an unrelated wording change ran a query that selected an
arm's stored predictions **with no filter on split**, under a section heading reading "prompt-dev
accuracy". The heading had been true when prompt development was the only populated split; once the
strong model had run on both test sets, the same query silently scored them — 250 runs for the cheap
model and 434 for the strong one — and printed step and agent accuracy for both. The regenerated
file was reverted and never committed.

**No number from it appears in any report, commit, tag or version of this paper, and no modelling,
threshold or reporting choice was made with those figures in view**: the operating-point rule, the
non-inferiority margin and the statistics protocol were all fixed in the decision log weeks earlier
and are unchanged. The query is now scoped to the split it claims, and four regression tests pin it
by storing a *correct* prediction on each test split and a *wrong* one on prompt development, so a
recurrence would *raise* the reported figure rather than leave it unchanged.

### A.3 One frozen value was amended — the client-side request rate

Our freeze pins the client-side pacing limit together with the prompt hash, so that a reported
result always names the conditions it was produced under. It was frozen at the cheap provider's
free-tier limit of **8,000 tokens per minute**. When a measured tier change took effect (250,000
tokens per minute and 500,000 requests per day, read from the provider's own rate-limit headers),
the frozen figure no longer described the account it was frozen to describe, and at 8,000 the pacer
allowed roughly one call per minute — about **40 hours** for the remaining cheap-model calls. We
amended that one value and changed nothing else.

Raising it first caused the freeze check to **refuse every arm run**, which was the correct
behaviour: the pacing limit is inside the freeze. It was amended because of what the value is — a
**client-side delay between requests**, which can change *when* a request is sent and cannot change
the prompt, the schema, the output budget, or any returned token. In particular the **prompt cap
did not move**: it stays at 7,500 metered tokens, pinned independently in the trimming module, so
every prompt sent after the amendment is byte-identical to the prompts answered before it, and new
predictions remain comparable with stored ones. The amendment is recorded inside the freeze file
itself with its old value, new value and date, and tagged as a new freeze version with the original
tag left in place, so both states remain checkable.

**The objection stands and we state it: a freeze that can be amended is weaker than one that
cannot.** What limits the damage is that the amended quantity provably cannot move a result, that no
test label had been read when it was amended, and that the two tags let a reader verify both claims
rather than take them on trust.

### A.4 What was pre-specified, and where

**What "pre-specified" means in this paper, in full** (moved from §1.1 on 1 January 2027). The plan,
the success criterion, the statistics protocol and the operating-point rule were fixed in our own
**version-controlled decision log** and dated before any test label was read, but **not lodged with
an external registry** — so a reader is asked to trust a repository's commit history rather than a
third party's timestamp. We write **pre-specified** rather than *pre-registered* for exactly that
reason, a checker fails the build if the stronger word appears anywhere in the paper, and **every
amendment is recorded in this appendix** rather than summarised.

The statistics protocol, the non-inferiority margin, the operating-point rule (as amended by A.1,
before any test label was read) and the decision to withhold all test-set metrics until after the
policy freeze were all fixed in a dated decision log before any test set was touched, and each is
dated in that file's version history. The analysis code was written and unit-tested on synthetic
data before the test results existed.

### A.5 Corrections to our own earlier claims

**Every claim this paper has withdrawn or corrected about itself is here**, moved out of the main text on 1 January 2027 to make room for the sections the author writes himself and for the labelling result. **Nothing was dropped**: each entry names the section it belonged to, what was claimed, and what replaced it. A limitation, a negative result and a protocol deviation are **not** in this appendix — §7 and Appendix A keep all three in full.

* **§3.1, the out-of-domain set's provenance.** An earlier draft described it, as the literature
usually does, as drawn from one web-research suite. **21.8% of its questions are verbatim
development-split tasks of AssistantBench [29]**, a second public web-browsing benchmark. No number
in this paper changes, but what counts as a *fresh* out-of-domain set does, and §7's first limitation
now says so.

* **§3.5, the cost basis.** The third dataset's cost shares were first computed against `cheap + strong` rather than against the strong call alone, and every one of them was too low: the frozen policy was published at **91%** of always-strong when it is **104.0%**, and the locally fitted rule at **68%** when it is **77.3%**. "Less accurate *and* barely cheaper" was withdrawn and replaced by "less accurate and, at the prices we paid, more expensive". No accuracy, interval, difference or verdict depended on the denominator, and re-running the analysis reproduced every other figure unchanged. Table N.0 carries the correction; a checker now tests the basis of every cost share in this paper.

* **§6.3, the no-scorer gap.** An earlier draft of this paper read the 9.8-point gap between the frozen policy and the no-scorer variant as evidence that the scorer-derived signals carry information out of domain. **That reading is withdrawn.** Held to the same escalation rate the two policies are indistinguishable (23.9% each, paired +0.0 [−2.2, +2.2]) and both sit below the 25.9% a coin flip returns, so the gap is what moving a random rule from 20.1% to 89.7% buys and not what choosing well buys.

* **§1.2, the priority claims.** An earlier version of this paper claimed that no published study routes between a cheap and a strong judge for failure attribution, that none reports accuracy per dollar for it, and that this was the first such study. **All three are withdrawn.** [34] publishes a cheap-judge-to-strong-judge cascade on the same natural-failure benchmark, with a random-gate comparison at equal call budgets and a gate threshold fixed before any judge result existed. We claim no priority, and a checker fails the build if any of the three phrasings returns.

* **§5.3, the superseded selection rule.** The operating-point rule this study began with would have shipped **always-cheap** as the headline and failed the project's own criterion on both test sets. Appendix A.1 gives its thresholds and both intervals; the amendment was recorded before any test label was read and nothing was refitted.


Listed because the main text reflects the corrected versions and a reader of an earlier draft should
know what changed.

- **"The scorer signals carry information out of domain."** Withdrawn. It rested on a comparison
  between policies escalating 20.1% and 89.7% of runs; held to the same rate, both are at or below
  chance (§6.3).
- **"A third of the out-of-domain set was unanswerable, which caps the result."** The ceiling is
  real but is not the binding constraint: the full-log strong model, able to see everything, still
  reached only 38.0% (§6.4).
- **"The out-of-domain set is drawn from one web-research suite."** Withdrawn, and the full
  correction now lives here rather than in §3.1 (moved 28 Dec 2026 to keep the main text inside its
  budget; nothing was dropped). The set is not only that: **31 of its 142 distinct questions
  (21.8%), covering 56 of its 184 runs (30.4%), are verbatim tasks from the development split of a
  second public web-browsing benchmark, AssistantBench [29].** It changes no number in this paper —
  the set is held out and the training corpus is measurably clean of both splits of that benchmark
  (0 verbatim matches, maximum cosine 0.251) — but it changes what counts as a *fresh*
  out-of-domain set (§7, limitation 1).
- **"20% of out-of-domain prompts are trimmed."** A pre-measurement estimate; the measured figure is
  4.9% (§5.5).
- **"Scorer v2 shows the training source is the cause."** First softened to "consistent with",
  because changing the training corpus also changes log length, agent count, format and harness.
  **Now withdrawn**: a scorer trained on an outside corpus that includes natural failures reaches
  9.9% recall@1 here against a 9.5% uniform ranking, so the remedy did not work (Appendix K.2).
- **"And so the corpus, not the fault's origin, is what the transfer failure turns on."** Written
  into an earlier draft of Appendix K.2 as the conclusion of that same experiment. **Withdrawn, and
  the correction is ours rather than a reviewer's:** the outside corpus is **majority-planted** —
  482 of 697 training runs injected against 215 natural — so what changed between the two scorers
  was *natural failures added to a planted corpus*, not one fault origin swapped for the other, and
  the corpora differ in log length, agent roles, task mix and harness as well. **The experiment
  does not separate origin from corpus in either direction**, and no claim in this paper now says it
  does.

## B. Scorer configuration, and the two measurements behind the prompt cap

### B.1 Why the cap is 7,500 metered tokens, and why it is not sufficient

Over 28 successful calls the provider's own prompt-token count equalled our local estimate **plus
exactly 276, with zero variance**, which is what makes a local cap enforceable at all. The cap
cannot by itself prevent a rate-limit refusal, however, because the limit is a **rate**: two
trimmed, under-cap prompts were still refused with the provider counting 8,301 and 8,111 tokens — an
excess over our estimate of 843 and 1,026, which is *not* constant. A per-minute refusal is
therefore retried as the rate limiting it is, while a request that exceeds the limit on its own is
treated as permanent.

### B.2 Model and features

LambdaRank gradient-boosted ranker, one query per run. 44 features: position (6: index, relative
position, run length, is-first, is-last, steps-remaining), agent (5), step kind (3), text statistics
(7: character and line counts, length relative to the run median, digit count, question marks,
hedging and negation word counts), rule flags (3), semantic (20: four cosine similarities against
the task, the final step, the previous step and a novelty term, plus 16 principal components of
static sentence embeddings). Principal components and scaler fitted on the training split only.

Hyperparameters from an 8-point grid (2 × 2 × 2 over leaves, learning rate and minimum child
samples) with early stopping on validation NDCG@3. Selected: **31 leaves, learning rate 0.05,
minimum child samples 30, stopping at iteration 178.** Training takes 24 s on a laptop CPU, no GPU.

### B.3 The filtered view, the prompt and the trimming rule

The filtered view contains the task, the agent list, the first step, the top-scored steps each with
their immediate neighbours, and the final step; omitted spans are replaced by a marker line and
**steps keep their original indices**. The number of steps kept is **relative to the run's length**,
`k = max(2, ceil(0.10 × n_steps))`, because a fixed width is wrong across these datasets: the
natural-failure set's hand-crafted subset has a median of 32 steps against a median of 6 in the
injected-fault validation split, so a fixed `k = 2` would keep 38.6% of a typical injected-fault
trace and 8.3% of a natural one.

The prompt asks for one JSON object naming the guilty agent, the decisive step, an error family and
a self-reported confidence, with few-shot examples drawn **only from the training split**. Over-cap
prompts are trimmed by dropping the steps farthest from the top-scored set first, protecting those
steps, inserting `[trimmed N steps]` markers and keeping original step numbers.

**What trimming costs, in full (moved from §5.5 on 28 Dec 2026 to keep the main text inside its
budget; nothing was dropped).** Out of domain **9 of 184 runs (4.9%)** are trimmed, and the frozen
policy scores **35.4% [28.6, 42.9]** on the 175 untrimmed runs against **0.0% [0.0, 0.0]** on the 9
trimmed ones: **not one trimmed run is answered correctly.** In domain no run is trimmed. Nine runs
cannot carry an interval worth quoting and we claim none — a 95% bound on 0/9 reaches roughly 28% on
its own — but **it rules out the convenient assumption that trimming is harmless.** The prompt cap
that forces the trimming is a provider limit rather than a design choice (§7, limitation 7).

### B.4 The nine escalation signals

The **pre-call** policy may read only the five signals available before the cheap call is paid for:
the scorer's top-1 probability, its margin, its entropy, the run length and the agent count. The
**post-call (cascade)** policy may read those plus four more that exist only once the cheap answer
is in hand: whether that answer matches the scorer's top step, the distance between the two, the
cheap model's self-reported confidence, and whether it abstained. **Five of the nine depend on the
step scorer**, which is what §6.3 is about.

## C. In-domain baselines in full, and the cues the probe reads

### C.1 Full baseline table

Validation split, 915 runs of which 840 are leak-free. Recall@k averaged over runs, percentile
bootstrap 95% CI over runs (10,000 resamples, seed 42). `k_rel` is the production filter width.

| row | recall@1 (all) | recall@1 (leak-free) | recall@3 (all) | recall@3 (leak-free) | recall@k_rel (all) | recall@k_rel (leak-free) |
|---|---|---|---|---|---|---|
| position prior | 37.1 [34.0, 40.2] | 40.4 [37.1, 43.6] | 75.8 [73.1, 78.6] | 74.5 [71.5, 77.5] | 65.1 [62.0, 68.2] | 67.5 [64.2, 70.6] |
| random order | 20.4 [17.8, 23.0] | † | 59.4 [56.3, 62.6] | † | 38.8 [35.8, 42.0] | † |
| rules + position prior | 38.1 [35.0, 41.2] | 40.5 [37.2, 43.7] | 76.4 [73.5, 79.1] | 75.1 [72.1, 78.1] | 65.1 [61.9, 68.3] | 66.9 [63.8, 70.0] |
| always-first step | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 36.9 [33.8, 39.9] | 31.2 [28.1, 34.3] | 12.0 [10.0, 14.2] | 8.6 [6.7, 10.5] |
| always-last step | 36.3 [33.2, 39.4] | 39.6 [36.2, 42.8] | 75.8 [73.1, 78.6] | 74.5 [71.5, 77.5] | 65.1 [62.0, 68.2] | 67.5 [64.2, 70.6] |
| length-only ranker | 62.8 [59.7, 65.9] | 64.6 [61.4, 67.8] | 88.5 [86.4, 90.6] | 87.5 [85.2, 89.6] | 81.7 [79.2, 84.2] | 80.9 [78.3, 83.6] |
| scorer without text features | 58.4 [55.1, 61.7] | 59.1 [55.8, 62.3] | 87.2 [85.0, 89.3] | 86.1 [83.7, 88.3] | 81.5 [79.0, 83.9] | 79.9 [77.0, 82.5] |
| label-leak detector | 45.3 [42.1, 48.5] | 40.4 [37.1, 43.6] | 76.6 [73.7, 79.3] | 74.5 [71.5, 77.5] | 70.1 [67.2, 73.1] | 67.5 [64.2, 70.6] |
| logistic-regression scorer | 62.9 [59.7, 66.0] | † | 89.6 [87.5, 91.6] | † | 82.9 [80.4, 85.3] | † |
| **TF-IDF + logistic regression** | **90.5 [88.5, 92.3]** | **90.1 [88.1, 92.1]** | 97.6 [96.5, 98.6] | 97.4 [96.2, 98.5] | 96.3 [95.0, 97.5] | 95.9 [94.5, 97.3] |
| **full scorer (frozen)** | **84.6 [82.2, 86.9]** | **86.4 [84.0, 88.7]** | 97.0 [95.8, 98.1] | 96.8 [95.5, 97.9] | 94.7 [93.2, 96.2] | 94.3 [92.7, 95.7] |

† Two rows come from outside the two-column code path, so no leak-free figure exists for them.
Marked rather than estimated.

On the 100-run calibration set the same ordering holds with wider intervals: full scorer 85.0 [78.0,
92.0], TF-IDF 81.0 [73.0, 88.0], text-free 65.0 [56.0, 74.0], always-last 21.0 [13.0, 29.0].

### C.2 Which words the TF-IDF probe reads

Because §5.1's first reading requires knowing what the cue *is*, we inspected the probe's strongest
coefficients on the leak-free validation subset (840 runs, 6,292 steps), excluding the leak bigrams
of §5.2. The top 30 n-grams fall into eight groups.

The largest is a **reasoning frame** — `thought ll`, `thought to`, `thought since`, i.e. the trace
printing "Thought: I'll …" — which marks a step as *having a written rationale at all* rather than as
being wrong (`thought since`: 4.6% of decisive steps against 0.0% of others, lift 127). Next come
**justification connectives** (`since`, `so`, `already`) and **conclusion verbs** (`yields`,
`suggestion`, `identified`). The cleanest signal in the table is **stated confidence**: `confident`
and `am confident` occur in 7.0% of decisive steps and in **none** of the 5,453 others, so declaring
certainty predicts being wrong.

Three groups are framework- or task-specific and cannot be expected to transfer: **agent names**
(`websurfer`), **domain tooling** (`df`, `code web_search`) and a **harness-written annotation**
(`repetitive loop`, from observation text the generator itself labelled — the second, weaker leak of
§5.2). **Six of the 30 terms are function words** (`the`, `that`, `in`) whose large coefficients come
with lift ≈ 1: with sublinear term frequency the fit compensates for small dense values, so a
coefficient ranking without occurrence counts would have reported the regulariser as a finding.

### C.3 The baseline inventory

| baseline | what it is |
|---|---|
| position prior | steps ranked by distance from the label position learned on train |
| random order | random order within a run, seeded |
| rules + position | first tool-error step, else first exact-duplicate step, else the position prior |
| always-first / always-last | the two trivial position rules the audit literature calls for. The study that reports always-last at 67–96% elsewhere **links that range, in its own abstract, to how the labels were written**, so it is a claim about label construction as much as about benchmark difficulty; here always-last reaches 36.3 in domain and 3.9 out of it |
| length-only | the same ranker on three length features only |
| text-free scorer | the scorer with all 30 text-derived features removed, keeping the 14 position, agent and step-kind features |
| TF-IDF + logistic regression | a step classifier over each step's text, fitted on the training split only: 1-2 grams, sublinear term frequency, minimum document frequency 3, 50,000 features, balanced class weights |
| label-leak detector | a grep for the leaked string (section 4.2) |
| cheap / strong model, full log | the two LLM arms on the whole trace |
| cheap / strong model, filtered view | the two LLM arms on the filtered view; the strong one is the published filtered-diagnosis baseline |

**Every baseline above is a ranking over a run's steps, measured with the same recall code and the
same bootstrap as the scorer** (moved here from §4 on 28 Dec 2026, unchanged).

**One cue detector is deliberately not implemented.** The audit we draw the cue controls from states
only *that* a "reasoning stops here" cue exists and that a TF-IDF classifier exploits it; it does
not define the cue's surface form, the window it is measured over, or the decision rule. Building a
detector from that description would mean inventing a method and attributing it to that paper. It is
recorded as pending.

## D. The label leak, per split

**What the flag is worth as an oracle, and what that figure is not** (moved from §5.2 on 1 January
2027). A grep for one fixed string is a **perfect** oracle on the slice it marks, worth **+8.2 points
over the position prior** on validation. ⚠️ **That figure measures the oracle, not inflation in our
own numbers.** §5.1's leak-free column answers the inflation question directly and the answer is none:
the scorer *gains* +1.8 points when the flagged runs are removed. An earlier draft of this paper
wrote that "up to 8.2 points of the scorer's recall is attributable to one string", which is the
confusion this paragraph exists to prevent; a checker fails the build if that phrasing returns.

| split | runs | runs carrying the flag | first flagged step **is** the labelled step | share |
|---|---:|---:|---:|---:|
| train | 4,376 | 420 | 420 (100%) | 9.6% |
| validation | 915 | 75 | 75 (100%) | 8.2% |
| injected-fault test pool | 943 | 102 | 102 (100%) | 10.8% |
| calibration set | 100 | 0 | — | 0.0% |
| prompt development | 30 | 0 | — | 0.0% |
| **in-domain test set** | 120 | **0** | — | **0.0%** |
| **out-of-domain test set** | 184 | **0** | — | **0.0%** |

**Why the test sets are clean by construction rather than by luck.** The out-of-domain set is a
different dataset with natural failures and no injection harness; the in-domain set is the
*multi-agent* sample, and every run in the two affected frameworks is single-agent, so those
frameworks are structurally excluded from it. **The leak touches training and validation data only.**
We report it for all splits anyway, because the flag is a string match over text the model is shown
and reads no label at all — knowing whether an *input* is contaminated is not a test-set metric, and
not knowing would have been the worse failure.

The precision is 100%, not approximately: every flagged run carries the flag on the labelled step
and on no earlier step. The leak was found by printing the TF-IDF probe's strongest coefficients,
two of which were the bigrams `is_injected true` and `true is_replayed`. It is distinct from the
surface cue the audit literature describes: that is a stylistic regularity left by injection, and
this is the ground-truth label inside the input.

**Why the flag is left in place** (moved from §5.2 on 28 Dec 2026, unchanged). Stripping it would
alter the text a frozen prompt renders and invalidate completed, paid-for strong-model runs — to
correct a contamination neither test set has.

## E. Headroom for escalation (calibration set, exploratory, nothing frozen)

The 100-run calibration set, cheap model against strong model on the full log, priced at ledger list
prices. All 100 runs are leak-free. **Exploratory: no threshold is frozen and these are the
full-log arms, not the filtered pair the policy chooses between.**

| policy | step accuracy | escalation rate | $ / run | % of always-strong |
|---|---|---:|---:|---:|
| always-cheap | 76.0 [67.0, 84.0] | 0% | $0.000848 | 13.3% |
| always-strong | 85.0 [78.0, 92.0] | 100% | $0.006368 | 100.0% |
| oracle | 91.0 [85.0, 96.0] | 24% | $0.002173 | 34.1% |
| random @ 24% | 78.0 [70.7, 85.1] | 24% | $0.002173 | 34.1% |

The strong model costs **7.5×** the cheap one per run and the gap escalation has to work with is
**9.0 points**. The oracle reaches 91.0% at 34.1% of always-strong cost — 6.0 points *above*
always-strong, because the cheap model gets some runs the strong model misses. **At n = 100 the
oracle's and the random control's intervals overlap**, so the calibration set alone cannot separate
a good policy from a lucky one, and the exploratory fits land inside the random control's interval
and were reported as *no evidence that the signals work*.

## F. The threshold sweep on both test sets

### F.1 The rate-matched random control at the frozen point

| set | policy | threshold | escalation rate | routed accuracy | random at the same rate | difference | p |
|---|---|---:|---:|---|---|---|---:|
| out | frozen cascade | 0.80 | 89.7% | 33.7% [27.2, 40.8] | 34.6% [32.6, 37.0] | **−0.9** [−3.3, +1.1] | 0.859 |
| out | no-scorer variant | 0.65 | 20.1% | 23.9% [17.9, 30.4] | 25.9% [23.4, 28.3] | **−2.0** [−4.3, +0.5] | 0.942 |
| in | frozen cascade | 0.80 | 25.0% | 90.0% [84.2, 95.0] | 76.7% [72.5, 80.8] | **+13.3** [+9.2, +17.5] | < 0.001 |
| in | no-scorer variant | 0.65 | 23.3% | 79.2% [71.7, 85.8] | 76.6% [72.5, 80.8] | **+2.6** [−1.7, +6.7] | 0.132 |

*The policy's interval bootstraps over runs; the control's and the difference's are over the 1,000
draws with the run sample fixed, making p an exact one-sided randomisation p-value against the null
that this escalation set is no better than a random set of the same size.*

### F.2 The full sweep

Every tenth threshold on the pre-specified grid. **The sweep is exploratory; the single point at
0.80 is the pre-specified result, and no other point on this curve may be quoted as one.**

| threshold | out-of-domain accuracy | out escalation | out \$/run | in-domain accuracy | in escalation | in \$/run |
|---:|---:|---:|---:|---:|---:|---:|
| 0.00 | 23.4% | 0.0% | $0.000892 | 75.8% | 0.0% | $0.000762 |
| 0.10 | 23.4% | 16.8% | $0.002010 | 75.8% | 0.8% | $0.000810 |
| 0.20 | 24.5% | 26.1% | $0.002623 | 77.5% | 3.3% | $0.000956 |
| 0.30 | 26.6% | 38.6% | $0.003453 | 80.8% | 10.0% | $0.001344 |
| 0.40 | 26.1% | 52.7% | $0.004391 | 80.8% | 14.2% | $0.001586 |
| 0.50 | 32.1% | 81.5% | $0.006303 | 88.3% | 23.3% | $0.002119 |
| 0.60 | 33.7% | 88.6% | $0.006772 | 90.0% | 25.0% | $0.002216 |
| 0.70 | 33.7% | 88.6% | $0.006772 | 90.0% | 25.0% | $0.002216 |
| **0.80 (frozen)** | **33.7%** | **89.7%** | **$0.006844** | **90.0%** | **25.0%** | **$0.002216** |
| 0.90 | 33.7% | 90.8% | $0.006916 | 89.2% | 32.5% | $0.002653 |
| 1.00 | 35.9% | 100.0% | $0.007529 | 79.2% | 100.0% | $0.006580 |

## G. Comparison with published results

### G.1 The closest prior work, in full

A December 2026 gating study — *"When Should the Judge Be Asked? Gating LLM Judges in Rule-Based
Root-Cause Attribution for Agent Failures"* — is the nearest work to this one and reaches several
places we expected to be first to. It holds a rule-based debugging engine and an LLM judge fixed and
compares **nine policies for when to consult the judge**, on 184 runs of the same natural-failure
benchmark we use plus 499 tau-bench and 106 TraceElephant runs. Asking the judge only when the rules
are unsure doubles exact-step accuracy on the algorithm-generated subset (21.4% → 42.9% at 0.52
calls per run) while lifting the hand-crafted subset only 19.0% → 24.1%. Its §5.5.5 adds an
**exploratory cheap-judge-to-strong-judge cascade**, its §5.5.4 compares selection rules **against a
random gate at equal call budgets**, and its §3.3 records a gate threshold *"set as a constant …
before any judge results existed"*. It also concludes, as we do, that the gate's benefit may track
log length rather than the rule score.

**And it reports its own gate failing to transfer, on one of the two benchmarks our third dataset is
drawn from.** On τ-bench *"the rules alone reach 73.6% and the judge never exceeds them"*, and its
advice to practitioners is that *"builders should test a gate on labeled failures first: it may track
log length, not the rule score"* — which is what §5.6 reaches independently, on a different dataset,
with a learned policy rather than a constant. **Two studies arriving at the same place by different
routes is worth more than either on its own**, and we read it as corroboration rather than priority.

**Three claims an earlier version of this paper made are therefore withdrawn**: that no published
study routes between a cheap and a strong judge for failure attribution, that none reports accuracy
per dollar for it, and that this is the first such study. **We claim no priority.**

**What remains differs, and only this.** (i) Its gate is a constant on a rule score; ours is a
learned logistic policy over nine signals — **true of the method and nearly empty of the decisions**,
since §6.5 shows ours makes the same calls as a one-signal disagreement rule on every in-domain test
run and 180 of 184 out of domain. (ii) It reports *"we could not price the cheap judges, so we
compare calls"*; **both** of our models are priced in dollars at dated list prices, which is what
lets a cost–accuracy curve exist. (iii) Its evaluation is natural-only; ours covers **planted and
natural** errors, which is what produces this paper's central contrast. The overlap in findings is
mutual corroboration of the negative result rather than a loss.

### G.2 Published figures, as reported by their authors

**As reported by the authors; not re-run by us.** Every figure is the cited paper's own claim.
Subset labels are the authors'. A blank cell means the paper does not report that number, not that
it is zero. **This is not a leaderboard our numbers can be inserted into**: the methods use
different models, prompts, subsets and settings.

**Every figure was checked against its paper**, which this table reports per row: `✓ abstract` =
found in the paper's own abstract, `✓ full text` = found in the arXiv HTML full text, `✓ PDF` =
found in the published PDF. Until 28 December 2026 these figures were quoted anonymously and from
one literature review; they are now named and sourced, and **nothing in this table is unverified**.
**Where a figure moved between arXiv versions, both are given** — that happened once, and it is the
reason [8] is cited at a pinned version.

*AG = algorithm-generated subset, HC = hand-crafted subset, of the natural-failure benchmark [1].*

| Ref | Method | What its authors report | Cost reported? | Checked |
|---|---|---|---|---|
| [1] | Who&When, own best | 53.5% agent / 14.2% step | no | ✓ abstract |
| [8] | CHIEF | **v3 (cited): 77.6% / 29.3% on HC, 76.7% / 51.6% on AG.** v1 said 77.59% / 29.31% on HC and **76.80% / 52.00%** on AG — the AG pair the earlier version of this table quoted | a cost section, no trade-off | ✓ full text, **both versions** |
| [9] | Adaptive Influence Graphs | 55.2% step / 71.2% agent on AG with Opus-5; notes it costs more than reading the raw log | **no** token or dollar figures | ✓ full text |
| [10] | FALAT | 46.0% step on AG, 29.1% on HC | not in the main text | ✓ abstract |
| [11] | FAMAS | 29.35% step overall; requires re-running the system | no | ✓ full text |
| [19] | TRIAGE | **73.9% top-5 against 42.4% top-1** on Who&When with Kimi K2.5; 93.2% top-10 against 56.8% top-1 on multi-error TRAIL | **yes** — its Table 18 is an *estimated* cost decomposition totalling **≈$15.53 for n = 178**, and its §4.3 states that the gate cuts replay from 34–42 calls per trace to 6, **"a >80% reduction"**. ⚠️ **The ≈$0.09 per trace is our own division of $15.53 by 178, not a figure the paper states** | top-K ✓ abstract; cost ✓ **PDF, Table 18 and §4.3** |
| [13] | StepFinder | 29.63% AG / 22.99% HC, at 0.61 s per run | runtime, not money | ✓ full text |
| [15] | ReCast | 45.4% Hit@1 on AG; **91.4% on the injected-fault benchmark [2]** | no | ✓ full text |
| [16] | MASPrism | top-1 on HC from 20.68% to 27.59% over its best baseline, at 6.69× the speed | speed, not money | ✓ full text |
| [17] | DuoTrace | best 72.3% agent / 50.0% step; average +11.2 agent / +7.7 step | **yes** — up to 73% fewer tokens | ✓ full text |
| [18] | CoLFA | 44.57–46.74% step with two backbones | **yes** — 66–90% fewer tokens, 97.6% in its best case, Cost-of-Pass down 71–74% on [6] | ✓ full text |
| [36] | ModCue | 68.37% agent / 37.77% exact step. ⚠️ **Fitted on this benchmark itself over 20 task-grouped 80/20 splits, so an in-domain cross-validated figure and not comparable with ours** | **yes** — 184 API calls, 84.3–85.2% fewer tokens than [8] and 48.8–53.2% fewer than [10] | ✓ abstract |
| [23] | AgentDebugX | 28.8% exact agent-and-step on a 9B open-weight model, against 21.7% for its strongest single-pass baseline; repairs 13 of 73 GAIA failures | no | ✓ abstract |
| [37] | Survey, 55 papers | step-level accuracy on [1] spans **25% to 52%**; about 33% on [3] | — | ✓ full text |
| [2] | Who&When Pro, own best | up to 73.9% step on the text subset; error-mode macro-F1 22.2% | no | ✓ full text |
| [21] | Auditing Failure Attribution | TF-IDF finds the injected step **95–100%** in some frameworks; fine-tuned judges drop **31–99 points** without the cue; a classifier right on **65.7%** of injected failures is right on **20.0%** of natural ones | — | ✓ full text |
| [20] | Structural Baselines Matter | always-last correct **67–96%**; ⚠️ its own abstract links that range to **how the labels were written** | — | ✓ abstract |
| [3] | TraceElephant | full traces improve attribution **up to 76.5%** over partial observation | — | ✓ abstract |
| [5] | TRAIL | best model about 11% overall | — | ✓ abstract |
| [6] | LongRCA Bench | 24.1% exact root step; **states its comparisons do not hold under matched cost** | — | ✓ full text |
| [7] | MP-Bench | only **16.2%** of failing steps chosen by all three of three experts, over 289 logs | — | ✓ full text |
| [22] | AgentDebug | **+24%** all-correct and **+17%** step accuracy over its best baseline with a 4B debugger model; its feedback lifts task success **+26%** | no | ✓ abstract |
| [24] | Repair or Resample? | symptom-driven repair fixes **20.15%** of failures against **6.90%** for unguided rerun | — | ✓ full text |
| [26] | FrugalGPT | matches the best single model at **up to 98%** lower cost | **yes** | ✓ abstract |
| [25] | RouteLLM | cost reduced **by over 2×** in certain cases without compromising quality | **yes** | ✓ abstract |
| [27] | TACIT-Switch | task success **+7.4 to 11.1 points** at comparable cost — task *execution*, not diagnosis | **yes** | ✓ abstract |
| [34] | Gated judge (closest work) | 21.4% → 42.9% exact step on AG at 0.52 calls per run; 19.0% → 24.1% on HC; rules alone 73.6% on τ-bench; 8.5% → 24.9% on [3] | **in calls, not dollars**, by its own statement | ✓ abstract |

**One correction this check produced, and it is not ours.** [8] CHIEF was retitled and **its
algorithm-generated figures changed between versions**: v1 reports 76.80% / 52.00%, v3 reports
76.7% / 51.6%. The earlier version of this table quoted the v1 pair without saying so. The entry
now cites **v3** at a pinned `eprint`, this row carries both, and no claim of ours depended on
either number.

**How to read Appendix C.1 against this.** ReCast [15] reports 91.4% hit@1 on the injected-fault
benchmark [2] against our scorer's 84.6% recall@1 on our validation split. We do not claim our scorer is
competitive with it, and the two are not directly comparable in any case — different splits,
different protocols. **Our scorer is a free component that makes the routing study possible, not a
contribution to the attribution leaderboard.** Given §5.1 and §5.2 the honest statement is stronger:
on this benchmark a TF-IDF bag of words beats our scorer, and 8.2% of the validation split has the
label written into its own input.

### G.3 Three works read after the main sweep, and what they change

Read in full on 27 December 2026, after the literature review this paper's related work is built on.
**None of them overturns a claim here.** Two narrow one, one corroborates the framing, and all three
are recorded because a reader should be able to see what was checked and when, not only what
survived.

**A one-LLM-call method with statistics behind it** (ModCue [36], December 2026). It makes a single call per
trace to turn the log into ⟨agent, action, state⟩ triples and then attributes with term
suspiciousness scores and a 16-state Markov chain — no second call, no fine-tuning, no
re-execution. On the natural-failure benchmark: 68.37% agent, 37.77% exact step, 184 API calls,
84.3–85.2% fewer tokens than the method it replaces [8]. ⚠️ **It fits its scores on that benchmark
itself, over 20 task-grouped 80/20 splits, so its figures are in-domain cross-validation and ours
are not comparable with them** — we keep the benchmark as a pure test set and never train on it,
which is a stricter protocol and a lower expected number. **What it narrows:** our cheap component
is a trained step scorer costing nothing per run, and this shows a cheaper arrangement still —
statistics instead of a second LLM — reaching higher accuracy in its own protocol. **What it does
not touch:** it does not route between models, and it reports one operating point with no interval,
so the curve this paper reports is still a different object. One of its secondary results is useful
independently: raising its abstract-state count from 8 to 32 *dropped* transition coverage from
80.40% to 37.95% while *improving* exact step accuracy 35.55% → 39.22% — **its own coverage
diagnostic does not track its accuracy**, which is worth recording next to our own report that a
plausible-looking diagnostic can point the wrong way.

**A collaboration-cue log reorganiser** (CoLFA [18], November 2026), already cited above for its token
reduction, read in full here. Two further details: its reduction reaches **97.6%** at best, and on a
long-horizon benchmark [6] it reports **Cost-of-Pass down 71–74%** — the nearest thing in this
literature to a joint accuracy-and-cost measure, though still one point per configuration rather
than a curve. **Its stated limitation is one our filtered view shares:** it needs collaboration to
be *observable* in the log, so agents coordinating through hidden state or paraphrase would defeat
its rules.

**A survey of 55 papers** ([37], December 2026, in a software-engineering journal). It puts
step-level accuracy on the natural-failure benchmark at **25% (baseline prompting) to 52%** and at
about **33%** on the full-observability benchmark, which is the source of the 50–55% figure §1 uses
for the best reported result. Two of its findings bear on this paper. (i) **Across all 55 papers,
not one enhancement method consumes the "responsible agent" output of an attribution method** —
attribution outputs an agent, a step and a root cause, while enhancement reads raw traces. That is
a published reason to expect attribution-guided repair to be hard, and it is why our own repair
question is deferred rather than claimed. (ii) It records a **definitional drift we do not follow**:
attribution increasingly defines the failure step as the earliest *unrecoverable* step rather than
the earliest mistake, on the argument that an early error is not the root cause if a downstream
verifier was supposed to catch it. **Our labels and metric use the earliest decisive step, as the
benchmark defines it**, so our numbers are not comparable with work using the newer convention — and
we say so rather than adopting it mid-project, which would make every frozen number here
incomparable with itself.

## H. Reproducibility

**The unit of analysis is the run**: every metric is computed per run and averaged over runs,
because a run is the unit of the research question, and the bootstrap resamples runs for the same
reason. **A run whose label cannot be resolved to a step is counted as wrong for every system**, so
no method can profit from it (both moved from §4 on 28 Dec 2026, unchanged).

Python 3.12, pinned dependencies, CPU only, no GPU. Every result is produced by a recorded command;
the baseline tables and the headroom table run offline and cost nothing. The prompt and its
few-shot file are frozen and hash-checked; the freeze covers the generation settings as well as the
text — cheap model maximum output 2000 tokens, strong model 1600, low thinking effort, 8 retries,
one JSON repair, a 120-second backoff ceiling, the 7,500-token prompt cap and the 0.10 filter width.
It is enforced three independent ways: the arm runner re-hashes every frozen file **before spending
anything**; the test suite repeats the hashes independently of the manifest, so editing a prompt
*and* updating the manifest still fails; and the policy freeze additionally hashes both calibration
artefacts, so the threshold is re-derivable from bytes a reader can check.

**The cheap arm's day-at-a-time running** (moved from §3.3 on 29 Dec 2026, unchanged): a
resume-safe runner stops *before* a call it cannot pay for.

**Two settings of the strong model, stated because neither is what we specified** (moved from §3.3 on
28 Dec 2026, unchanged). Thinking cannot be disabled on `claude-sonnet-5-5`, so the setting closest
to our specification is **adaptive thinking at low effort**; and the sampling temperature is recorded
in configuration but **deliberately not sent**, because the model rejects a non-default value.

The headline was **recomputed from scratch** by a script that re-derives both test sets from the
stored predictions, the frozen coefficients and its own arithmetic, importing none of the analysis
code, and every figure agrees to its printed precision. Two honest notes on that check: the
out-of-domain escalation rate is 89.67% and is printed as "90%" at zero decimal places, so that
column is verified at half a point rather than a tenth; and the frozen *scorer* is not
re-implemented, because recomputing its signals means running the one frozen model, and
re-implementing the boosting library's inference would check the model rather than the analysis.

Reported cost is tokens × list price regardless of what was billed, so the cheap model's free-tier
calls are charged against the budget as though paid. The total spend is USD 7.82 of a USD 20 cap
across 3,755 logged calls.

*Code and data availability: withheld for anonymous review.*

## I. The shift bites one stage earlier too (moved from §6.4)

Because both models read a scorer-filtered view, the same collapse costs accuracy before any model
is called. Replaying the stored scores the arms actually ran against, with the frozen filter width
and keep rule, the guilty step is inside the view the models were shown for **96.9%** of validation
runs, **96.0%** of calibration runs and **96.7%** of in-domain test runs — but only **65.7%** out of
domain. **About a third of the out-of-domain set was unanswerable by either model before either was
called**, which caps always-strong there at roughly 65.7% however good the model is.

**That ceiling is real but it is not the binding constraint, and we measured the difference rather
than assuming it.** Both models were also run on the **full log**, so this is a paired comparison on
identical runs: out of domain the strong model reaches **38.0% [31.0, 45.1]** with the whole trace
against **35.9% [28.8, 42.9]** filtered — a paired difference of **−2.2 points [−7.6, +3.3]**, an
interval spanning zero. On the 65 runs where the filter hid the answer the full-log strong model
recovers 15.4% and the filtered one **exactly 0 of 65**; but where the guilty step survived, the
filtered model scores *better* (55.5% against 50.4%). **Filtering removes noise and evidence at the
same time**, and here the two effects nearly cancel. The 0-of-65 result also checks the method: a
model never names a step it was not shown, which confirms the visibility replay matches what the
arms actually saw.

## J. A scorer fitted inside the out-of-domain corpus does far better (moved from §6.4)

Under 5-fold cross-validation *inside* the out-of-domain set — folds grouped by question, the
principal components fitted inside each training fold, our own fixed settings, no tuning on
held-out folds, 10 repeats — the same feature set reaches **30.7% [±1.4] recall@1** and **63.8%
[±2.8] recall@3**, against the frozen scorer's **5.5%** and **35.4%**. Two further numbers matter
more than the headline. First, **the frozen scorer is worse than chance at recall@1 out of
domain** — 5.5% against a uniform ranking's 9.5% — so its ordering is not merely uninformative, it
is actively misleading, which is what an inverted position prior predicts. Second, a length-only
control under the identical protocol reaches 20.8% / 48.8%, so length is a real part of the signal
but not most of it.

**This is cross-validated on a test set we have already opened, with the feature set chosen while
those labels were visible: it is evidence about why the frozen scorer failed, not a performance
claim. Nor does it isolate "injected versus natural" as the operative variable.** The two corpora
differ in the fault's origin *and* in log length, agent count, trace format and the harness that
wrote them, and this experiment varies all of them together by changing which corpus the scorer
trains on. What it shows is that **a scorer fitted inside the out-of-domain corpus ranks its guilty
steps far better than one fitted outside it** — which rules out "natural failures are unrankable"
and is **consistent with** the training source being the cause, without separating that from the
surface properties travelling with it. Even so, it would not rescue the pipeline: under the better
rankings the filtered view would hold the guilty step 73.9% of the time against 65.7%, still leaving
roughly a quarter of runs unanswerable by either model.

**A later experiment tests the obvious remedy and it fails, which weakens the "consistent with"
above without replacing it.** Appendix K.2 trains the same feature set on a published outside corpus
that **includes natural failures** and tests it once here: it reaches 74.7% recall@1 on its own
held-out questions and **9.9%** on this set, against a uniform ranking's 9.5%. **That does not
separate the two variables either**, and we are explicit about why: its training set is **482
injected runs to 215 natural ones**, so natural failures were *added* to a planted corpus rather
than substituted for it, and that corpus differs from ours in length, roles, task mix and harness as
well. So the position after both experiments is: adding natural failures from outside did not
transfer, fitting inside the target corpus does far better, **and which of those two things is
responsible is still not established by anything we have run.**

## K. Three exploratory follow-ups: a disagreement gate, a natural-failure scorer, and a label budget

**All three are post-hoc and exploratory. None was part of the pre-specified plan, none moves a
reported result, and no figure here is this system's performance.** Each rule was written down and
committed to the project's decision log before its number existed, which is the only reason they are
reported at all — but that log is ours, not an external registry, and these three were added after
the main results were known. Two of the three use a scorer
cross-validated inside a test set that had already been opened; the third trains on an outside
corpus whose natural labels were produced by an LLM ensemble with no human verification and no
agreement figure. Those limits are stated in each subsection and are not cosmetic.

### K.1 A gate with nothing to tune: escalate when the cheap answer is not the scorer's top step

The learned nine-signal policy makes the same calls as a one-signal rule (§6.5), so the obvious
question is what the simplest possible gate does. **Escalate if and only if the cheap model's
diagnosed step is not the scorer's top-ranked step.** There is no threshold in it, so it cannot be
tuned after the fact. Using the cross-validated scorer and both models' stored full-log answers,
over ten cross-validation repeats:

🚨 **Read the table under this condition, which is stronger than "exploratory" usually implies. The
scorer is cross-validated inside each evaluation set separately**, so the folds for the in-domain
column are drawn from the in-domain set and the folds for the out-of-domain column from that set.
No run is scored by a model that saw *that run*, but **every run is scored by a model fitted on its
neighbours in the same set, which means the in-domain figure used in-domain step labels.** It is
therefore **not** a held-out number and **must not be compared with the pre-specified policy's 90.0%
in §6.3**, which read no label from that set at all — and which is the higher of the two in any
case.

| | in domain | out of domain |
|---|---:|---:|
| gate accuracy | **88.3%** [82.5, 94.2] | 38.7% [31.5, 45.9] |
| rate-matched random control | 77.3% [73.3, 81.3] | 35.7% [32.5, 38.7] |
| **gate − control** | **+10.9 points** (±0.7) | **+2.3 points** (±1.6) |
| escalation rate | 26.2% | 74.6% |
| cost per run | \$0.0024 | \$0.0071 |
| always-strong, same runs | 79.2% at \$0.0062 | 38.7% at \$0.0081 |
| oracle | 90.8% | 45.9% |

**In domain the gate is above always-strong at 39% of its cost**, against a 90.8% ceiling — but see
the condition above: that column is not held out, and it is below the pre-specified policy's 90.0%,
so nothing here is an improvement on the policy this paper reports. **Out of domain it is not a
result**: the control's own interval contains the gate's point, and at a 74.6% escalation rate it
saves 12%.

One number explains both columns. **Once the cheap answer agrees with the scorer's top step it is
right 95.5% of the time in domain and 54.5% out of it**, against base rates of 76.7% and 27.1%. So
agreement carries real information on both sets — out of domain it is simply rare, holding on 44 of
181 runs, so three quarters of the work escalates anyway and the saving nearly disappears.

### K.2 Adding natural failures from an outside corpus does not fix transfer

§6.4 and Appendix J leave open whether the transfer failure is caused by the fault's **origin** —
injected rather than natural — or by everything else that travels with a change of corpus. A
published corpus of agent trajectories carries both streams under one schema, with an explicit
planted/natural flag, which is the nearest thing to that comparison available to this project.
**It turns out not to be close enough, and the reason is in the training counts below.**

**Protocol, fixed before training.** Every trajectory whose task text is verbatim-equal or cosine
≥ 0.90 to any question in either benchmark used here is dropped first — 113 of 1,114, of which 79
are verbatim reuses — leaving 1,001 (315 natural, 686 injected). Four source mixes × three CPU
model classes, identical settings, **selected on the outside corpus's own held-out questions and
never on ours**. Then one test.

| scorer | trained on | recall@1, out of domain |
|---|---|---:|
| the frozen scorer | injected faults, a different corpus | 5.5 |
| **this one** | **482 injected + 215 natural faults, a different corpus** | **9.9** |
| the cross-validated scorer | natural faults, **the target corpus itself** | 30.7 |
| uniform ranking | — | 9.5 |

The selected model reaches **74.7% recall@1 on its own held-out questions** and **9.9% here**, which
is a uniform ranking. On the in-domain set it reaches 5.8% against a 16.6% uniform ranking — below
chance.

⚠️ **What these rows support, and what an earlier draft wrongly took them to support.** They
support one statement: *training on an outside corpus that included natural failures did not
transfer, while a scorer fitted inside the target corpus does far better.* They do **not** separate
the fault's origin from the corpus, for two reasons that compound. **(i) The selected mix is
majority-planted** — 482 injected training runs against 215 natural — so the step from the frozen
scorer to this one **added** natural failures to a planted corpus rather than exchanging one origin
for the other. **(ii)** The outside corpus differs from ours in log length, agent roles, task mix
and harness as well as in fault origin, so every row moves several variables at once. An earlier
draft of this subsection concluded that the corpus rather than the origin is the operative
variable; **that conclusion is withdrawn here and in Appendix A.5.** Separating the two still
requires planted and natural failures over logs matched on length and format — the same gap
Appendix J names, and one this experiment does not close.

The gate of K.1 built on this scorer escalates 91.2% and 96.7% of runs and lands exactly on its own
random control (37.6% against 37.7%; 79.2% against 79.1%). **A scorer at chance makes a gate at
chance.**

**Two limits, both load-bearing.** The outside corpus's natural labels were written by an LLM
proposer-verifier ensemble with no human verification and no reported agreement, which is why it
trains and never scores. And it differs from ours in log length, agent roles, task mix and harness
as well as in fault origin, so "corpus" here means all of that at once; what the experiment isolates
is origin **from** corpus, and only because the origin changed while the corpus stayed foreign in
both cases.

### K.3 How many labelled natural failures would it take?

Label budgets of 0, 10, 20, 50 and 100 labelled natural failures from the out-of-domain corpus; 50
repeats; splits and draws grouped by question; **scored on held-out questions only**. Budget 0 is the
frozen scorer, because with no natural labels that is what a deployment already has.

| labels | recall@1 | gate − control | escalation | cost per run |
|---:|---:|---:|---:|---:|
| 0 | 5.7 | **−1.4** (±1.3) | 91.8% | \$0.0085 |
| 10 | **18.5** ±5.0 | +0.4 (±1.8) | 85.4% | \$0.0080 |
| 20 | 22.3 ±5.3 | +0.6 (±1.9) | 82.8% | \$0.0078 |
| 50 | 28.6 ±4.3 | +1.5 (±2.0) | 78.7% | \$0.0075 |
| 100 | 30.7 ±4.2 | +1.7 (±1.8) | 77.3% | \$0.0074 |

**Ten labels roughly triple the step-ranking**, and by a hundred the curve has flattened where the
fully cross-validated scorer sits. **The gate does not follow.** `gate − control` never separates
from zero: its spread across repeats is as large as the effect at every budget. The budget-0 row is
*worse* than random, which is what an ordering below chance predicts (§6.4).

**So labels fix the ranking and, in this range, do not fix the routing** — the same gap §6.3 reports
with the scorer frozen, reached here from the opposite direction with the scorer three times better.

**This is not a new question.** Published work already gives a sample-complexity rate for
calibrating a router threshold, already locates the few-label regime at around twenty labels, and
already attributes failures with no step-level labels at all. What is measured here is the curve for
**this** pipeline on **this** corpus, which is the only claim the evidence carries.

### K.4 Two findings that read no label at all

Both results below read **no label at all** and are post-hoc like the rest of §6.

**A cost limit follows from the two prices.** A cascade costs `cheap + r·strong` at escalation rate
`r`, while always-strong costs `strong` and never makes the cheap call. Equating them gives a
**break-even rate of 87.0%** on the calibration prices; equating the cascade to half of
always-strong gives a **half-cost rate of 37.0%**, this paper's own cost bar. **Above 37.0% the
policy has already failed §4's criterion on cost alone, whatever its accuracy — and that is knowable
from the escalation rate before a single label is read.**

**A rule built on the calibration set only would have stopped the out-of-domain run after ten runs.**
*After the first n runs, stop if the exact one-sided 95% lower bound on the realised escalation rate
exceeds 37.0%.* Over **10,000 random run orders** with the stored decisions: out of domain (realised
89.7%) it stops in **100.0%** of orders, at **n = 10** in the median order, after about **$0.07** of
the **$1.10** that run cost. In domain (realised 25.0%) it stops in **0.2%** — the false-alarm rate.
Out of domain, falling back to always-strong gives 35.9% at $0.006637 per run against the cascade's
33.7% at $0.006844 — more accurate *and* cheaper; falling back to always-cheap gives 23.4%, the real
price of stopping. **This is not a new idea**: monitoring an operating rate against a control limit
is statistical process control, its LLM framing is published, and production guidance already advises
alerting when a tier's escalation rate rises above baseline. Only the limit is specific here, being
derived from the two arms' prices rather than chosen.

**And the finding we did not go looking for: the learned policy reduces to one signal.** Escalating
iff the cheap arm's step disagrees with the scorer's top step — one binary feature, no fitting —
makes **exactly the same decisions as the frozen nine-signal policy on all 120 in-domain test runs
and on 180 of 184 (97.8%) out of domain**: same rate, same accuracy, same cost, same +13.3 against a
matched control. **The in-domain win is reproducible with no fitting at all**, using the same kind of
disagreement trigger the closest prior work uses (§1.2). It changes no number in §5, but it is why
§1.3 no longer claims the learned policy as a contribution, and a reader is entitled to know the nine
signals bought nothing measurable on either test set. Whether they would on a third distribution is a
question this study cannot answer; asserting it would repeat the error §6.3 corrects.

## L. The four candidate natural-failure benchmarks, and why none clears every bar

Checked on **metadata only** — nothing was scored and no model was run — because the question is
whether a set could carry a planted-against-natural comparison at all, not how we would do on it.

1. **Right label shape, heavy question reuse.** It reuses **135 of its 220 questions** from our
   out-of-domain set, leaving 41 fresh QA traces.
2. **Openly-licensed 462-trajectory half with zero question overlap**, but **31 of the 33
   development questions it also draws from are verbatim in our out-of-domain set**, it localises
   failures to an event-graph node with **no responsible-agent label**, and it is published only as
   an anonymised review artefact.
3. **No licence of any kind.**
4. **The best-shaped candidate** — integer step label, agent label and a planted/natural flag under
   a permissive licence, 1,114 unsafe trajectories (728 injected, 386 natural). ⛔ **Its natural
   labels came from an LLM proposer-verifier ensemble with no human verification and no reported
   inter-annotator agreement**, and 79 of its 1,114 trajectories reuse a question covering **55.6%
   of our out-of-domain set's distinct questions**; excluding those leaves 327 natural
   trajectories, **so the labels are the problem and not the size.** This is the corpus Appendix K.2
   trains on, which is why K.2 trains and never scores against it.

## M. The limitations of §7, with their figures

**Elaboration only.** Every caveat below is already stated in §7; this appendix carries the numbers
behind limitations 2, 7, 8 and 9 that would otherwise crowd the main text. **No limitation appears
here that §7 does not state.**

### M.1 Limitation 2 — injected faults in the training data

One audit measures the transfer gap directly: a classifier right on 65.7% of *injected* failures was
right on only 20.0% of *natural* ones. **The nearest available remedy was tested and it did not
work:** a scorer trained on a published outside corpus that *includes* natural failures, selected
entirely on that corpus and tested once here, reaches 9.9% recall@1 against a 9.5% uniform ranking
(Appendix K.2).

⚠️ **That corpus is majority-planted — 482 of its 697 training runs injected against 215 natural — so
the experiment does not separate the fault's origin from the corpus**, and we do not claim it does.
The honest position is that adding natural failures from outside did not transfer, that a scorer
fitted inside the target corpus does far better (30.7%), and that **which of those two changes is
responsible is not established by anything we ran.** Separating them needs planted and natural
failures over logs matched on length and format, which no public dataset we could find provides.

**The closest published work matches on the question instead.** *Same Question, Different Fault* [35]
builds 339 matched pairs from the in-domain benchmark — the same question and the same actor sequence
with the fault injected at a different **position** — locating single injections at 73.8 / 70.4 /
54.8% and both members of a pair at 56.6 / 49.3 / 29.8%. **Both members of each of its pairs are
injected**, so it varies position and not origin; the comparison limitation 2 needs is still unmade.

### M.2 Limitation 7 — provider rate limits

The cheap model's free tier allowed 200,000 tokens a day, about 40–45 calls, so three seeds took
weeks of calendar time; a paid tier then took effect and the remaining 2,292 calls finished in one
afternoon.

### M.3 Limitation 8 — the second cheap model

A larger model of the same family and provider (20B → 120B, one seed, post-hoc) gains **+6.0, +7.1
and +8.3 points** on the calibration set and the two test sets, at about **1.9× the price per run**.
Out of domain the same no-fit escalation rule reaches **34.2% [27.7, 41.3] at 112.0% of
always-strong** and still **does not beat a rate-matched random control** (−1.0 points, p = 0.900),
against the smaller model's 33.7% at 103.1%; in domain it reaches 90.0% and beats its control by
+6.8.

### M.4 Limitation 9 — the 100-run calibration set

Fitting nine parameters and then choosing a threshold on the same 100 runs is thin even with
cross-fitting, and §5.3 recorded before the freeze that at n = 100 the oracle's and the control's
intervals already overlapped. Separately, one benchmark finds three experts agree on the failing step
only **16.2%** of the time, so **exact-step accuracy against a single label is a lower bound on any
method's usefulness**, ours included.

### M.5 Limitation 1 — where a second study could be run

The obvious next study fits a calibration set drawn from **both** sources and freezes again. **It has
nowhere clean to be run:** of four published natural-failure benchmarks, none clears every bar, and
the best-shaped one has **natural labels written by an LLM ensemble with no human verification**.
Appendix L gives all four with the bar each one fails.

### M.6 Limitation 1b — the visibility rate, and what it does to a comparison

The guilty step is inside the filtered view for only **65.7%** of out-of-domain runs (96.7% in
domain), so the always-strong baseline every non-inferiority test is measured against is capped at
roughly that figure (§6.4, Appendix I). We report the set whole rather than restricting to the
answerable subset, because choosing a subset after seeing results is what pre-specification exists to
prevent — **but a reader comparing our numbers with a system that reads whole logs is not comparing
like with like.**

### M.7 Limitation 4 — why the surface-cue groups are stated rather than corrected

Re-defining the leak-free subset over the 5 validation runs carrying the harness-written annotation
our leak flag does not cover would change a quantity three tables carry, and **no test-set number can
be affected either way**, since both test sets and the calibration set carry zero flagged runs by
construction (§5.2, Appendix D).

## N. The third dataset in full (§5.6)

**This appendix carries §5.6's result table and its supporting prose as well as its background.**
§5.6 states the finding and its two interval estimates; everything that qualifies, bounds or
explains that finding is here. Nothing was dropped to shorten §5.6, and no caveat reached this
appendix that §7 does not also carry in the main text.

**Pre-specification.** Three tests, the choice rule, both tie-breaks, the measure, the smallest
detectable effect and a stop condition were committed before the first paid call, while the 280
held-out labels sat sealed behind a published hash. The 400 runs were split **120 / 280** by task
group.

**Table N.0. The result on 280 held-out runs.** ⛔ **The cost shares in this table were corrected on
31 December 2026.** always-strong's cost per run was reported as **$0.007291**, which is the cheap
call *plus* the strong call; always-strong never makes the cheap call, so it is **$0.006395** and
every share computed against the sum was too low. The frozen policy is **104.0%**, not 91%, and the
locally fitted rule **77.3%**, not 68%. No accuracy, interval, Δ or verdict depends on the
denominator, and the cascade's own $0.006651 was always right. Test A and Test B were computed
against strong-only throughout and are untouched. `reports/third_dataset.md` carries the same
correction.

| On 280 held-out runs | escalation | accuracy | cost/run | % of always-strong | Δ vs rate-matched random |
|---|---:|---:|---:|---:|---:|
| Frozen policy, applied unchanged | 90.0% | 33.9% | $0.006651 | **104.0%** (97.0% alike) | +0.29 [−1.44, +2.06] |
| Locally fitted rule (chosen on the 120) | 58.2% | 32.1% | $0.004942 | **77.3%** | +2.81 [+0.01, +5.59] |
| always-cheap | 0% | 21.4% | $0.000896 | 14.0% | — |
| always-strong | 100% | 35.0% | $0.006395 | 100% | — |
| oracle (not achievable) | — | 41.1% | — | — | — |

**The frozen router fails in the same expensive direction as on the second dataset.** 33.9% against
always-strong's 35.0% at **104.0% of its cost** — less accurate *and* more expensive — with routing
worth +0.29 points and an interval containing zero. **It pays more than the full price of the strong
model for none of the benefit of choosing.** Priced like-for-like (§3.5) the share is 97.0%, which is
below 100% and still nowhere near the 50% the criterion asks for. §6.5's early-warning check fires
here too, from the inputs alone, before any label is read.

**Local tuning helps and is not established.** Of two candidates fixed in advance, the chosen one
escalates when two cheap models disagree about which step failed — **no fitted parameter**. It
reaches 32.1% at **77.3% of always-strong's cost** and **+2.81 points** of routing value, roughly ten
times the frozen policy's. But +2.81 is below the **3.4-point** effect this test was powered to
detect, computed on the real group structure before any arm ran, and its lower bound of +0.01 is a
hair from zero. **280 runs cannot establish it, and the plan stops there** — the pre-specification
allows no second candidate set and no re-tuned threshold, which is the clause that makes the claim
about transfer worth making at all.

**One number bounds any such rule: on 85 of 280 runs (30%) both models blame the same wrong step.**
They agree, confidently, and are both wrong — so neither a disagreement rule nor a confidence
threshold has anything to work with there. A property of the two models, not of the router.

**Provenance.** TrajErrBench, the τ²-bench part, English edition: `THU-KEG/TrajDebug` at commit
`5b04f98`, paper arXiv:2608.06346. Per-file sha256 for all 400 files is recorded in the repository;
no trajectory text is redistributed. **Two licences, recorded separately because they differ:** MIT
covers the authors' code and their *annotations* — which is our label — and explicitly does not
relicense the τ²-bench *task text and trajectories*, which is what both arms are shown. Our use is
research reproduction only.

**Overlap with the two earlier datasets: zero at every band, measured rather than assumed.** Maximum
embedding cosine against each is **0.61**, nothing matches verbatim after normalisation, and nothing
falls in the 0.90 review band this project uses elsewhere. **No run was excluded.** The check was run
anyway, because "obviously disjoint" is the assumption a transfer claim must not rest on untested.

**Grouping and the split.** Every one of the 400 runs has a distinct task identifier *and* a distinct
task description, so neither groups anything: either would give 400 groups of one. What groups them
is near-duplicate task descriptions within a domain, at the cosine cut this project already used
elsewhere (0.90), giving **232 groups** — 174 singletons, largest 11. Single linkage, chosen because
it over-merges rather than under-merges, which is the safe direction for a leakage guard. Whole
groups were assigned to calibration until the target of 120 was reached, at a fixed seed, with the
order shuffled rather than sorted by size: taking the smallest first would have put every singleton
in calibration and every re-sampled scenario in the held-out set, making the two differ
systematically in something other than chance.

**How the chosen rule was chosen.** Both candidates were scored on the 120 calibration runs by the
same main measure, and the rule was applied mechanically. Candidate (a) — the disagreement rule, zero
fitted parameters — won by **3.78 points** (+5.51 against +1.74), which is outside the 1.0-point
tie-break band, **so the tie-break never applied.** Had it been inside, (a) would have won anyway:
the tie-break was written in advance to prefer the candidate with nothing that can fail to transfer,
on the grounds that a dead heat should not be broken in favour of the thing that can overfit.
Candidate (b) was scored out-of-fold and (a) directly, an asymmetry fixed in advance and stated
rather than hidden — (a) has no parameters to hold out, and scoring (b) in-fold would set a fitted
number against an unfitted one.

**Why Test 3's accuracy is lower than Test 1's while its Δ is higher.** Δ is measured against a
control escalating at the **same rate**. At 90% escalation the frozen policy is nearly
always-strong, so its accuracy approaches always-strong's while its *choosing* is worth nothing; at
58% the fitted rule is making real choices and makes slightly better ones than chance. The two
columns answer different questions: accuracy asks how good the answers are, Δ asks whether the
router earned them. Reading the higher accuracy as the better router would be reading the column
that the method is not about.

**Table N.1. The failure breakdown, both routers, 280 held-out runs.** The four categories were
fixed in advance; `escalated and it helped` was added when a check showed the four covered only 265
of 300 synthetic runs — a breakdown with no success row reads as a worse router than the data shows,
which is as wrong as the flattering direction.

| | frozen policy | fitted rule |
|---|---:|---:|
| escalated and it helped (cheap wrong, strong right) | 50 | 40 |
| both wrong (escalated, neither arm had it) | 149 | 103 |
| missed help (not escalated, strong would have fixed it) | 5 | 15 |
| wasted escalation (cheap was already right) | 38 | 10 |
| made worse (escalated, cheap right, strong wrong) | 15 | 10 |
| not escalated, cheap right | 7 | 40 |
| not escalated, both wrong | 16 | 62 |

The cheap arm alone is right on **60 of 280** runs and the strong arm on **98**. The 85 runs on
which both blame the same wrong step are the bound stated above, read off the same table.

**The second, independent recomputation.** The main measure has a closed form,
`Δ = e × (mean gain inside the escalated set − mean gain overall)`. It was also recomputed by drawing
the rate-matched control **2,000 times** and subtracting its mean accuracy — different arithmetic on
the same data. The two agree to **0.007 points** for the frozen policy and **0.032** for the fitted
rule.

**One fragility worth naming.** Exactly one of the 280 runs has an escalation probability sitting
**0.0009** from τ = 0.80. One run is 0.36 percentage points, so the reported escalation rate moves
between 90.0% and 90.4% under any numerical perturbation at all. Test 2's verdict is untouched — both
readings are far above both limits — but a threshold rule with a run balanced on it to within a
thousandth is a fragility a reader is entitled to know about.

**The five limits, in full.**

1. **One agent with tools and a simulated user, not a multi-agent team.** Every run has one agent, so
   only step attribution is measured and the "which agent" half of failure attribution does not exist
   on this dataset.
2. **The labels were produced with model-assisted pre-annotation, and the authors measured the
   anchoring.** Annotators received pre-annotations from three frontier models, each given the full
   trajectory, the gold task specification and the benchmark's own failure information. On this exact
   400-run subset the authors report exact match with the final human-majority label as **Gemini
   76.8%, Claude Opus 64.5%, GPT 53.2%**. **The strongest anchoring points at Gemini, not at the
   Claude family our strong arm belongs to** — which runs opposite to the natural worry. The
   Claude-family concern still stands, because 64.5% is far above chance, and we report it.
3. **Those pre-annotators saw gold outcomes and failure details our arms never see**, so 64.5–76.8%
   is not a ceiling our arms should be expected to approach.
4. **We use the English edition; the source states that its paper evaluates the Chinese one.** No
   number here is comparable with the source paper's, and none is compared.
5. **100 of the 400 runs exceed our prompt cap and lose context** (median 10 steps dropped, max 43),
   and the strong arm says so unprompted — it abstains on 11 of 120 calibration runs with
   explanations naming the missing steps, e.g. *"the log is heavily trimmed, so the decisive content
   is not visible"*. Both arms see the same trimmed view, so cheap-against-strong stays like-for-like;
   what it bounds is the absolute accuracy either arm can reach.

**What was not done, and why.** A side comparison with a larger model on the calibration set was
planned and **stopped at its spending cap**: its measured output was 560 tokens a run against roughly
152 for the same schema on our strong model, because that model's reasoning cannot be switched off
and is billed as output. The projection exceeded the cap, the pre-specified rule was to stop and
report rather than shrink the sample, and that is what happened. **No accuracy figure for it exists
or is quoted anywhere.**

## O. Two accepted steps in the injected-fault benchmark (post-hoc)

**109 runs of one framework family in the injected-fault benchmark [2] carry a ground-truth field
naming a second correct step**, which our parser has always ignored and which we found on
29 December 2026. The injected content sits at a **critic** step — the one our label points at —
and the behaviour it causes surfaces at the **rewriter** step immediately after it; the field says
either is a correct attribution. The affected counts are 9 of Test B's 120 runs, 4 of the 100
calibration runs, 15 of 915 validation runs and 74 of 4,376 training runs. **The natural-failure
test set carries none**, so nothing in this paper's negative half can move for this reason.

**This is a sensitivity analysis and not a re-scoring. The single-step figures stay the result.**
Nothing was refitted, retrained or re-called: every number below is recomputed from predictions
already paid for, with the frozen policy, threshold and coefficients unchanged.

| Test B (seed 0, n = 120) | single step (the result) | either step (sensitivity) |
|---|---|---|
| cheap arm (A3), filtered view | 75.8 [68.3, 83.3] | 78.3 [70.8, 85.8] |
| strong arm (A4), filtered view | 79.2 [71.7, 85.8] | 79.2 [71.7, 85.8] |
| **frozen router (cascade, τ = 0.80)** | **90.0 [84.2, 95.0]** | **90.0 [84.2, 95.0]** |
| matched random control, same rate | 76.7 [72.5, 80.8] | 78.6 [75.0, 82.5] |
| escalation · cost as % of always-strong | 25% · 38.1% | 25% · 38.1% |
| difference from always-strong | +10.8 [+5.0, +16.7] | +10.8 [+5.0, +16.7] |
| difference from the random control | +13.3 points | +11.4 points |
| **pre-specified criterion** | **PASS** | **PASS** |

Calibration set: the cheap arm moves 75.0 → 77.0 and the strong arm does not move from 82.0.
Validation scorer recall is unchanged at both k: **84.6 [82.2, 86.9]** at k = 1 and
**97.0 [95.8, 98.1]** at k = 3, because the scorer already ranks the critic step where it ranks it
at all. **The router's own accuracy cannot move here:** 8 of Test B's 9 affected runs were
escalated by the frozen policy, so the answer it returns on them is the strong model's, and the
strong model named the critic step on every one. What moves is the **cheap** arm, by 3 runs.

🔴 **The limit of this analysis, which is also why it is not the headline.** The field pairs each
step with a **failure mode** — critic with `R.1`/`R.2`, rewriter with `C.3` — and states that the
canonical (critic, `C.3`) pairing *alone* is not accepted, which is exactly the pairing our label
records. **We score the step and never the mode.** So accepting either step is more generous than
the benchmark's own rule in one direction: a critic-step answer counts here whatever mode it names,
and the main result already credits it. Scoring the mode would need a mode prediction from every
arm, which these runs do not carry. `reports/label_alternates.md` has the full analysis, the
refusals the script makes when the trajectory is not the shape this rule assumes, and the per-split
counts.

## P. The two prices, under three regimes (§3.5)

Prices read off the two providers' own pages on **30 December 2026**: `openai/gpt-oss-20b` at
**$0.17 / $0.36** per 1M input/output tokens standard, and its provider's Batch API page states a
*"50% cost discount compared to synchronous API pricing"* and lists this model among the supported
chat models, so **$0.085 / $0.18** batch; `claude-sonnet-5-5` at **$2 / $10** standard and **$1 / $5**
batch, the page's own "50 percent discount on both input and output tokens". Token counts are the
measured ones from the cost ledger; nothing was re-called.

| set | scenario | cheap \$/run | strong \$/run | router \$/run | cost share | break-even rate | criterion |
|---|---|---:|---:|---:|---:|---:|---|
| in domain (Test B) | (i) as published — cheap standard, strong batch | $0.000762 | $0.005818 | $0.002216 | **38.1%** | 86.9% | **PASS** |
| in domain (Test B) | (ii) both at standard rates | $0.000762 | $0.011637 | $0.003671 | **31.5%** | 93.5% | **PASS** |
| in domain (Test B) | (iii) both at batch rates | $0.000381 | $0.005818 | $0.001835 | **31.5%** | 93.5% | **PASS** |
| out of domain (Test A) | (i) as published | $0.000892 | $0.006637 | $0.006844 | **103.1%** | 86.6% | **FAIL** |
| out of domain (Test A) | (ii) both at standard rates | $0.000892 | $0.013274 | $0.012796 | **96.4%** | 93.3% | **FAIL** |
| out of domain (Test A) | (iii) both at batch rates | $0.000446 | $0.006637 | $0.006398 | **96.4%** | 93.3% | **FAIL** |
| third dataset | (i) as published | $0.000896 | $0.006395 | $0.006651 | **104.0%** | 86.0% | **FAIL** |
| third dataset | (ii) both at standard rates | $0.000896 | $0.012790 | $0.012407 | **97.0%** | 93.0% | **FAIL** |
| third dataset | (iii) both at batch rates | $0.000448 | $0.006395 | $0.006203 | **97.0%** | 93.0% | **FAIL** |

**(ii) and (iii) are identical by arithmetic, not by coincidence.** A cost share is
`cheap/strong + r`, so only the ratio of the two prices enters it, and halving the cheap side is the
same move as doubling the strong side. The **break-even rate** is the escalation rate above which a
cascade costs more than always-strong, `(strong − cheap)/strong`; the frozen policy's 90% rate is
above it under (i) on both real sets and below it under (ii)/(iii).

**What moves and what does not.** **No verdict moves**: in domain passes under all three, both real
sets fail under all three, and no price can touch the accuracy half of the criterion. What moves is
the headline figure — 38.1% → 31.5% in domain, 103.1% → 96.4% out of domain, 104.0% → 97.0% on the
third dataset. The last two **cross 100%**, so "it costs more than the model it exists to avoid" is a
statement about the mixed regime we paid in, while "it delivers no saving" is a statement about all
three. ⚠️ **Post-hoc**: the regimes were priced after all three sets were opened. The published
figures are the ones the criterion was applied to.

## Q. Agent accuracy and step accuracy within ±1 (§5.7 (b))

§4 lists both among the secondary metrics and no earlier results section reports either for the arms
or the router. ⚠️ **Post-hoc, computed after all three sets were opened, nothing refitted.** The
third dataset has one agent and carries no agent label, so it gets ±1 only. "Matched random" is the
rate-matched control of §3.4 at the policy's own realised rate.

| set | metric | cheap | strong | router | matched random | Δ vs random |
|---|---|---:|---:|---:|---:|---|
| in domain (Test B) | step ±1 | 86.7% | 82.5% | **92.5%** | 85.6% | **+6.9 [+3.0, +10.7]** |
| in domain (Test B) | agent | 87.5% | 92.5% | **95.0%** | 88.8% | **+6.2 [+2.0, +10.4]** |
| out of domain (Test A) | step ±1 | 39.1% | 47.8% | **46.2%** | 46.9% | **−0.7 [−3.0, +1.4]** |
| out of domain (Test A) | agent | 46.7% | 56.0% | **54.9%** | 55.0% | **−0.1 [−3.2, +3.0]** |
| third dataset | step ±1 | 21.8% | 35.4% | **34.3%** | 34.0% | **+0.3 [−1.5, +2.0]** |

**A kinder metric rescues nothing.** In domain the router clears its matched control on both metrics
with intervals away from zero; on **both** real sets **every** interval contains zero, exactly as the
exact-step figures say. The kinder metrics raise every system's score and leave the routing question
where it was. **What this does not show:** these are the same runs and the same frozen policy under a
looser scoring rule, so they are not independent evidence — they are a check that the negative result
is not an artefact of demanding the exact step.

## R. Planted against real: the contrast, and what the data rules out (§5.7 (a), (c))

**Δ is the router's accuracy minus the expected accuracy of random escalation at the router's own
rate.** Per set, then the contrast of two Δs, bootstrapped 10,000 times with each set **resampled
independently** — runs for the first two sets, **task groups** for the third, which is the unit its
pre-specification fixed. ⚠️ **Post-hoc and exploratory**, with every comparison, interval and reading
rule committed before any of it was computed.

| set | n | kind | escalation | Δ vs matched random |
|---|---:|---|---:|---|
| in domain (Test B) | 120 | planted | 25.0% | **+13.3 [+8.3, +18.0]** |
| out of domain (Test A) | 184 | real | 89.7% | **−0.9 [−3.2, +1.3]** |
| third dataset | 280 | real | 90.0% | **+0.3 [−1.4, +2.0]** |

| contrast | difference of the two Δ | excludes zero? |
|---|---|---|
| in domain − out of domain | **+14.2 [+8.6, +19.5]** | **YES** |
| in domain − third dataset | **+13.0 [+7.6, +18.0]** | **YES** |

**Both contrasts exclude zero.** Routing is worth more on planted errors than on either set of real
ones, and the difference is measurable at these sample sizes rather than merely visible as two
different verdicts. "Passes here and fails there" and "the difference between here and there is
measurable" are different claims, and §5.3 and §5.6 make only the first.

**What the data rules out.** The upper end of each interval is the largest routing gain still
consistent with what was measured.

| real set | metric | largest gain over random still possible |
|---|---|---:|
| out of domain (Test A) | exact step | **+1.3 points** |
| out of domain (Test A) | step ±1 | +1.4 points |
| out of domain (Test A) | agent | +3.0 points |
| third dataset | exact step | **+2.0 points** |
| third dataset | step ±1 | +2.0 points |

So the failure is not that the effect was too small to see: on neither set of real errors is the
router distinguishable from escalating the same share of runs at random, and the data is tight enough
to rule out more than about a point and a half of gain on one and two points on the other.

🔴 **What neither table shows.** The contrast says the sets differ; it does not say **which property
of them** produces the difference — fault origin, framework, log length, task mix and annotation
procedure all change together between them, and Appendix S removes exactly one of those. And an upper
bound is not a proof of absence: these bound **this** router on **these** sets, with this prompt and
this threshold.

## S. The same system on both sides (§5.7 (d))

The in-domain and out-of-domain corpora share one multi-agent framework. Who&When [1] §3.1 states
that it *"also includes a meticulously hand-crafted, mature multi-agent system, Magnetic-One"*,
evaluated on AssistantBench's validation set and *"a randomly sampled subset of 30 instances from the
GAIA"* benchmark — so the out-of-domain set's Hand-Crafted runs **are** Magentic-One, the same system
whose planted runs sit in the in-domain set. (The source spells it *Magnetic-One* in its body and
*Magentic-One* in its reference list.) That allows one confounder to be removed. ⚠️ **Post-hoc,
nothing refitted; counts verified against the split files and the raw corpus rather than assumed:**
**47** planted runs of that framework (18 GAIA, 29 SimpleQA) and **58** real ones (30 GAIA, 28
AssistantBench, recovered from the question-id formats; the 30 matches the source's own sentence).

| side | n | cheap | strong | router | matched random | router − random | escalation | cost share |
|---|---:|---:|---:|---:|---:|---|---:|---:|
| planted | 47 | 66.0% | 76.6% | **78.7%** | 69.8% | **+8.9 [+1.5, +15.6]** | 36% | 49% |
| real | 58 | 8.6% | 6.9% | **6.9%** | 7.0% | **−0.1 [−0.7, +0.4]** | 91% | 105% |
| planted, GAIA only | 18 | 66.7% | 72.2% | **77.8%** | 69.1% | **+8.6 [−5.6, +22.2]** | 44% | 58% |
| real, GAIA only | 30 | 10.0% | 6.7% | **6.7%** | 7.0% | **−0.3 [−1.3, +0.0]** | 90% | 103% |

**The real side is the hardest slice in the corpus and its own authors say so:** Who&When [1] reports
that *"the best-performing method achieved only 8.77% accuracy in identifying decisive error steps
within the hand-crafted agentic system"*, and our strong arm reaches **6.9%** there against **76.6%**
on the planted side of the same system.

**The scorer is where it breaks.** On the same framework its recall@1 goes from **76.6 [63.8, 87.2]**
on planted runs to **1.8 [0.0, 5.5]** on real ones, and recall@3 from **89.4 [80.8, 97.9]** to **18.2
[9.1, 29.1]** (n = 55; three real runs carry a label that cannot be resolved to a step and are
excluded rather than counted as misses). Five of the nine escalation signals read that scorer.

🔴 **What this rules out, and what it does not.** **Ruled out: that the gap is entirely a framework
effect** — the same system, the same frozen policy and the same prompt sit on both sides and the gap
survives. **Not ruled out: anything else.** The real side is about six times longer (median **32**
steps against **6**; ranges 5–130 against 4–16, so the two distributions barely intersect), drawn
from a different pair of benchmarks, annotated by humans rather than generated, and its failures
happened rather than being injected. Holding step count fixed is **not possible on this corpus**: the
only bands with runs on both sides hold 4 and 5 real runs. **Any one of those could produce the whole
difference. This is one confounder removed out of at least four, and is not offered as a cause.**

## T. How early a bad router could have been caught (§5.7 (d))

⚠️ **Post-hoc and retrospective. 10,000 random orders of each set**, because "how early" depends
entirely on which runs arrive first. Δ is **exactly a covariance** — with `e` the escalation indicator
and `g = strong − cheap`, `Δ = mean(e·g) − mean(e)·mean(g) = Cov(e, g)` — which gives a closed-form
interval from its influence function, so six prefixes over 10,000 orders do not need 12 million
nested resamples. **Checked against the 10,000-draw bootstrap on each full set first:** [+8.4, +18.2]
against [+8.3, +18.0] in domain, [−3.2, +1.4] against [−3.2, +1.3] out of domain, and [−1.4, +2.0]
against [−1.4, +2.0] on the third set — **worst gap 0.21 points**.

**Without labels**, the rule is §6.5's: after the first *n* runs, stop if the exact one-sided 95%
lower bound (Clopper–Pearson) on the realised escalation rate exceeds the **half-cost limit of
37.0%**. Break-even is **87.0%**. It may not fire before n = 5.

| set | limit | fires at all | median n | 10th–90th percentile |
|---|---|---:|---:|---|
| in domain (planted) | half-cost 37.0% | **0.8%** | 8 | 5–14 |
| in domain (planted) | break-even 87.0% | **0%** | — | never |
| out of domain (real) | half-cost 37.0% | **100.0%** | **5** | 5–8 |
| out of domain (real) | break-even 87.0% | 33.4% | 58 | 22–127 |
| third dataset (real) | half-cost 37.0% | **100.0%** | **5** | 5–8 |
| third dataset (real) | break-even 87.0% | 66.9% | 108 | 22–246 |

The planted row is the **false-alarm rate**: there the router escalates 25% and the rule must not
fire, and it fires in 0.8% of orders.

**With labels, almost nothing happens in time.** **Strict:** reject if the 95% interval on Δ over the
runs seen so far lies entirely below zero. **Loose:** reject if Δ ≤ 0 as a point estimate. A rejection
on a real set is correct; on the planted set it is wrong.

| n | planted (wrong rejections) | out of domain (correct) | third dataset (correct) |
|---:|---|---|---|
| 20 | strict **0.0%** · loose 1.1% | strict **0.4%** · loose 58.5% | strict **0.2%** · loose 45.6% |
| 60 | strict **0.0%** · loose 0.0% | strict **0.7%** · loose 69.4% | strict **0.1%** · loose 44.2% |
| 100 | strict **0.0%** · loose 0.0% | strict **0.6%** · loose 80.2% | strict **0.0%** · loose 41.6% |
| 150 | n/a | strict **0.0%** · loose 94.1% | strict **0.0%** · loose 37.5% |

🔴 **What this does not show.** The rate rule catches a router that escalates **too much**, which is
the failure we had; it is **blind by construction** to a router that escalates the **wrong** runs at
the right rate. "We could not reject it" is not "it works", and at these sample sizes the strict rule
never will reject it — at most 0.7% at any prefix to 150. The loose rule's error rate is a property of
the effect size it meets rather than of the rule: 1.1% on a set where the true effect is +13 points
and about 42% on one where it is about +0.3, which is what a coin does when the truth is zero. And
all of it is **retrospective on three specific sets with one frozen router** — it describes what would
have happened here, not an operating characteristic of these rules in general.


---

## U. Two diagnoses in full (moved from §6.4)

### U.1 The confidence is inverted on the target that matters

The policy's probability is fitted to rank "cheap answer is correct", but escalating only pays on
runs where the **strong model is right and the cheap one wrong**.

| set | target | AUROC [95% CI] | informative direction |
|---|---|---|---|
| in | cheap answer is correct | **0.973** [0.943, 0.995] | above 0.5 |
| out | cheap answer is correct | **0.600** [0.513, 0.682] | above 0.5 |
| in | strong right and cheap wrong | **0.091** [0.044, 0.149] | below 0.5 |
| out | strong right and cheap wrong | **0.624** [0.527, 0.721] | below 0.5 |

*The second target's informative direction is* below *0.5 because the policy escalates on a* low
*probability. Percentile bootstrap over runs, 10,000 resamples.*

Out of domain the probability still ranks "cheap correct" slightly above chance (0.600, lower bound
above 0.5), so it is not literally noise. But on the target that decides whether escalating is worth
anything it is **inverted**: 0.624, the whole interval on the wrong side of 0.5. **The runs it is
most confident about are disproportionately the ones the strong model would have rescued, so it
spends its escalations on the runs least likely to benefit** — a mechanism for landing *below* a
random control rather than level with it. The two findings are consistent because **107 of 184
out-of-domain runs are wrong under both models** (58%, against 10 of 120 in domain). In domain the
same probability is sharply informative on both targets, which is what the in-domain result rests
on.

### U.2 There was something to find, so it is a targeting failure

A perfect oracle reaches **41.8%** out of domain, six points above always-strong, so headroom existed.
Sharper: the frozen policy's *own* 33.7% was attainable by escalating **10.3%** of runs at
**$0.001577** — 23.8% of always-strong — against the **89.7%** and **$0.006844** (103.1%) it spent.
**Identical accuracy for 4.3× the money**, which is what "the escalation rate is what makes the
saving" means in practice. The genuine ceiling is the benchmark: no policy can reach the 107 runs
both models get wrong.

---

<!-- REFERENCES:BEGIN (generated by scripts/build_reference_list.py - do not edit) -->

# References

*Generated from `docs/paper/references.bib` by `scripts/build_reference_list.py`; the numbering is the bib's own. Every entry was checked against its source on 28 December 2026 — see `reports/reference_snapshots/` for what each source said that day.*

**[1]** Shaokun Zhang, Ming Yin, Jieyu Zhang, Jiale Liu, Zhiguang Han, Jingyang Zhang, Beibin Li, Chi Wang, Huazheng Wang, Yiran Chen, Qingyun Wu. *Which Agent Causes Task Failures and When? On Automated Failure Attribution of LLM Multi-Agent Systems.* Proceedings of the 42nd International Conference on Machine Learning (ICML), 2025. Pages 76583–76599. arXiv:2505.00212.

**[2]** Jiale Liu, Huajun Xi, Shaokun Zhang, Yifan Zeng, Tianwei Yue, Chi Wang, Jian Kang, Qingyun Wu, Huazheng Wang. *Who&When Pro: Can LLMs Really Attribute Failures in AI Agents?* preprint, 2026. arXiv:2607.09996.

**[3]** Mengzhuo Chen, Junjie Wang, Fangwen Mu, Yawen Wang, Zhe Liu, Huanxiang Feng, Qing Wang. *Seeing the Whole Elephant: A Benchmark for Failure Attribution in LLM-based Multi-Agent Systems.* Proceedings of the 64th Annual Meeting of the Association for Computational Linguistics (Long Papers), 2026. Pages 19888–19905. doi:10.18653/v1/2026.acl-long.912.

**[4]** Mert Cemri, Melissa Z. Pan, Shuyi Yang, et al. *Why Do Multi-Agent LLM Systems Fail?* Advances in Neural Information Processing Systems (NeurIPS), 2025. arXiv:2503.13657.

**[5]** Darshan Deshpande, Varun Gangal, Hersh Mehta, Jitin Krishnan, Anand Kannappan, Rebecca Qian. *TRAIL: Trace Reasoning and Agentic Issue Localization.* preprint, 2025. arXiv:2505.08638.

**[6]** Yunfei Zhang, Boyu Feng, Changhua Pei, et al. *LongRCA Bench: Root-Cause Localization in Long-Horizon Agent Trajectories.* preprint, 2026. arXiv:2608.15242.

**[7]** Yeonjun In, Mehrab Tanjim, Jayakumar Subramanian, et al. *Rethinking Failure Attribution in Multi-Agent Systems: A Multi-Perspective Benchmark and Evaluation.* preprint, 2026. arXiv:2603.25001.

**[8]** Yawen Wang, Wenjie Wu, Junjie Wang, Qing Wang. *From Flat Logs to Dependency Graphs: Hierarchical Failure Attribution for LLM Multi-Agent Systems.* preprint, 2026. arXiv:2602.23701v3.

**[9]** Yarden Bakish, Amir Dudai, Roy Ganz, Oren Nuriel, Elad Ben Avraham, Mor Shpigel Nacson, Ron Litman. *Adaptive Influence Graphs for Failure Attribution in Multi-Agent Systems.* preprint, 2026. arXiv:2608.24361.

**[10]** Md Nakhla Rafi, Md Ahasanuzzaman, Dong Jae Kim, Zhijie Wang, Tse-Hsun Chen. *FALAT: Tracing Failures in LLM Agent Trajectories via Dependency-Guided Search.* preprint, 2026. arXiv:2606.00765.

**[11]** Yu Ge, Linna Xie, Zhong Li, Yu Pei, Tian Zhang. *Who is Introducing the Failure? Automatically Attributing Failures of Multi-Agent Systems via Spectrum Analysis.* preprint, 2025. arXiv:2509.13782.

**[12]** Guibin Zhang, Junhao Wang, Junjie Chen, Wangchunshu Zhou, Kun Wang, Shuicheng Yan. *AgenTracer: Who Is Inducing Failure in the LLM Agentic Systems?* International Conference on Learning Representations (ICLR), 2026. arXiv:2509.03312.

**[13]** Taiyu Zhu, Yifan Wu, Weilin Jin, Ying Li, Gang Huang. *StepFinder: A Temporal Semantic Framework for Failure Attribution in Multi-Agent Systems.* Proceedings of the 32nd ACM SIGKDD Conference on Knowledge Discovery and Data Mining (KDD), 2026. arXiv:2606.03467.

**[14]** Ting-Wei Li, Yuanchen Bei, Xiao Lin, Hanghang Tong. *Beyond LLM-Based Reasoning: Lightweight GNNs for Agent Failure Attribution.* preprint, 2026. arXiv:2608.18575.

**[15]** Weilin Jin, Mingyu Wang, Taiyu Zhu, et al. *ReCast: Attribution-Oriented Step Representation Learning for LLM-Based Agent Systems.* preprint, 2026. arXiv:2610.11334.

**[16]** Yang Liu, Hongjiang Feng, Junsong Pu, Zhuangbin Chen. *MASPrism: Lightweight Failure Attribution for Multi-Agent Systems Using Prefill-Stage Signals.* Proceedings of the 41st IEEE/ACM International Conference on Automated Software Engineering (ASE), 2026. arXiv:2605.07509.

**[17]** Jiayi Zhang, Zexin Wang, Degang Sun, Changhua Pei, Fei Sun, Gaogang Xie, Jingjing Li. *Cascade Failure Attribution for Multi-Agent Systems.* preprint, 2026. arXiv:2608.29646.

**[18]** Yufei Luo, Yuchen Ling, Chunrong Fang. *CoLFA: Collaboration-Guided Lightweight Failure Attribution for LLM-Based Multi-Agent Systems.* preprint, 2026. arXiv:2611.14980.

**[19]** Xizhi Wang. *TRIAGE: Severity-Ranked Multi-Agent Failure Attribution.* Proceedings of the 15th International Joint Conference on Natural Language Processing and the 5th Conference of the Asia-Pacific Chapter of the Association for Computational Linguistics (Volume 1: Long Papers), 2026. Pages 6331–6352. <https://aclanthology.org/2026.aacl-long.287/>

**[20]** Ramesh Arvind Naagarajan, Stefan Streif. *Structural Baselines Matter for Agent Failure Detection and Attribution.* preprint, 2026. arXiv:2610.16661.

**[21]** Tianyang Xu, Jing Gao. *Auditing Failure Attribution: Label Predictability and Judge Behavior.* preprint, 2026. arXiv:2610.17747.

**[22]** Kunlun Zhu, Zijia Liu, Bingxuan Li, et al. *Where LLM Agents Fail and How They can Learn From Failures.* ICML 2026 Workshop on Failure Modes in Agentic AI, 2026. arXiv:2509.25370.

**[23]** Kunlun Zhu, Xuyan Ye, Zhiguang Han, et al. *AgentDebugX: An Open-Source Toolkit for Failure Observability, Attribution, and Recovery in LLM Agents.* preprint, 2026. arXiv:2607.18754.

**[24]** Zhongwen Luan, Xiaoyu Zhang, Ming Hu, Yue Yang, Jiongchi Yu, Xiaohong Chen. *Repair or Resample? Rethinking Failure Debugging in LLM Multi-Agent Systems.* preprint, 2026. arXiv:2608.25920.

**[25]** Isaac Ong, Amjad Almahairi, Vincent Wu, Wei-Lin Chiang, Tianhao Wu, Joseph E. Gonzalez, M. Waleed Kadous, Ion Stoica. *RouteLLM: Learning to Route LLMs with Preference Data.* International Conference on Learning Representations (ICLR), 2025. arXiv:2406.18665.

**[26]** Lingjiao Chen, Matei Zaharia, James Zou. *FrugalGPT: How to Use Large Language Models While Reducing Cost and Improving Performance.* Transactions on Machine Learning Research (TMLR), 2024. arXiv:2305.05176.

**[27]** Ji'an Lei, Jian Huang. *TACIT-Switch: Cost-Aware Model Escalation for LLM Agents from Censored Supervision.* preprint, 2026. arXiv:2608.27911.

**[28]** Ramin Pishehvar, Andrea Morandi, Mahesh Viswanathan. *Evaluating Escalation Signals for LLM Routing: Targets, Controls, and Five Ways to Fool Yourself.* preprint, 2026. arXiv:2610.07354.

**[29]** Ori Yoran, Samuel Joseph Amouyal, Chaitanya Malaviya, Ben Bogin, Ofir Press, Jonathan Berant. *AssistantBench: Can Web Agents Solve Realistic and Time-Consuming Tasks?* preprint, 2024. arXiv:2407.15711.

**[30]** Victor Barres, Honghua Dong, Soham Ray, Xujie Si, Karthik Narasimhan. *$\tau^2$-Bench: Evaluating Conversational Agents in a Dual-Control Environment.* preprint, 2025. arXiv:2506.07982.

**[31]** Yunjia Qi, Zehua Yin, Xintong Shi, Hao Peng, Songyuanyi Lu, Yixian Liu, Richeng Xuan, Yuhong Liu, Zhichao Hu, Xiaozhi Wang, Lei Hou, Bin Xu, Juanzi Li. *TRAJDEBUG: Tracing Error Lifecycle to Identify Critical Failures in Long-Horizon Agent Trajectories.* preprint, 2026. arXiv:2608.06346.

**[32]** Guolin Ke, Qi Meng, Thomas Finley, Taifeng Wang, Wei Chen, Weidong Ma, Qiwei Ye, Tie-Yan Liu. *LightGBM: A Highly Efficient Gradient Boosting Decision Tree.* Advances in Neural Information Processing Systems 30 (NIPS 2017), 2017. <https://papers.nips.cc/paper_files/paper/2017/hash/6449f44a102fde848669bdd9eb6b76fa-Abstract.html>

**[33]** Stephan Tulkens, Thomas van Dongen. *Model2Vec: Fast State-of-the-Art Static Embeddings.* Zenodo, 2024. doi:10.5281/zenodo.17270888. <https://github.com/MinishLab/model2vec>

**[34]** Naveen Babu Narayanan Nair, Navanith Naveen Babu Nair. *When Should the Judge Be Asked? Gating LLM Judges in Rule-Based Root-Cause Attribution for Agent Failures.* preprint, 2026. arXiv:2612.08485.

**[35]** Mehmet Murat Huyut. *Same Question, Different Fault: Testing Agent Failure Attribution on Matched Traces.* preprint, 2026. arXiv:2612.30344.

**[36]** Ranjun Peng, Xuan Xie, Zhijie Wang. *ModCue: Model-Based Failure Attribution for LLM-Based Multi-Agent Systems.* preprint, 2026. arXiv:2612.26013.

**[37]** Junjie Wang, Yawen Wang, Mengzhuo Chen, Xiaofei Xie, Chunyang Chen, Fangwen Mu, Zhe Liu, Qing Wang. *A Survey for LLM Agent Trajectory Analysis: From Failure Attribution to Enhancement.* IEEE Transactions on Software Engineering, 2026. Pages 3406–3426. arXiv:2612.05702. doi:10.1109/TSE.2026.3717765.

<!-- REFERENCES:END -->
