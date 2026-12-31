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

**Last updated:** 31 Dec 2026, seventeenth session · **$11.8136 of $20 spent** · 1,596 tests pass ·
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

## 3. Current status (31 Dec 2026, seventeenth session)

**$0 spent, no API call. Two published numbers were wrong and are corrected; RQ3 now has rules and
a command line, both mocked.** Each report and DEC carries the detail; this points.

- ⛔ **TASK 1a — A PUBLISHED COST SHARE WAS WRONG IN OUR FAVOUR AND IS CORRECTED EVERYWHERE
  (DEC-110).** `scripts/third_results.py` divided by **cheap + strong**; always-strong never makes
  the cheap call. The frozen router costs **104.0%** of always-strong on the third dataset, **not
  91%** — *more* than the model it exists to avoid, so **"barely cheaper" is withdrawn** — and the
  locally fitted rule **77.3%, not 68%**. **Nothing else moves:** no accuracy, interval, Δ or
  verdict, and re-running the results phase reproduced every other figure bit-for-bit. Test A and
  Test B were always strong-only. **The paper checker now tests the basis of every cost share**
  (17 tests).
- 📄 **TASK 1b–1g — THE PAPER IS CORRECTED, 7,500 of 7,500 words, both checkers green.** Prices
  given in two regimes (paid **38.1 / 103.1 / 104.0%**, like-for-like **31.5 / 96.4 / 97.0%**, §3.5
  and Appendix P) with every price-dependent sentence reworded. New **§5.7**: the planted-against-real
  contrast (**+14.2**, **+13.0**), the two secondary metrics §4 promised and never reported, the
  largest gain still possible (**+1.3**, **+2.0**), the same system on both sides and the early
  warning — all labelled post-hoc, each saying what it does **not** show, with **Appendices P–U**.
  No limitation and no negative result dropped; §6.4/§6.5 moved to Appendix U. TMLR bundle rebuilt.
- ✅ **TASK 1f — Q-X IS CLOSED: option (a), DEC-111.** The failure on real errors is the main
  finding. Option (b) is named in §7 as the next study and is not started.
- ⛔ **TASK 2a — RQ3'S REGRESSION RULE WAS A TEST OF THE HARNESS (DEC-112).** `rq3.py` failed the
  whole study if **one** patch broke both its clean tasks — but a task is only *declared* stable on
  3 agreeing runs, and the stored trial calls say such a task fails a later run **10.8% [4.5, 20.0]**
  of the time, so the old rule failed a **perfectly clean study 69.0%** of the time. **New rule: at
  most 5% of patches may break both** (0.12% false alarm). **The main rule is untouched.** ⚠️ Above
  a **16.3%** flake rate the new rule is not safe either, and the plan says the arm is uninformative
  rather than raising the ceiling.
- ✅ **TASK 2b — DEC-107 ACCEPTED WITH CHANGES, and the change is the number.** All **818** refused
  400s carry `failed_generation`, so **DEC-034's repair retry already fires and two attempts are
  already in force** — the proposal was sized against one. The accepted change is **one more
  attempt** (runs lost **3.05% → 0.10%**, the smallest limit inside the 1% ceiling), the **same in
  every arm**, and **it costs $0.00**: all **913** refused calls are billed nothing. The proposal's
  **$3.2823** was **$0.51 too high**; the real cost is **quota**, +16.8% of attempts. Dropping the
  pair stays the main rule, and a sensitivity that flips the verdict reports **NOT ESTABLISHED**.
- 🧾 **TASK 2c — DEC-109: OPTION A ACCEPTED AS PLANNED, NOT CLEARED TO SPEND.** `gpt-6.1-terra`,
  both test sets, $2.50 limit, worst case $2.058. **The flag stays off.** The one thing that was
  missing is built: **`llm/openai_batch.py`**, the OpenAI Batch API — JSONL upload, polling, and
  **both** result files read — with **22 mocked tests and no client constructed in any of them**.
