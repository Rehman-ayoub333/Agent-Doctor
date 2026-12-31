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

**Last updated:** 1 Jan 2027, eighteenth session · **$11.8136 of $20 spent** · 1,645 tests pass ·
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
| `docs/decisions.md` | **All decisions (DEC-001…105, ADR-1…8). Newer entries override older docs**; changing one needs Rehman |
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

## 3. Current status (1 Jan 2027, eighteenth session)

**$0 spent, no API call. RQ3 said it was ready and was not: nine faults, all confirmed, all fixed,
each with a test that failed first.** Each report and DEC carries the detail; this points.

- 🔴 **TASK 1 — NINE FAULTS IN THE RQ3 PIPELINE, every one confirmed in the code at `bc62899`
  before anything was changed.** The commands were tested **as commands** — dry run, limit, resume —
  and **nothing tested that the five of them, run in order, produce a study**. The worst of them:
  seed sampling **threw away the clean traces it paid for** (so the CLI passed injection an empty
  tuple); injection kept candidates **without the replay that shows the fault broke the run**;
  `repair` ran with **no clean seeds**, so every regression count was 0 and **DEC-112 passed with
  nothing tested**; and `sorted(...)[:cap]` over names starting `F1`…`F6` meant **F5 and F6 would
  never have been repaired**. Also: a refused call would have **ended the study mid-run**, and the
  right/wrong diagnosis was keyed on a `run_id` that repeats across fault types.
- 📐 **DEC-114 — the interval resamples QUESTIONS, not traces.** One question yields up to six
  injected traces; resampling traces treated them as six independent observations. `n_questions` is
  now reported beside `n`, injection spreads over as many questions as possible, and **McNemar and
  Wilcoxon are kept with a note that they ignore the grouping**. Nothing else in DEC-091 or DEC-112
  moves.
- 💵 **RQ3 RE-PRICED, AND 03 §3.2 NO LONGER FITS.** A run is **5.865** calls (1,173 over 200), not
  the round 5, and injection's replay was **not priced at all**. The full plan is **$3.5271**, over
  the **$3.30** day. **The cap is not raised:** the quoted plan is the largest *balanced* one that
  fits — **24 per fault type, 96 traces, $3.2881, MDE 15.1 points** against 14.8 at 100.
- 🛠️ **TASK 2 — `Desk.live()` IS BUILT AND THE REAL COMMAND LINE IS DRIVEN END TO END.** All five
  seams on `LedgeredClient` → `LlmClient`, with a provider injected **below** it: a refused call, an
  empty reply, a **killed-and-resumed** run, and **all six fault types in table T8**.
- ⛔ **THE SPEND FREEZE WAS BEING SWALLOWED.** Every provider wraps `self.client()` in
  `except Exception: raise classify_error(exc)`, so **DEC-100's refusal came back as a
  `ProviderError`** and became a `TECHNICAL_FAILURE`. **Running RQ3 a day early would have produced
  a study of dropped pairs instead of a refusal.** `SpendFrozen` and `MissingApiKey` now pass
  through. (Also found: `admissibility` reloaded the embedding model on **every** candidate — 320 s
  for 60 — now cached, same weights, no result moves.)
- 📄 **TASK 3 — THE PAPER SAID 400 RUNS WHERE IT MEANS 280**, in §1.1, §5.6 and §8; "a framework
  effect is ruled out" is now "**alone** cannot explain the gap"; §8's "the method" is now **this
  frozen policy**; §5.6 says the cost claim holds **at the prices we paid**; the abstract is **250
  words** with 96% and 97% beside 103% and 104%. **406 words freed** for Rehman by moving this
  paper's history of its own earlier drafts to **Appendix A.5**. Main text **7,094 of 7,500**.
- 🧪 **TASK 4 — THE FIRST LABELLING ROUND IS STORED: 30 of 31 rows, 24 agreed, kappa 0.745
  [0.533, 0.914]** (10,000 resamples, seed 42). Reader A and reader B, never the names; the six
  differences in full; both sha256. **The unfilled row was left alone.** ⚠️ One or both readers saw
  the strong model's answer first on **2 or 3** runs, so this is an **upper bound** until Rehman
  confirms which. **Not in the paper.**

