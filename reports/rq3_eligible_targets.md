# RQ3 — how many traces DEC-115 leaves eligible, per fault type

**1 January 2027. $0, no API call, no network.** Every number below is produced by
`scripts/rq3_eligible_targets.py` from the **stored calls of the 25 December trial** and nothing
else. Re-run it with `uv run python scripts/rq3_eligible_targets.py --questions 288`.

---

## 1. The question, and why it had to be asked

**DEC-115** (recorded today, citing **DEC-091** and **03 §3.3**) says a trace is eligible for a
fault type only if **at least one live model turn follows the injected step**. Before it,
`inject.valid_targets` exempted **F5** from the "leave a later step" rule, so F5 could be injected
into the **final** step of the trace. Nothing then follows it: `liveseams.replay_through` replays the
whole trace, the continuation is empty, the fault hook re-applies the injected text over the very
step both arms are trying to change, and **the final answer *is* the injected one on every attempt
in both arms, for ever**. That pair is not hard, it is impossible. It contributes a guaranteed 0 to
both arms, drags the pooled rates down, and enters table T8 as a fault type the Fixer was never
given a turn to repair.

The rule is right. **The question is what it costs**, and the answer is that it costs two of the six
fault types entirely.

## 2. What the trial says

200 runs, 40 questions, 25 December 2026, rebuilt from the ledger by the app's **own** control flow
(`app._parse_tool_call`, `app._reject_reason`, `app.MAX_REWORK`, `app.MAX_STEPS`). The traces
themselves were never stored; the replies were, one per row, and the app's turn order is
deterministic, so the step list follows from them.

| fault | what it needs (03 §3.3) | traces with an eligible target | share (95% CI) | targets per eligible trace |
|---|---|---:|---|---:|
| F1 corrupted evidence | a `search`/`read` tool result | 132 of 200 | **66.0%** [59.0, 72.5] | 1.30 |
| F2 dropped context | a Researcher message | 102 of 200 | **51.0%** [43.9, 58.1] | 1.01 |
| F3 plan drift | a Planner message | 161 of 200 | **80.5%** [74.3, 85.8] | 1.00 |
| F4 reasoning–action mismatch | a Researcher tool call | 132 of 200 | **66.0%** [59.0, 72.5] | 1.30 |
| **F5 ignored input** | **a Verifier message that is not the last step** | **2 of 200** | **1.0%** [0.1, 3.6] | 1.00 |
| **F6 incorrect verification** | **a Verifier message that is not the last step** | **2 of 200** | **1.0%** [0.1, 3.6] | 1.00 |

Intervals are Clopper–Pearson, which is used here rather than a normal approximation because two of
the counts are 2.

**The cause is one number: the Verifier sent the work back in 1 of 200 runs.** 03 §3.1 allows the
Verifier exactly one rework, and on this app it is the only thing that puts a Verifier turn anywhere
but last. Without a rework the Verifier speaks once, as the final answer, and both Verifier fault
types have nowhere to go.

⚠️ **Two assumptions, both stated in the script and both in the direction that flatters the supply.**
A tool call is taken to have returned evidence, because tool results are computed from the corpus and
the corpus is not in the ledger — assuming evidence lets *more* findings be accepted, which produces
*more* Verifier turns, so 1.0% is an **upper** bound. And correctness is not recoverable offline, so
these are counts over trace *shapes*, not over declared-stable seed tasks.

## 3. What 288 sampled questions would supply

03 §3.2 samples questions, keeps the stable ones, holds back 20 dev seeds, injects, and keeps what
the gate breaks. Four multipliers, in that order. The stable share is measured from the same trial
by `scripts/rq3_regression_rule.py`'s proxy and is **bracketed**, because the ledger cannot say which
answer-less runs were technical failures: **29 of 40 (72.5%)** with them excluded, **19 of 40
(47.5%)** with them counted as failures.