- 🛠️ **TASK 3 — RQ3 HAS A COMMAND LINE (DEC-113), AND IT IS THE GAP THAT WAS BINDING.**
  `agentdoctor researchdesk` gained **`seeds`, `inject`, `diagnose`, `repair`, `analyse`**. Every
  paid step: `--dry-run` **constructs no client** (the seeds dry run does not even fetch the
  question list), `--limit-usd` **and a cap in the code** refuse **before the first call**, and
  each resumes from one artefact per unit of work. `seeds` writes the split **and its sha256**;
  `inject` **asks git** whether the split is committed and **exports 5 traces per fault type for a
  human to read**; `analyse` refuses dev seeds and reports the verdict, T8, **the dropped pairs**,
  the sensitivity check and the split by right/wrong diagnosis. ⛔ **`diagnose` is the cheap model
  only, so RQ3 does not test the router** — printed, stored and in the report. **The day is capped
  at $3.30** (steps sum to $3.25, the plan projects $2.7680), and **one end-to-end test drives all
  five steps on mocks and proves no client is created.**

## 5. Milestones (re-dated 11 Dec, DEC-045)
| Milestone | Dates | Status |
|---|---|---|
| M1 Data foundation + first baseline | 11–24 Dec 2026 (⚡ target 16 Dec) | ✅ **done 11 Dec**, 5 days ahead of the fast-track target |
| Slack | 25–27 Dec | — |
| M2 Scorer v1 + frozen all-at-once baselines (🔒 prompt freeze **done 13 Dec**, 26 days before the 8 Jan deadline; ⚡ target was 28 Dec) | 28 Dec–17 Jan (⚡ target 17 Dec–3 Jan) | ⏳ **95%** — prompt **frozen 13 Dec**, strong arm run on all three sets, cheap arm now on a **daily free-tier runner** (DEC-070) with an estimated finish of **12 Jan**, inside the deadline. Seed 0: calibration set 100/100 **and Test B 120/120**; Test A not started |
| M3 Router (🔒 freeze 7 Feb; ⚡ target 17 Jan) | 18 Jan–7 Feb (⚡ target 4–17 Jan) | ⏳ **85% — 🔒 THE POLICY IS FROZEN, 22 Dec 2026** (`policy-freeze-v1`, post-call cascade τ = 0.80), **47 days before the 7 Feb deadline and 26 days before M3's window even opens**. What remains is applying it, which is M4 |
| M4 Final runs + results (🔒 novelty re-check 1 Feb; 🔒 frozen 28 Feb; ⚡ target 7 Feb) | 8–28 Feb (⚡ target 18 Jan–7 Feb) | — |
| M5 Paper draft (🔒 26 Mar 2027, fixed; ⚡ v1 to supervisor 28 Feb) | 1–26 Mar (⚡ from 8 Feb) | — |
| M6 RQ3 / ResearchDesk | 5 Apr–2 May | ⏳ **45% — THE CLI GAP FOUND ON 29 DEC IS CLOSED (DEC-113).** All five steps (`seeds`, `inject`, `diagnose`, `repair`, `analyse`) are wired, dry-run, limit-checked, resumable and **tested end to end on mocks**, and the rules are now decided too: **DEC-112** (regression), **DEC-107** (re-ask, +1 attempt, $0.00) and **DEC-109** (planned, flag off). The day is costed at **$3.30 or less** with its commands and stop conditions in `reports/rq3_readiness.md` §6. **Nothing has run: no paid call before 11 Jan 2027** |
| M7 Dashboard | 3–30 May (⚡ started 27 Dec 2026) | ⏳ **80% — ALL SEVEN PAGES BUILT on real data, read-only, hosted on Streamlit** (DEC-103), with 40 tests. Overview, Agent room (both sources), Runs, Diagnosis, Blame, Router and Lab; the three widths pass; nothing on any page is a constant copied from a report. **Upload is built too (DEC-106, 29 Dec)** — read in the browser, mocked answer, three widths checked. What is left: **Repair** (05b §5: added when it works, and it needs RQ3, which waits for 11 Jan 2027), the presented frame rate read with the window in front, and 05b §5.6's "11 of 181", which recomputes as 10 |
| M8 Final submission | 31 May–27 Jun | — |

