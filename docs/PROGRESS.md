# AgentDoctor — PROGRESS (read this first)

> **RULE FOR EVERY NEW CHAT AND EVERY CLAUDE CODE SESSION**
> 0. **THIS FILE STAYS SHORT — 25 KB, asserted by `tests/test_progress_size.py`.** Each session
>    **replaces** the status block in §3; the block it replaces is appended to
>    **`docs/PROGRESS_ARCHIVE.md`, unchanged**, along with the superseded "Next step". **Nothing is
>    ever deleted** — the archive is the history, and every line this file has ever held is still
>    in one of the two. Do not grow §3 past 10 lines or re-summarise what the archive already says.
> 1. Read this file **first**, before doing anything else.
> 2. Then read only the docs that the "Next step" section points to.
> 3. At the end of the session, or after each finished task, **update this file**:
>    - update "Current status" and "Next step";
>    - add one line to the session log;
>    - list any new decisions (and add them to `docs/decisions.md`).
> 4. Commit the update: `docs: update progress`. Use real timestamps; never squash or rebase.
> 5. **Advisor loop (DEC-050):** Claude Code is the only one that commits here. It ends each session with a HANDOFF block; Rehman pastes it to the planning chat (advisor), which sends back doc changes + the next prompt.

**Last updated:** 1 Jan 2027, nineteenth session · **$11.8136 of $20 spent** · 1,680 tests pass ·
`agentdoctor freeze` OK · both paper checkers green.

**The project in one line:** a cheap ML step scorer feeds a router that decides, per failed
multi-agent run, whether to trust a cheap LLM's failure attribution or escalate to a strong one,
reported as a cost–accuracy curve. The five-line version, the research questions and §1 of this
file are in `docs/08_spec_freeze.md` and [`PROGRESS_ARCHIVE.md`](PROGRESS_ARCHIVE.md).

## 2. Where everything is

- Repo: `F:\PIAIC_6_PROJECTS\Agent_Detector`, branch **`main`** (DEC-048). **Claude Code is the
  only writer** (DEC-050).
- **Newer entries in `docs/decisions.md` override older docs.** Where a doc and a decision disagree,
  the decision wins; where this file and a doc disagree, this file wins.

| Doc | What it is |
|---|---|
| `docs/08_spec_freeze.md` | **Master summary**: frozen scope, stack, versions, gates |
| `docs/decisions.md` | **All decisions (DEC-001…116, ADR-1…8). Newer entries override older docs**; changing one needs Rehman |
| `docs/03_data_spec.md` | Data, splits, leakage rules (**§8 overrides earlier sections**) |
| `docs/04_system_spec.md` | Scorer, router, Diagnoser/Fixer schemas, taxonomy, evaluation tables |
| `docs/05_dashboard_design.md` · `docs/05b_frontend_spec.md` | The dashboard design (May) and **the front-end spec, fifth version** — built under DEC-102/103; where the text and the prototype differ on looks, the prototype wins |
| `docs/06_technical_spec.md` · `docs/07_plan_risks.md` · `docs/09_claude_code_milestone1.md` | Stack and DB schema · week-by-week plan and risks · the M1 prompt |
| `docs/paper/submission.md` · `draft.md` · `references.bib` | **The paper.** Rehman is writing his parts — do not edit either `.md` |
| `docs/paper/REHMAN_REWRITE.md` | **The five sections Rehman writes himself**, each with its facts and where to check them. No draft prose, on purpose |
| `docs/paper/tmlr/` | **The TMLR submission, generated** by `scripts/build_tmlr.py`, anonymous, style pinned. No PDF is built here |
| `docs/RESULTS.md` · `METHOD.md` · `COST.md` · `RELATED_WORK.md` · `STATUS_HISTORY.md` | The long sections moved out of the README (26 Dec) |
| `docs/RUN_DAILY.md` | **How Rehman runs the cheap arm** (DEC-070) |
| `reports/` | One file per experiment or check, dated. `reference_snapshots/` holds what each source said on the day |
| `docs/PROGRESS_ARCHIVE.md` | **The history**: every superseded status, next step, budget snapshot, answered question and session-log line, unchanged |
| `docs/PROPOSAL_same_app_planted_vs_natural.md` | ⛔ **DROPPED under DEC-098**, kept as the record of a design that failed its own go/no-go limits |