## 5. Milestones (re-dated 11 Dec, DEC-045)
| Milestone | Dates | Status |
|---|---|---|
| M1 Data foundation + first baseline | 11–24 Dec 2026 (⚡ target 16 Dec) | ✅ **done 11 Dec**, 5 days ahead of the fast-track target |
| Slack | 25–27 Dec | — |
| M2 Scorer v1 + frozen all-at-once baselines (🔒 prompt freeze **done 13 Dec**, 26 days before the 8 Jan deadline; ⚡ target was 28 Dec) | 28 Dec–17 Jan (⚡ target 17 Dec–3 Jan) | ⏳ **95%** — prompt **frozen 13 Dec**, strong arm run on all three sets, cheap arm now on a **daily free-tier runner** (DEC-070) with an estimated finish of **12 Jan**, inside the deadline. Seed 0: calibration set 100/100 **and Test B 120/120**; Test A not started |
| M3 Router (🔒 freeze 7 Feb; ⚡ target 17 Jan) | 18 Jan–7 Feb (⚡ target 4–17 Jan) | ⏳ **85% — 🔒 THE POLICY IS FROZEN, 22 Dec 2026** (`policy-freeze-v1`, post-call cascade τ = 0.80), **47 days before the 7 Feb deadline and 26 days before M3's window even opens**. What remains is applying it, which is M4 |
| M4 Final runs + results (🔒 novelty re-check 1 Feb; 🔒 frozen 28 Feb; ⚡ target 7 Feb) | 8–28 Feb (⚡ target 18 Jan–7 Feb) | — |
| M5 Paper draft (🔒 26 Mar 2027, fixed; ⚡ v1 to supervisor 28 Feb) | 1–26 Mar (⚡ from 8 Feb) | — |
| M6 RQ3 / ResearchDesk | 5 Apr–2 May | ⏳ **50% — THE BUILD IS COMPLETE AND VERIFIED END TO END; NONE OF THE EXPERIMENT HAS BEEN RUN.** Nine faults found on 1 Jan 2027 and fixed (`tests/test_rq3_pipeline_faults.py`), `Desk.live()` built and driven through the **real** CLI against a provider below the shared client, and the rules all decided: **DEC-091**, **DEC-107**, **DEC-112**, **DEC-114**. Re-priced, the day is **$3.2881** at 24 traces per fault type. **The previous 30% was generous**, and 50% is the midpoint between a tested build and a measured result. No paid call before 11 Jan 2027 |
| M7 Dashboard | 3–30 May (⚡ started 27 Dec 2026) | ⏳ **80% — ALL SEVEN PAGES BUILT on real data, read-only, hosted on Streamlit** (DEC-103), with 40 tests. Overview, Agent room (both sources), Runs, Diagnosis, Blame, Router and Lab; the three widths pass; nothing on any page is a constant copied from a report. **Upload is built too (DEC-106, 29 Dec)** — read in the browser, mocked answer, three widths checked. What is left: **Repair** (05b §5: added when it works, and it needs RQ3, which waits for 11 Jan 2027), the presented frame rate read with the window in front, and 05b §5.6's "11 of 181", which recomputes as 10 |
| M8 Final submission | 31 May–27 Jun | — |

## 5a. % complete (DEC-059 rule 3)

**Overall: 77.0%** · **Paper track (M1–M5): 91.4%** · *(1 Jan 2027, eighteenth session: **M6 30% → 50%**, and nothing else moved.* ⚠️ *The previous figure of 76.2% was arithmetic error, not judgement: DEC-059 rule 3's weights are M1 10, M2–M5 15 each, M6–M8 10 each, and applied to the README's own completion table they give* `10(1.00) + 15(1.00) + 15(1.00) + 15(0.90) + 15(0.70) + 10(0.50) + 10(0.80) + 10(0.00) = 77.0`*. At M6 = 30% that sum gives **75.0%**, which is what the README said all along: 76.2% was never a weighted sum of anything. The arithmetic is now printed in the README.)*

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

