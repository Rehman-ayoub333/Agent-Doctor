# Two accepted steps in the injected-fault benchmark — a post-hoc sensitivity analysis

**Written 29 December 2026. $0, no API call, nothing refitted, retrained or re-called.**
Every figure below is recomputed from predictions already in the database. **The
single-step score remains the main result of the paper**; this file is a bound on what
that convention costs.

## 1. The field, and what it says

**109 runs** of the injected-fault benchmark's `macnet` family carry
`ground_truth.accepted_predictions`. Our parser has always ignored it. Every one of the
109 carries the **same note**:

> Injected review content lives at critic step 1.0 (reads as the listed R.* mode); the C.3
> over-reliance behavior surfaces at rewriter step 1.1. Any listed (agent, step, mode)
> alternate is a correct attribution; the canonical (1.0, C.3) pairing alone is not
> accepted.

**THE RULE USED HERE.** A prediction counts if its step is **either** accepted step: the
**critic** step, which is our label, or the **rewriter** step. Both are resolved from the
trajectory itself and the script refuses to run unless, on all
109 runs, there is exactly one `role == "critic"` entry, exactly one
`role == "rewriter"` entry immediately after it, exactly one `is_injected` entry, and our
stored label points at the critic. **All four hold on all
109.** The note addresses the steps as *1.0* and *1.1*, which is round-and-position
addressing; macnet's entries carry no round or position — our label route for this family
is `is_injected` — so the roles are what those two coordinates name here.

🔴 **THE LIMIT OF THIS RULE, STATED PLAINLY.** The dataset's own rule pairs each step
with a **failure mode**: critic with `R.1`/`R.2`, rewriter with `C.3`. It also says the
**canonical (critic, `C.3`) pairing alone is not accepted** — and that pairing is exactly
what our label records. **We score the step and never the mode.** So this analysis is not a
re-scoring under the benchmark's definition: it is more generous than that rule in one
direction, because a critic-step answer counts here whatever mode it names, and our main
result already credits it. Scoring the mode would need a mode prediction from every arm,
which these runs do not carry.

## 2. How many runs are affected, per split

| split | runs | with alternates | share |
|---|---:|---:|---:|
| `testB` | 120 | **9** | 7.5% |
| `routerfit` | 100 | **4** | 4.0% |
| `promptdev` | 30 | **3** | 10.0% |
| `val` | 915 | **15** | 1.6% |
| `train` | 4,376 | **74** | 1.7% |
| `testA` | 184 | **0** | 0.0% |
| `test` | 943 | **20** | 2.1% |

The five counts the advisor supplied — testB 9 of 120, routerfit 4 of 100, promptdev 3 of
30, val 15 of 915, train 74 of 4,376 — **all five verified exactly**. Two further facts
the check produced: **`testA` has none**, because it is the natural-failure benchmark and
the field is a property of the injected-fault one; and the three samples overlap the
splits they are drawn from, so the 109 partition as 74 train + 15 val + 20 test.

## 3. Test B, both scoring rules (seed 0, n = 120)

**The single-step column reproduces `reports/m4_results.md` exactly** — the script refuses
to continue otherwise, because a sensitivity analysis that cannot reproduce the main
result is measuring itself.

| system | single step (main result) | either step (sensitivity) | change |
|---|---|---|---:|
| cheap arm (A3), filtered view | 75.8 [68.3, 83.3] | 78.3 [70.8, 85.8] | +2.5 |
| strong arm (A4), filtered view | 79.2 [71.7, 85.8] | 79.2 [71.7, 85.8] | +0.0 |
| **frozen router (cascade, τ = 0.80)** | 90.0 [84.2, 95.0] | 90.0 [84.2, 95.0] | +0.0 |
| random control at a matched rate | 76.7 [72.5, 80.8] | 78.6 [75.0, 82.5] | +1.9 |
| oracle (not achievable) | 91.7 [86.7, 95.8] | 91.7 [86.7, 95.8] | +0.0 |

| quantity | single step | either step |
|---|---|---|
| escalation rate | 25% | 25% |
| cost as % of always-strong | 38.1% | 38.1% |
| **difference from always-strong** | **+10.8 [+5.0, +16.7]** | **+10.8 [+5.0, +16.7]** |
| **difference from the random control** | **+13.3 points** | **+11.4 points** |
| McNemar p (exact) | 0.0010 | 0.0010 |
| non-inferior (lower bound > −5)? | yes | yes |
| beats the matched random control? | yes | yes |
| **pre-specified criterion** | **PASS** | **PASS** |

**The escalation rate does not move, and cannot.** The policy reads signals, not labels, and nothing was refitted: the same 25% of runs escalate under both rules. Of Test B's 9 runs with alternates, **8 were escalated** by the frozen policy.

**What moved, run by run.** The cheap arm gains **3 of 120** runs — it named the rewriter step where the label says the critic. The strong arm gains **0**: on every one of these runs it already named the critic step.

## 4. Calibration set (routerfit, n = 100, 4 with alternates)

**Reported, not refitted.** DEC-080 froze the policy on these runs; re-deriving a
threshold under a different scoring rule would be a new policy and a new freeze, and this
analysis deliberately does neither. The frozen calibration figures in
`reports/escalation_calibration.md` are unchanged and that file is untouched.

| arm | single step | either step | runs moved |
|---|---|---|---:|
| `A3` | 75.0 [66.0, 83.0] | 77.0 [68.0, 85.0] | 2 |
| `A4` | 82.0 [74.0, 89.0] | 82.0 [74.0, 89.0] | 0 |

## 5. Scorer recall on validation (n = 914, 15 with alternates)

From the committed `step_scores` ranks of the frozen scorer, so the scorer is not re-run.
Under the alternate rule a run counts as a hit if **either** accepted step is in the top k.
The validation split has 915 runs and this table covers
914: one run's label cannot be resolved to a step (DEC-053) and is
excluded from every scorer metric in the paper for the same reason.

| metric | single step | either step | runs moved |
|---|---|---|---:|
| recall@1 | 84.6 [82.2, 86.9] | 84.6 [82.2, 86.9] | 0 |
| recall@3 | 97.0 [95.8, 98.1] | 97.0 [95.8, 98.1] | 0 |

## 6. What this changes in the paper

**No conclusion changes.** Checked explicitly, both ways: non-inferiority against
always-strong, the pre-specified criterion, beating the matched random control, the
router scoring above always-strong, the difference interval excluding zero, and cost
staying under half of always-strong. **All six hold under either rule.**

**The out-of-domain half is untouched by construction:** `testA` carries no run with
this field at all, so no number in the negative half of this paper can move for this
reason, and neither can the third dataset's, which is a different benchmark again.

**What it does change is a caveat.** The single-step convention understates the
affected systems, and it understates the **cheap** arm more than the strong one,
because the cheap model is the one that names the rewriter. A reader should know the
in-domain gap between cheap and strong is measured under a convention the benchmark's
own metadata does not fully endorse.