**Files that bind rather than describe** — code reads these, so a change to one changes results:

| File | What it binds |
|---|---|
| `configs/frozen.yaml` | **The prompt freeze (DEC-069) and the policy freeze (DEC-080, corrected by DEC-104).** sha256 of every prompt and artefact, plus the budgets, pacing, prompt cap and filter width a frozen result was produced under. `freeze.py` enforces it — `run_arm` refuses to spend if anything drifted. Verify with `agentdoctor freeze` |
| `configs/models.yaml` | Model ids, roles and per-experiment caps — the **only** place a model id may come from (09 rule 11). Its **`spend_freeze: until: 2027-01-11`** is DEC-100's date gate, enforced at every provider-client constructor; **there is no environment variable**, so lifting it early means committing a change to this file |
| `configs/pricing.yaml` | Dated list prices with their source URL and check date, standard and batch (DEC-014, DEC-047, DEC-064) |
| `prompts/diagnoser_v0.md`, `prompts/fewshot_wwp_train.json` | The frozen prompt and its train-split examples. **Do not edit**: a change needs a new version, a new DEC and a new freeze |
| `results/arm_runs.md` | One row per finished arm run. **No accuracy column, on purpose** (DEC-060) |

## 3. Current status (1 Jan 2027, nineteenth session)

**$0, no API call. RQ3's five commands were fixed this morning and broke again this afternoon:
EIGHT MORE PROBLEMS, every one confirmed by RUNNING the code, four of which would have produced a
result that looked good while the fix did nothing.** Each report and DEC carries the detail.

- 🔴 **A MOCKED DESK CANNOT SEE ANY OF THESE, WHICH IS WHY ROUND ONE MISSED THEM.** Round one asked
  whether the five commands fit together, not **what the harness sent**. All 16 tests in
  `tests/test_rq3_live_faults_round2.py` (each failing first) drive the **real command line** or
  `Desk.live()` with a provider below the shared client, and assert on the prompts that left it.
- 🔴 **THE FOUR THAT FLATTERED THE FIX.** (1) The **regression arm was empty** — it replayed the
  clean trace out of storage, so **a patch that destroys the app scored 0 regressions**, the count
  DEC-112 reads. (2) The **candidate was stored, not the replayed failing run**, so the diagnoser and
  Fixer saw the clean run's correct ending. (3) **Control attempt 0 was the cached gate run** — same
  prefix, no patch, seed 0 — so the cache returned the run kept *because* it was wrong, leaving two
  real tries against three. (4) **Every fault type on one question**: 24 traces from 4, and DEC-114
  resamples questions, so the effective *n* was 4 and the detectable effect **74 points**.
- 🔴 **AND FOUR MORE.** A **technical failure** was a wrong answer in the live path; a **budget stop,
  spend freeze, missing key or exhausted rate limit** became a dropped pair in every remaining trace
  and **exited 0**; **counts were rebuilt from zero**, so a resume re-paid for rejected candidates;
  and **F5 could land on the last step**, where neither arm can pass. The `inject` projection also
  omitted the admissibility replay, the larger half of its price.