| | answer-less excluded | answer-less counted as failures |
|---|---:|---:|
| stable questions of 288 sampled | 208 | 136 |
| test-split questions after 20 dev seeds | 188 | 116 |
| **F1** kept traces at 03 §3.4's ~50% gate survival | 62 | 38 |
| **F2** | **47** | **29** |
| **F3** | 75 | 46 |
| **F4** | 62 | 38 |
| **F5** | **0** | **0** |
| **F6** | **0** | **0** |

⚠️ The 50% gate survival is 03 §3.4 step 5's own figure and is **the one number here that has never
been measured** — the gate did not exist until 1 January 2027.

## 4. The answer: 24 per fault type is not reachable, and not because of the budget

**F5 and F6 cannot be run at all.** At the measured 1.0% the whole 288-question plan yields **0 to 1**
eligible trace of each, against 24 wanted. No amount of the $3.30 changes that: the binding
constraint is the rework rate of the app, not money. Producing two T8 rows of *n* = 1 would be worse
than producing none — a row with one trace has an interval that spans everything and invites being
read as a fault type that was tested.

**F1–F4 are reachable at 36 each** on the optimistic end of the stability bracket, and F2 is the
scarcest at **29** on the pessimistic end.

## 5. The largest honest design

**Four fault types (F1–F4), 36 kept per type, 144 kept, 144 diagnosed, 96 RQ3 traces, $3.2881,
smallest detectable effect 15.1 points.**

This is **the same money, the same number of traces and the same power as the six-type plan quoted
on 1 January**, because the cost depends on `kept_per_fault × fault_types` (144 either way) and on
the trace count (96 either way), not on how many rows table T8 has. Nothing is being bought with the
two dropped rows; they were never obtainable.

**The pre-registered fallback, fixed now rather than on the day.** If any of the four types supplies
fewer than 36 kept traces after `seeds` has run, the design **balances at the scarcest type's
supply** and the report recomputes the smallest detectable effect rather than letting one type carry
fewer traces than the others. On the pessimistic bracket that is 29 per type → 116 kept → **77 RQ3
traces, MDE 16.9 points**. The cap is not raised to fit a plan and the design is not unbalanced to
fit a cap.

**F5 and F6 are reported as not reachable, with this measurement beside them**, in the results and
in the paper's limitations. They are not quietly absent.

## 6. The smallest detectable effect, at the real number of questions

DEC-114 makes the 95% interval resample **questions**, so the power of the study is bounded by the
question count, not the trace count. With problem 4 fixed, `injection_schedule` gives every question
**one** fault type before any question gets a second — so at 96 traces drawn from 116–188 eligible
test questions, **n_questions = n_traces = 96** and the question-level bootstrap costs no width at
all. The MDE is therefore the trace-level figure, **15.1 points**, extrapolated from DEC-091's
pre-registered power table at ψ = 0.3 (never measured, because RQ3 has never run).

**What the old loop would have cost, for comparison.** The advisor's run produced 24 traces from 4
questions. At 96 traces from 4 questions the effective *n* is 4, and the same extrapolation gives an
MDE of **74 points** — a study that could not detect anything at all. Problem 4 was not cosmetic.

| design | traces | questions | MDE (points) | cost |
|---|---:|---:|---:|---:|
| six types, 24 each (quoted 1 Jan) — **F5/F6 unobtainable** | 96 | 96 | 15.1 | $3.2881 |
| **four types, 36 each (proposed)** | **96** | **96** | **15.1** | **$3.2881** |
| four types, fallback at F2's pessimistic supply | 77 | 77 | 16.9 | under $3.30 |
| the old loop's concentration, for contrast | 96 | 4 | 74.0 | — |

## 7. What would change this

One thing, and it is a change to the app rather than to the plan: **making the Verifier state its
check before answering** would put a Verifier turn in every trace that is not the last step, and F5
and F6 would have ordinary supply. It is named here and **not done**: it changes the app three
months before the run, it changes every trace shape the trial measured, and RQ3's prompts would need
a new version and a new freeze. If a later design wants the Verifier fault types, that is the change
to make, deliberately and with the trial re-run — not a line added the week of the experiment.