0-NEWEST (1 Jan 2027, eighteenth session). **Nothing is blocked. Four things are yours.**
  - **(a) 🔴 DO NOT TRUST A "READY" REPORT AGAIN WITHOUT AN END-TO-END RUN.** `rq3_readiness.md`
    said RQ3 was ready on 31 Dec; nine faults say it was not, and the page now carries that
    correction in its own words. What makes the claim defensible now is
    `tests/test_rq3_live_end_to_end.py`, not a sentence.
  - **(b) 💵 RQ3 IS $3.2881, NOT $2.7680, AND THE PLAN IS SMALLER.** 24 traces per fault type and
    96 RQ3 traces, because the day is $3.30 and the cap is not raised to fit a plan. The smallest
    detectable effect goes 14.8 → **15.1 points**. §4 and §6 of `reports/rq3_readiness.md` have the
    commands, the caps and seven stop conditions.
  - **(c) ✍️ YOU HAVE 406 WORDS** (`REHMAN_REWRITE.md`), freed by moving our own draft history to
    Appendix A.5. They are for **your five sections and the labelling result** — not for restoring
    detail an appendix now carries.
  - **(d) 🧪 TWO THINGS ON THE LABELLING.** Confirm **how many runs, and which**, were read after
    opening the strong model's answer (the report says 2 or 3 and treats the kappa as an upper
    bound until you say). Then finish the **real** sheets —
    `data/exports/AgentDoctor_Labelling_Page_Real.html`, 30 Test A errors — because `--cross`
    refuses until both sets are complete.
  - **(e) 🟢 $11.8136 of $20 spent; the lock holds until 11 Jan 2027**, and since 1 Jan it refuses
    *hard* rather than degrading into a technical failure. The only dated work outstanding is the
    **1 Feb novelty re-check** and the **28 Feb M4 freeze**.

*(Every superseded "Next step" block is in the archive.)*

## 7. Open questions for Rehman

**No question is open. Q-X closed on 31 Dec 2026 (DEC-111); the rest are answered, held or filed, and all of them are in the archive.**

**✅ Q-X — CLOSED 31 December 2026 by DEC-111: option (a).** The failure on real errors is the paper's **main finding**, not a caveat — the epigraph and abstract lead on the pair, §7 limitation 1 names the transfer failure as the central limitation, and §8 says that non-inferiority at essentially the full cost is not a result. **Option (b)** — a second study fitted on a calibration set drawn from both sources — is **named in §7 as the obvious next study and is not started**; refitting τ was never available (DEC-101 (c)). **The evidence added on 30–31 Dec all points the same way:** the two kinds of error differ measurably (**+14.2** and **+13.0** points of routing value, both clear of zero), holding the framework fixed rules out a pure framework effect and nothing else, a kinder metric rescues neither real set, and the cost correction of DEC-110 makes the third set **104.0%** of always-strong rather than 91%. **Its original wording, with the three options as filed, is in the archive.**

**⏸️ Q-W — HELD 22 Dec on instruction**, and parked rather than closed: leave the committed owner file alone. It stays untracked with `.gitignore` blocking `~$*`. **Its full wording, and the one condition that would reopen it, are in the archive.**

## 8. Session log (newest first, one line each)

**The last four. The other 38 are in the archive — the window is four rather than five because this file has a 25 KB limit and five of these lines is a third of it.**