## 5a. % complete (DEC-059 rule 3)

**Overall: 76.2%** · **Paper track (M1–M5): 91.4%** · *(31 Dec, seventeenth session: **M6 30% →
45%** — the CLI gap of 29 Dec is closed and RQ3's three open rules are decided, which is the first
M6 movement since the milestone was opened. Nothing else moved: a correction, a closed question and
a rebuilt bundle are corrections and tooling.)* · *(28 Dec, twelfth session: **nothing moved** — a reference sweep, a fresh-install check and two blank annotation sheets are corrections and tooling, not milestone work. Previous: M7 15% → 70% under DEC-103.)*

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

0-NEWEST (31 Dec 2026, seventeenth session). **Nothing is blocked. Three things are yours.**
  - **(a) 📄 READ DEC-110 BEFORE YOU QUOTE ANY COST FIGURE AGAIN.** A share we published was
    **91%** and is **104.0%**. Every paper, report, README and dashboard figure is updated, and
    `tests/test_paper_cost_basis.py` stops it coming back. **"Less accurate and barely cheaper" is
    now "less accurate and more expensive".**
  - **(b) ✍️ FIVE SECTIONS ARE STILL YOURS TO WRITE** (`REHMAN_REWRITE.md`, numbers updated).
    **The main text is at 7,500 of 7,500 words** — a rewrite one sentence longer than what it
    replaces must be paid for by moving something to an appendix, never by dropping a caveat.
  - **(c) 🧪 BOTH LABELLING SHEETS ARE STILL WAITING** for you and Umair —
    `data/exports/AgentDoctor_Labelling_Page_Real.html` (30 real Test A errors) and the planted
    sheets. `compare_error_analysis.py --cross` refuses until both sets are complete.
  - **(d) 🟢 RQ3 IS READY TO BE TYPED ON 11 JANUARY.** `reports/rq3_readiness.md` §6 has the
    commands in order, the per-step caps and **seven stop conditions**; the day is **$3.30 or
    less** and **step 3 is "commit the split", which is yours**. **$11.8136 of $20 spent** and the
    lock holds until 11 Jan 2027. The only dated work outstanding is the **1 Feb novelty re-check**
    and the **28 Feb M4 freeze**.

*(Every superseded "Next step" block is in the archive.)*

## 7. Open questions for Rehman

**No question is open. Q-X closed on 31 Dec 2026 (DEC-111); the rest are answered, held or filed, and all of them are in the archive.**

**✅ Q-X — CLOSED 31 December 2026 by DEC-111: option (a).** The failure on real errors is the paper's **main finding**, not a caveat — the epigraph and abstract lead on the pair, §7 limitation 1 names the transfer failure as the central limitation, and §8 says that non-inferiority at essentially the full cost is not a result. **Option (b)** — a second study fitted on a calibration set drawn from both sources — is **named in §7 as the obvious next study and is not started**; refitting τ was never available (DEC-101 (c)). **The evidence added on 30–31 Dec all points the same way:** the two kinds of error differ measurably (**+14.2** and **+13.0** points of routing value, both clear of zero), holding the framework fixed rules out a pure framework effect and nothing else, a kinder metric rescues neither real set, and the cost correction of DEC-110 makes the third set **104.0%** of always-strong rather than 91%. **Its original wording, with the three options as filed, is in the archive.**

**⏸️ Q-W — HELD 22 Dec on instruction:** leave the committed owner file alone. Nothing was rewritten or force-pushed; the file stays untracked with `.gitignore` blocking `~$*`. Parked, not closed — live again only if the repository is made public *and* "Rizwan Trader" is someone other than Rehman. **Its original wording is in the archive.**

## 8. Session log (newest first, one line each)

**The last four. The other 38 are in the archive — the window is four rather than five because this file has a 25 KB limit and five of these lines is a third of it.**