- 📐 **DEC-115 — ELIGIBILITY COSTS TWO FAULT TYPES.** A trace is eligible only if **a live model turn
  follows the injected step**. Measured from the trial ($0, `reports/rq3_eligible_targets.md`): F1
  **66.0%**, F2 **51.0%**, F3 **80.5%**, F4 **66.0%** of clean traces have a target — **F5 and F6
  1.0% [0.1, 3.6]**, the Verifier having sent work back in **1 of 200 runs**. Unreachable at any
  budget. **The design: four types, 36 each, 144 kept, 96 traces, $3.2881, MDE 15.1** — the same
  money and power as six types; fallback at the scarcest supply (29 → 77 traces → **16.9**).
  **n_questions = n = 96**, so DEC-114's unit now costs no width.
- 🧪 **THE NULL TEST SAYS THE RULE IS CALIBRATED — AND FOUND A NINTH PROBLEM.** Over **1,000
  simulated studies** with a patch that does nothing it fires on **1.90% / 2.40% / 3.00%** at
  per-run rates 0.20 / 0.35 / 0.50 (2.5% claimed, one-sided); a **34-point** effect is found
  **99.80%** of the time; at the ~15-point floor, 67.6%. ⛔ **Asking the same question of the
  ANALYSIS found that one lucky pair read as "PASS … 100.0% [100.0, 100.0], lower bound above
  0"** — a zero-width interval on one observation, reachable whenever a stopped `repair` leaves a
  few outcomes on disk. Under two pairs the interval is now the whole range and the verdict says
  **TOO FEW PAIRS**.
- 📅 **DEC-116 — THE PAID RQ3 RUN MOVES TO FEBRUARY 2027; NOTHING FOR RQ3 RUNS ON 11 JANUARY.**
  Agrees with DEC-085. DEC-100 lifting is permission, not an instruction. It opens with a **pilot of
  at most $0.30 ($0.0318 projected) whose traces a person reads**.
- 📄 **FOUR CORRECTIONS.** The round-one roster is **22 router-fit + 9 prompt-dev**, not "the Test B
  runs" — a DEC-060 violation that did not happen, **and a test pinned it**. Limit 3's unsupported
  claim and its "upper bound" reading are gone. `gaia_magentic-one_0031` was confirmed **after the
  lock**, outside the 30 rows. The abstract's **31% is 32%**.

## 5. Milestones (re-dated 11 Dec, DEC-045)
| Milestone | Dates | Status |
|---|---|---|
| M1 Data foundation + first baseline | 11–24 Dec 2026 (⚡ target 16 Dec) | ✅ **done 11 Dec**, 5 days ahead of the fast-track target |
| Slack | 25–27 Dec | — |
| M2 Scorer v1 + frozen all-at-once baselines (🔒 prompt freeze **done 13 Dec**, 26 days before the 8 Jan deadline; ⚡ target was 28 Dec) | 28 Dec–17 Jan (⚡ target 17 Dec–3 Jan) | ⏳ **95%** — prompt **frozen 13 Dec**, strong arm run on all three sets, cheap arm now on a **daily free-tier runner** (DEC-070) with an estimated finish of **12 Jan**, inside the deadline. Seed 0: calibration set 100/100 **and Test B 120/120**; Test A not started |
| M3 Router (🔒 freeze 7 Feb; ⚡ target 17 Jan) | 18 Jan–7 Feb (⚡ target 4–17 Jan) | ⏳ **85% — 🔒 THE POLICY IS FROZEN, 22 Dec 2026** (`policy-freeze-v1`, post-call cascade τ = 0.80), **47 days before the 7 Feb deadline and 26 days before M3's window even opens**. What remains is applying it, which is M4 |
| M4 Final runs + results (🔒 novelty re-check 1 Feb; 🔒 frozen 28 Feb; ⚡ target 7 Feb) | 8–28 Feb (⚡ target 18 Jan–7 Feb) | — |
| M5 Paper draft (🔒 26 Mar 2027, fixed; ⚡ v1 to supervisor 28 Feb) | 1–26 Mar (⚡ from 8 Feb) | — |
| M6 RQ3 / ResearchDesk | 5 Apr–2 May | ⏳ **45% — THE BUILD IS COMPLETE AND VERIFIED AGAINST A REAL PROVIDER; NONE OF THE EXPERIMENT HAS BEEN RUN.** Nine faults on 1 Jan 2027 and **eight more the same day**, once the live seams were driven with a fake provider; four would have flattered the fix (`tests/test_rq3_live_faults_round2.py`). The success rule's false-positive rate is now **measured** — 1.9–3.0% over 1,000 null studies against the 2.5% claimed, and a 34-point effect found 99.8% of the time (`tests/test_rq3_null_study.py`). **DEC-115 costs two fault types** (F5 and F6 need a Verifier turn that is not the last step: **1.0% [0.1, 3.6]** of clean traces), so T8 has **four** rows and the design is **36 per type, 96 traces, $3.2881, MDE 15.1** — the same money and power. Rules: **DEC-091**, **107**, **112**, **114**, **115**, **116**. **50% was claiming the null test on credit.** No paid RQ3 call before **February 2027** (DEC-116) |
| M7 Dashboard | 3–30 May (⚡ started 27 Dec 2026) | ⏳ **80% — ALL SEVEN PAGES BUILT on real data, read-only, hosted on Streamlit** (DEC-103), with 40 tests. Overview, Agent room (both sources), Runs, Diagnosis, Blame, Router and Lab; the three widths pass; nothing on any page is a constant copied from a report. **Upload is built too (DEC-106, 29 Dec)** — read in the browser, mocked answer, three widths checked. What is left: **Repair** (05b §5: added when it works, and it needs RQ3, which waits for 11 Jan 2027), the presented frame rate read with the window in front, and 05b §5.6's "11 of 181", which recomputes as 10 |
| M8 Final submission | 31 May–27 Jun | — |