- **1 Jan 2027 (eighteenth session)** — Claude Code: **🔴 RQ3 SAID IT WAS READY AND WAS NOT: NINE FAULTS, ALL CONFIRMED, ALL FIXED, EACH WITH A TEST THAT FAILED FIRST. $0, no API call.** The five commands were tested **as commands** — dry run, limit, resume — and **nothing tested that the five of them, run in order, produce a study**. Seed sampling **threw away the clean traces it paid for**, so the CLI passed injection an empty tuple; injection kept candidates **without the replay that shows the fault broke the run**, which `inject.py`'s own docstring requires; `repair` ran with **no clean seeds**, so every regression count was 0 and **DEC-112 passed with nothing tested**; `sorted(...)[:cap]` over names starting `F1`…`F6` meant **F5 and F6 would never have been repaired**; a refused call would have **ended the study mid-run** and a `TECHNICAL_FAILURE` was scored as a wrong answer; and the right/wrong diagnosis was keyed on a `run_id` that repeats across fault types. **DEC-114:** the interval resamples **QUESTIONS**, not traces — one question yields up to six — with `n_questions` beside `n`, injection spread over as many questions as possible, and McNemar and Wilcoxon kept **with a note that they ignore the grouping**. **Re-priced at the measured 5.865 calls per run and with injection's replay, 03 §3.2 is $3.5271 and does not fit the $3.30 day; the cap is NOT raised** — the quoted plan is the largest balanced one that does: **24 per fault type, 96 traces, $3.2881, MDE 15.1**. **`Desk.live()` is built and the REAL command line is driven end to end** against a provider below the shared client, with a refused call, an empty reply, a **killed-and-resumed** run and **all six fault types in T8**. ⛔ **The spend freeze was being swallowed into a TECHNICAL_FAILURE** — running RQ3 a day early would have produced a study of dropped pairs instead of a refusal — and `admissibility` reloaded the embedding model on every candidate (320 s for 60). Both fixed. **The paper said 400 runs where it means 280** (§1.1, §5.6, §8); "a framework effect is ruled out" became "**alone** cannot explain the gap"; §8's "the method" became **this frozen policy**; §5.6 now says the cost claim holds **at the prices we paid**; the abstract is **250 words** with 96% and 97% beside 103% and 104%; and **406 words were freed** for Rehman by moving this paper's history of its own earlier drafts to **Appendix A.5** — main text **7,094 of 7,500**, no limitation, negative result or protocol deviation dropped, no emoji left. **The first labelling round is stored: 30 of 31 rows, 24 agreed, kappa 0.745 [0.533, 0.914]**, reader A and reader B, six differences in full, both sha256, the unfilled row left alone, and an **upper bound** until Rehman confirms the 2 or 3 runs read after seeing the strong answer. **Overall 77.0%** from DEC-059's weights, with the arithmetic printed in the README; the previous 76.2% was arithmetic error. 1,645 passed, ruff clean, freeze OK, both paper checkers green, TMLR bundle rebuilt, $0 spent.

- **31 Dec 2026 (seventeenth session)** — Claude Code: **⛔ TWO PUBLISHED NUMBERS WERE WRONG IN OUR FAVOUR, AND RQ3 NOW HAS RULES AND A COMMAND LINE. $0, no API call.** **DEC-110:** every cost share on the third dataset divided by **cheap + strong**, but always-strong never makes the cheap call — so the frozen router costs **104.0%**, **not 91%**, and the locally fitted rule **77.3%, not 68%**. It is *more* expensive than the model it exists to avoid; **"barely cheaper" is withdrawn**. Nothing else moves, and re-running the results phase reproduced every other figure bit-for-bit. **`check_paper_consistency.py` now tests the basis of every cost share.** The paper also gained **two price regimes** (paid **38.1 / 103.1 / 104.0%**, like-for-like **31.5 / 96.4 / 97.0%**) and a new **§5.7** carrying the planted-against-real contrast (**+14.2**, **+13.0**), the two secondary metrics §4 promised and no results section reported, the largest gain still possible (**+1.3**, **+2.0**), the same system on both sides and the early warning — all post-hoc, each saying what it does **not** show, in **Appendices P–U**; main text **7,500 of 7,500**, nothing dropped. **DEC-111 closes Q-X on option (a).** **DEC-112:** `rq3.py` failed the whole study if **one** patch broke both clean tasks, but a "stable" task fails a later run **10.8% [4.5, 20.0]** of the time — so the old rule failed a **perfectly clean study 69.0%** of the time. New rule: **at most 5% of patches may break both** (0.12% false alarm), main rule untouched, and it is **not safe above a 16.3% flake rate**, which the plan says rather than raising the ceiling. **DEC-107 accepted with changes:** all **818** refused 400s carry `failed_generation`, so **the repair retry already fires and two attempts are already in force** — the accepted change is **one more** (runs lost **3.05% → 0.10%**) and it costs **$0.00**, because **all 913 refused calls are billed nothing**; the proposal's **$3.2823** was **$0.51 too high**. **DEC-109: Option A accepted as PLANNED, not cleared to spend**, and the **OpenAI batch transport is built** (22 mocked tests, no client constructed). Flags stay off. **DEC-113: RQ3 HAS A COMMAND LINE** — `seeds`, `inject`, `diagnose`, `repair`, `analyse`, every paid step with `--dry-run` (no client constructed), a cap in the code as well as `--limit-usd`, and resume from one artefact per unit of work; `seeds` writes the split **and its sha256**, `inject` **asks git** whether it is committed and exports **5 traces per fault type for a human**, `analyse` refuses dev seeds and reports the verdict, T8, **the dropped pairs**, the sensitivity and the split by right/wrong diagnosis; **`diagnose` is the cheap model only, so RQ3 does not test the router**, said in three places; the day is capped at **$3.30** and **one end-to-end test on mocks proves no client is created**. 1,596 passed, ruff clean, freeze OK, both paper checkers green, TMLR bundle rebuilt, $0 spent.