- **31 Dec 2026 (seventeenth session)** — Claude Code: **⛔ TWO PUBLISHED NUMBERS WERE WRONG IN OUR FAVOUR, AND RQ3 NOW HAS RULES AND A COMMAND LINE. $0, no API call.** **DEC-110:** every cost share on the third dataset divided by **cheap + strong**, but always-strong never makes the cheap call — so the frozen router costs **104.0%**, **not 91%**, and the locally fitted rule **77.3%, not 68%**. It is *more* expensive than the model it exists to avoid; **"barely cheaper" is withdrawn**. Nothing else moves, and re-running the results phase reproduced every other figure bit-for-bit. **`check_paper_consistency.py` now tests the basis of every cost share.** The paper also gained **two price regimes** (paid **38.1 / 103.1 / 104.0%**, like-for-like **31.5 / 96.4 / 97.0%**) and a new **§5.7** carrying the planted-against-real contrast (**+14.2**, **+13.0**), the two secondary metrics §4 promised and no results section reported, the largest gain still possible (**+1.3**, **+2.0**), the same system on both sides and the early warning — all post-hoc, each saying what it does **not** show, in **Appendices P–U**; main text **7,500 of 7,500**, nothing dropped. **DEC-111 closes Q-X on option (a).** **DEC-112:** `rq3.py` failed the whole study if **one** patch broke both clean tasks, but a "stable" task fails a later run **10.8% [4.5, 20.0]** of the time — so the old rule failed a **perfectly clean study 69.0%** of the time. New rule: **at most 5% of patches may break both** (0.12% false alarm), main rule untouched, and it is **not safe above a 16.3% flake rate**, which the plan says rather than raising the ceiling. **DEC-107 accepted with changes:** all **818** refused 400s carry `failed_generation`, so **the repair retry already fires and two attempts are already in force** — the accepted change is **one more** (runs lost **3.05% → 0.10%**) and it costs **$0.00**, because **all 913 refused calls are billed nothing**; the proposal's **$3.2823** was **$0.51 too high**. **DEC-109: Option A accepted as PLANNED, not cleared to spend**, and the **OpenAI batch transport is built** (22 mocked tests, no client constructed). Flags stay off. **DEC-113: RQ3 HAS A COMMAND LINE** — `seeds`, `inject`, `diagnose`, `repair`, `analyse`, every paid step with `--dry-run` (no client constructed), a cap in the code as well as `--limit-usd`, and resume from one artefact per unit of work; `seeds` writes the split **and its sha256**, `inject` **asks git** whether it is committed and exports **5 traces per fault type for a human**, `analyse` refuses dev seeds and reports the verdict, T8, **the dropped pairs**, the sensitivity and the split by right/wrong diagnosis; **`diagnose` is the cheap model only, so RQ3 does not test the router**, said in three places; the day is capped at **$3.30** and **one end-to-end test on mocks proves no client is created**. 1,596 passed, ruff clean, freeze OK, both paper checkers green, TMLR bundle rebuilt, $0 spent.

- **30 Dec 2026 (sixteenth session)** — Claude Code: **🔍 THE GAP BETWEEN PLANTED AND REAL IS MEASURABLE, SURVIVES HOLDING THE SYSTEM FIXED, AND WOULD HAVE BEEN CAUGHT ON DAY ONE WITHOUT LABELS. $0, no API call.** **DEC-108 fixed every comparison, metric, interval and reading BEFORE anything was computed.** Δ vs a matched control is **+13.3 [+8.3, +18.0]** planted against **−0.9** and **+0.3** real; no verdict moves under any price regime, but **103.1% → 96.4%** crosses 100%, so one headline sentence holds **only** under the mixed regime, and **§4 promises two metrics that no results section reports**. Hand-Crafted **is** Magentic-One, so the framework can be held fixed: Δ **+8.9 [+1.5, +15.6]** against **−0.1**. **The scorer is where it breaks — recall@3 89.4% → 18.2%.** DEC-093 §(h)'s label-free rule fires on both real sets in **100% of orders at a median n = 5** and on planted in **0.8%**, while the strict labelled rule never fires in time; Δ is exactly `Cov(escalation, gain)`, **checked against the bootstrap, worst gap 0.21 points**. A second labelling page covers **30 real** Test A errors, roster committed before anybody labels. 🔴 **PROPOSED DEC-109** (not approved, flag off) prices a second strong model from stored tokens: the like-for-like `gpt-6.2-sol` is **$4.12**, over its $2.50 limit; `gpt-6.1-terra` is **$2.06**; and **no OpenAI batch transport is built**. 1,484 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.