## 5a. % complete (DEC-059 rule 3)

**Overall: 76.5%** · **Paper track (M1–M5): 91.4%** · *(1 Jan 2027, nineteenth session: **M6 50% →
45%**, and nothing else moved. The weights are M1 10, M2–M5 15 each, M6–M8 10 each, and applied to
the README's own completion table they give* `10(1.00) + 15(1.00) + 15(1.00) + 15(0.90) + 15(0.70) +
10(0.45) + 10(0.80) + 10(0.00) = 76.5`*. The arithmetic is printed in the README. **M6 goes down
because 50% was claiming this morning's end-to-end test as evidence the pipeline is sound, and eight
more problems said it was not.** What it gains is the measured null rate; what it loses is two fault
types DEC-115 shows were never obtainable.)*

## 6. Budget ledger summary

**Re-read it with `agentdoctor budget` rather than trusting this snapshot to the last cent.** Older
snapshots — 23 Dec, 22 Dec and before — are in the archive.

- Paid: **$11.8136** of $20 · list price the same (DEC-014) · **$8.1864 left** · **8,292 calls**.
- **The last session that spent anything was 25 Dec** (eighth): **$3.1498** on the third dataset —
  `third_main` $2.9370 of its $4.50 cap, `third_haiku` $0.1270 of $0.44, and `third_opus` $0.0858 of
  $2.25, which **stopped at its cap by the pre-registered rule** after five smoke calls. Every group
  was gated by a 5-run smoke test and a projection from measured tokens; the guard refused twice,
  both times correctly. The arithmetic is in the archive and in `reports/third_opus_stopped.md`.
- ⚠️ **The per-purpose caps now sum to $27.19, not $20** (DEC-099 added three worth $7.19). The
  **$20 global cap is what binds**, a per-purpose cap can only refuse sooner than it, and three
  tests pin all of that.

## 4. Next step (do these in order)

0-NEWEST (1 Jan 2027, nineteenth session). **Nothing is blocked. Four things are yours.**
  - **(a) 🔴 ROUND TWO'S LESSON IS NOT ROUND ONE'S.** Round one's tests drove the five commands;
    they did not drive a **provider**. Eight problems lived in what the harness sent — which prompt,
    which seed, whether a live turn happened. **A seam is not tested until a fake provider has seen
    its prompts.**
  - **(b) 📅 DEC-116: THE PAID RQ3 RUN IS FEBRUARY 2027, AND NOTHING FOR RQ3 RUNS ON 11 JANUARY.**
    This agrees with DEC-085; 11 January is DEC-100's freeze lifting, which is permission to spend
    and not an instruction. It opens with a **pilot of at most $0.30** ($0.0318 projected) **whose
    traces you read** before the rest is released. A green test suite is what 31 December had.
  - **(c) 📐 T8 WILL HAVE FOUR ROWS, AND IT IS NOT THE BUDGET.** The Verifier sent work back in **1
    of 200 trial runs**, so **1.0% [0.1, 3.6]** of clean traces can carry F5 or F6. The design is
    **36 per type over F1–F4, 96 traces, $3.2881, MDE 15.1** — the same money and power. The only
    thing that would change it is a Verifier prompt that states its check before answering: a change
    to the **app**, needing a new version and a new freeze, named in
    `reports/rq3_eligible_targets.md` §7 and not done.
  - **(d) 🧪 THE LABELLING, UNCHANGED BUT FOR ONE ROW.** Reader A confirmed `gaia_magentic-one_0031`
    as `different_mistake` **after the lock**, so it does not enter the 30-row agreement and is
    available to round two. Still outstanding: **which** 2 or 3 runs were read after the strong
    answer was opened, and the **real** sheets (`data/exports/AgentDoctor_Labelling_Page_Real.html`,
    30 Test A errors) — `--cross` refuses until both sets are complete.
  - **(e) 🟢 $11.8136 of $20 spent.** The only dated work outstanding is the **1 Feb novelty
    re-check** and the **28 Feb M4 freeze**. RQ3 is after both.

*(Every superseded "Next step" block is in the archive.)*

## 7. Open questions for Rehman

**No question is open.** Q-X closed on 31 Dec 2026 (**DEC-111**, option (a): the failure on real
errors is the paper's **main finding**, not a caveat — the epigraph and abstract lead on the pair,
§7 limitation 1 names the transfer failure as the central limitation, and a second study fitted on a
mixed calibration set is named in §7 as the obvious next study and **is not started**). **⏸️ Q-W is
HELD, 22 Dec, on instruction**: leave the committed owner file alone; it stays untracked with
`.gitignore` blocking `~$*`. **The full wording of both, the three options as filed, and Q-W's one
reopening condition are in the archive (§7-old and earlier).**

## 8. Session log (newest first, one line each)

**The last four. The other 39 are in the archive — the window is four rather than five because this file has a 25 KB limit and five of these lines is a third of it.** ⚠️ **THREE of these four lines are SHORTENED here and carried in full in the archive (§8-old).** At 3,955, 3,028 and 2,959 characters the nineteenth, eighteenth and seventeenth sessions' lines would not fit a four-line window inside 25 KB. **Nothing is deleted** — the archive has the whole of each, unchanged.

- **1 Jan 2027 (nineteenth session)** — Claude Code: **🔴 THE FIVE COMMANDS WERE FIXED THIS MORNING AND BROKE AGAIN THIS AFTERNOON: EIGHT MORE PROBLEMS, EVERY ONE CONFIRMED BY RUNNING THE CODE, FOUR OF WHICH WOULD HAVE PRODUCED A RESULT THAT LOOKED GOOD WHILE THE FIX DID NOTHING. $0, no API call.** Round one's tests drove a **mocked desk**, which cannot see which prompt reached the provider, which seed the cache was keyed on, or whether a live turn happened — so all eight are reproduced against the **real command line or `Desk.live()`** with a provider below the shared client (`tests/test_rq3_live_faults_round2.py`, 16 tests, each failing first). **The four that flattered the fix:** an **empty regression arm** that scored a patch destroying the app as 0 regressions, the count DEC-112 reads; the **candidate stored instead of the replayed failing run**, so the diagnoser and Fixer saw the clean ending; **control attempt 0 served from the cache as the gate run kept *because* it answered wrongly**, leaving two real tries against three; and **every fault type on one question** — 24 traces from 4, effective *n* of 4 under DEC-114. **And four more:** a technical failure scored as a wrong answer in the live path; a budget stop, spend freeze, missing key or exhausted rate limit written into every remaining trace as a dropped pair with **exit 0**; counts rebuilt from zero so a resume re-paid for rejected candidates; and **F5 landing on the last step**, where neither arm can pass. The `inject` projection also omitted the admissibility replay, the larger half of its price. **DEC-115:** a trace is eligible only if **a live model turn follows the injected step** — measured from the trial ($0), F1 **66.0%**, F2 **51.0%**, F3 **80.5%**, F4 **66.0%** of clean traces have a target and **F5/F6 1.0% [0.1, 3.6]**, the Verifier having sent work back in **1 of 200 runs**. Unreachable at any budget, so the largest honest design is **four types, 36 each, 96 traces, $3.2881, MDE 15.1** — the same money, traces and power. **The null test:** over **1,000 simulated studies** with a patch that does nothing the rule fires on **1.90% / 2.40% / 3.00%** against the one-sided **2.5%** claimed, and a **34-point** effect is found **99.80%** of the time. **DEC-116: the paid RQ3 run moves to FEBRUARY 2027 and nothing for RQ3 runs on 11 January**, opening with a **$0.30 pilot whose traces a person reads**. **Four corrections:** the round-one roster is **22 router-fit + 9 prompt-dev**, not "the Test B runs" — a DEC-060 violation that did not happen, **and a test pinned it**; limit 3's unsupported claim and its "upper bound" reading are withdrawn; `gaia_magentic-one_0031` was confirmed **after the lock**, outside the 30 rows; the abstract's **31% is 32%**. **Overall 76.5%** (M6 50% → 45%). A **ninth** problem came out of the review itself: one lucky pair read as a PASS on a zero-width interval, now **TOO FEW PAIRS**. 1,682 passed, ruff clean, freeze OK, both paper checkers green, $0 spent. **The line in full is in the archive (§8-old).**


- **1 Jan 2027 (eighteenth session)** — Claude Code: **🔴 RQ3 SAID IT WAS READY AND WAS NOT: NINE FAULTS, ALL CONFIRMED, ALL FIXED, EACH WITH A TEST THAT FAILED FIRST. $0, no API call.** The five commands were tested **as commands** — dry run, limit, resume — and **nothing tested that the five of them, run in order, produce a study**. Seed sampling **threw away the clean traces it paid for**; injection kept candidates **without the replay that shows the fault broke the run**; `repair` ran with **no clean seeds**, so every regression count was 0 and **DEC-112 passed with nothing tested**; `sorted(...)[:cap]` over names starting `F1`…`F6` meant **F5 and F6 would never have been repaired**; a refused call would have **ended the study mid-run**; and the right/wrong diagnosis was keyed on a `run_id` that repeats across fault types. **DEC-114:** the interval resamples **QUESTIONS**, not traces. **Re-priced at the measured 5.865 calls per run and with injection's replay, 03 §3.2 is $3.5271 and does not fit the $3.30 day; the cap is NOT raised** — the quoted plan was **24 per fault type, 96 traces, $3.2881, MDE 15.1**. **`Desk.live()` is built and the REAL command line is driven end to end.** ⛔ **The spend freeze was being swallowed into a TECHNICAL_FAILURE** — running RQ3 a day early would have produced a study of dropped pairs instead of a refusal — and `admissibility` reloaded the embedding model on every candidate. **The paper said 400 runs where it means 280**; the abstract is **250 words**; **406 words were freed** for Rehman via Appendix A.5; main text **7,094 of 7,500**. **The first labelling round is stored: 30 of 31 rows, 24 agreed, kappa 0.745 [0.533, 0.914]**, both sha256, the unfilled row left alone. 1,645 passed, ruff clean, freeze OK, both paper checkers green, $0 spent. **The line in full is in the archive (§8-old).**


- **31 Dec 2026 (seventeenth session)** — Claude Code: **⛔ TWO PUBLISHED NUMBERS WERE WRONG IN OUR FAVOUR, AND RQ3 NOW HAS RULES AND A COMMAND LINE. $0, no API call.** **DEC-110:** every cost share on the third dataset divided by **cheap + strong**, but always-strong never makes the cheap call — so the frozen router costs **104.0%, not 91%**, and the locally fitted rule **77.3%, not 68%**. It is *more* expensive than the model it exists to avoid; **"barely cheaper" is withdrawn.** Every other figure reproduced bit-for-bit, and `check_paper_consistency.py` now tests the **basis** of every cost share. The paper gained **two price regimes** (paid 38.1 / 103.1 / 104.0%, like-for-like 31.5 / 96.4 / 97.0%) and a new **§5.7**; main text **7,500 of 7,500**, nothing dropped. **DEC-111 closes Q-X on option (a).** **DEC-112:** the old regression rule failed a **perfectly clean study 69.0%** of the time at the measured 10.8% flake rate; the new one is a **5% ceiling on the share of patches breaking both** (0.12% false alarm), unsafe above a **16.3%** flake rate, which the plan says rather than raising. **DEC-107 accepted with changes:** all 818 refused 400s carry `failed_generation`, so two attempts were **already** in force; the accepted change is one more, at **$0.00**, and the proposal's $3.2823 was **$0.51 too high**. **DEC-109: Option A accepted as PLANNED, not cleared to spend**, with the OpenAI batch transport built (22 mocked tests). **DEC-113: RQ3 HAS A COMMAND LINE** — `seeds`, `inject`, `diagnose`, `repair`, `analyse`, every paid step with `--dry-run`, a cap in the code as well as `--limit-usd`, and resume from one artefact per unit of work; **`diagnose` is the cheap model only, so RQ3 does not test the router**, said in three places. 1,596 passed, ruff clean, freeze OK, both paper checkers green, $0 spent. **The line in full is in the archive (§8-old).**


- **30 Dec 2026 (sixteenth session)** — Claude Code: **🔍 THE GAP BETWEEN PLANTED AND REAL IS MEASURABLE, SURVIVES HOLDING THE SYSTEM FIXED, AND WOULD HAVE BEEN CAUGHT ON DAY ONE WITHOUT LABELS. $0, no API call.** **DEC-108 fixed every comparison, metric, interval and reading BEFORE anything was computed.** Δ vs a matched control is **+13.3 [+8.3, +18.0]** planted against **−0.9** and **+0.3** real; no verdict moves under any price regime, but **103.1% → 96.4%** crosses 100%, so one headline sentence holds **only** under the mixed regime, and **§4 promises two metrics that no results section reports**. Hand-Crafted **is** Magentic-One, so the framework can be held fixed: Δ **+8.9 [+1.5, +15.6]** against **−0.1**. **The scorer is where it breaks — recall@3 89.4% → 18.2%.** DEC-093 §(h)'s label-free rule fires on both real sets in **100% of orders at a median n = 5** and on planted in **0.8%**, while the strict labelled rule never fires in time; Δ is exactly `Cov(escalation, gain)`, **checked against the bootstrap, worst gap 0.21 points**. A second labelling page covers **30 real** Test A errors, roster committed before anybody labels. 🔴 **PROPOSED DEC-109** (not approved, flag off) prices a second strong model from stored tokens: the like-for-like `gpt-6.2-sol` is **$4.12**, over its $2.50 limit; `gpt-6.1-terra` is **$2.06**; and **no OpenAI batch transport is built**. 1,484 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.