- **30 Dec 2026 (sixteenth session)** — Claude Code: **🔍 THE GAP BETWEEN PLANTED AND REAL IS MEASURABLE, SURVIVES HOLDING THE SYSTEM FIXED, AND WOULD HAVE BEEN CAUGHT ON DAY ONE WITHOUT LABELS. $0, no API call.** **DEC-108 fixed every comparison, metric, interval and reading BEFORE anything was computed.** Δ vs a matched control is **+13.3 [+8.3, +18.0]** planted against **−0.9** and **+0.3** real; no verdict moves under any price regime, but **103.1% → 96.4%** crosses 100%, so one headline sentence holds **only** under the mixed regime, and **§4 promises two metrics that no results section reports**. Hand-Crafted **is** Magentic-One, so the framework can be held fixed: Δ **+8.9 [+1.5, +15.6]** against **−0.1**. **The scorer is where it breaks — recall@3 89.4% → 18.2%.** DEC-093 §(h)'s label-free rule fires on both real sets in **100% of orders at a median n = 5** and on planted in **0.8%**, while the strict labelled rule never fires in time; Δ is exactly `Cov(escalation, gain)`, **checked against the bootstrap, worst gap 0.21 points**. A second labelling page covers **30 real** Test A errors, roster committed before anybody labels. 🔴 **PROPOSED DEC-109** (not approved, flag off) prices a second strong model from stored tokens: the like-for-like `gpt-6.2-sol` is **$4.12**, over its $2.50 limit; `gpt-6.1-terra` is **$2.06**; and **no OpenAI batch transport is built**. 1,484 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.

- **29 Dec 2026 (fifteenth session)** — Claude Code: **🗂️ PROGRESS.md IS 429 KB → 25 KB WITH THE HISTORY PROVED INTACT, THE UPLOAD PAGE IS BUILT, AND RQ3 TURNS OUT TO HAVE NO COMMAND LINE. $0, no API call.** `docs/PROGRESS_ARCHIVE.md` holds the whole of the old file unchanged and **a test reads the 429 KB version out of git and proves every line is still in one of the two**; rule 0 now says each session replaces §3 and the block it replaces is archived. **The Upload page (DEC-106)** reads the file **in the browser** — DEC-103 leaves no endpoint to post to — takes our own export and the Who&When format, shows steps, agents and problems **before any cost**, prices the call from `pricing.yaml`, and **mocks the answer with three places saying so**; checked in a browser for both schemas, **eight refusals**, a `<script>` payload that did not run, and the three widths. **RQ3 (TASK 3):** the refusals are measured — **200 of 1,173 calls at temperature 0.7, 17.05%**, Researcher ~52% — Groq's own reference shows our request is already the strictest the API offers, and **PROPOSED DEC-107** (not approved) adds a bounded re-ask for **+20% of calls**, built behind a flag that ships **off**. 🔴 **The binding gap is that seed sampling, injection, diagnosis, the arms and the table have no CLI at all**, so DEC-091's seed split cannot be produced. 1,443 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.