- **29 Dec 2026 (fifteenth session)** — Claude Code: **🗂️ PROGRESS.md IS 429 KB → 25 KB WITH THE HISTORY PROVED INTACT, THE UPLOAD PAGE IS BUILT, AND RQ3 TURNS OUT TO HAVE NO COMMAND LINE. $0, no API call.** `docs/PROGRESS_ARCHIVE.md` holds the whole of the old file unchanged and **a test reads the 429 KB version out of git and proves every line is still in one of the two**; rule 0 now says each session replaces §3 and the block it replaces is archived. **The Upload page (DEC-106)** reads the file **in the browser** — DEC-103 leaves no endpoint to post to — takes our own export and the Who&When format, shows steps, agents and problems **before any cost**, prices the call from `pricing.yaml`, and **mocks the answer with three places saying so**; checked in a browser for both schemas, **eight refusals**, a `<script>` payload that did not run, and the three widths. **RQ3 (TASK 3):** the refusals are measured — **200 of 1,173 calls at temperature 0.7, 17.05%**, Researcher ~52% — Groq's own reference shows our request is already the strictest the API offers, and **PROPOSED DEC-107** (not approved) adds a bounded re-ask for **+20% of calls**, built behind a flag that ships **off**. 🔴 **The binding gap is that seed sampling, injection, diagnosis, the arms and the table have no CLI at all**, so DEC-091's seed split cannot be produced. 1,443 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.

- **29 Dec 2026 (fourteenth session)** — Claude Code: **🔬 THE BENCHMARK ACCEPTS TWO STEPS WHERE WE SCORE ONE, AND NO CONCLUSION MOVES. $0, no API call.** **DEC-105**: 109 `macnet` runs carry `accepted_predictions`, the injected content sitting at the **critic** step our label points at and the behaviour it causes at the **rewriter** step after it. **All five counts verified exactly** and **`testA` carries none**, so the negative half cannot move for this reason. The single-step score stays the result; the sensitivity recomputes Test B, the calibration set and validation recall from predictions already in the database with **nothing refitted** and refuses to continue unless it reproduces `reports/m4_results.md` exactly. **NO CONCLUSION CHANGES, six verdicts checked:** cheap **75.8 → 78.3**, strong unchanged **79.2**, **router unchanged 90.0** (8 of the 9 affected runs were escalated), escalation **25%** and cost **38.1%** unchanged, difference from always-strong **+10.8 [+5.0, +16.7]** either way, margin over the control **+13.3 → +11.4**, **criterion PASSES both ways**. 🔴 The limit is stated everywhere: the field pairs each step with a **mode** and says the canonical (critic, `C.3`) pairing alone is not accepted, **and we score the step only**. The error analysis is **31 runs**, the three removed being where the cheap model named the accepted rewriter step, with the roster enforced exactly in both the comparison script and the exporter, **seven categories**, `other` needing a note, and the analysis recorded as **exploratory**. **TRIAGE's cost figures confirmed in its PDF** (Table 18's *estimated* **≈$15.53 for n = 178**, §4.3's *"a >80% reduction"*), so **nothing in G.2 is unverified**, with **≈$0.09 per trace labelled as our own division**. `REHMAN_REWRITE.md` renumbered and its word count corrected. 1,390 passed, ruff clean, freeze OK, both paper checkers green, main text **7,498 of 7,500**, $0 spent.


