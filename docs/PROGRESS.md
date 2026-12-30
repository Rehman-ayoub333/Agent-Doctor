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

**Last updated:** 29 Dec 2026, fifteenth session · **$11.8136 of $20 spent** · 1,443 tests pass ·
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

## 3. Current status (30 Dec 2026, sixteenth session)

- 🔍 **TASK 1 — four checks on the main claim (`reports/claim_checks.md`), all post-hoc under
  DEC-108, which was committed first.** **(a) The difference between the sets IS measurable, and
  the paper never says so:** Δ vs a matched control is **+13.3 [+8.3, +18.0]** planted, **−0.9
  [−3.2, +1.3]** and **+0.3 [−1.4, +2.0]** real, and the contrasts are **+14.2 [+8.6, +19.5]** and
  **+13.0 [+7.6, +18.0]**, both clear of zero. **(b) No verdict moves under any price regime** —
  Groq *does* publish a batch rate for `gpt-oss-20b`, so all three scenarios are real — but the
  headline does: **38.1% → 31.5%** and **103.1% → 96.4%**, which crosses 100%, so *"more expensive
  than the model it exists to avoid"* holds **only** under the mixed regime. **Ten sentences are
  listed with line numbers; nothing was edited.** **(c) A kinder metric rescues nothing** (±1 and
  agent: +6.9 and +6.2 on planted, every real interval containing zero) — and **§4 promises both
  metrics and no results section reports either**. **(d) At most +1.3 and +2.0 points** of routing
  gain remain possible on the two real sets.
- 🔍 **TASK 2 — the same system on both sides (`reports/same_system.md`).** Who&When's
  **Hand-Crafted *is* Magentic-One** (confirmed in arXiv:2505.00212 §3.1, not from memory), so the
  framework can be held fixed: **47 planted** Magentic-One runs (18 GAIA + 29 SimpleQA, all three
  counts verified from the database) against **58 real** ones (30 GAIA + 28 AssistantBench,
  recovered from the raw question ids). The gap survives: Δ vs matched random is **+8.9 [+1.5,
  +15.6]** planted and **−0.1 [−0.7, +0.4]** real; on **GAIA alone**, the one benchmark both sides
  share, **+8.6 [−5.6, +22.2]** against **−0.3 [−1.3, +0.0]**. The scorer is where it breaks:
  **recall@3 89.4% → 18.2%**, and five of the nine escalation signals read that scorer. **Ruled
  out:** that the gap is entirely a framework effect. **Not ruled out:** length (real runs are
  longer), task mix, and that the real side is the corpus's hardest slice — cheap accuracy there is
  **8.6%**.
- 🔍 **TASK 3 — how early a bad router could have been caught (`reports/early_check.md`), 10,000
  random orders of each set.** **Without labels** DEC-093 §(h)'s rule is immediate: the one-sided
  95% lower bound on the escalation rate passes the **37.0% half-cost limit in 100% of orders at a
  median n = 5**, the earliest prefix it may fire at, while firing on the planted set in **0.8%**.
  The **87.0% break-even** limit fires on 33.4% of Test A orders (median n = 58) and 66.9% of
  third-set orders (median n = 108). **With labels, almost nothing happens in time:** the strict
  rule (95% interval entirely below zero) fires at most **0.7%** on a real set at any prefix up to
  150. Δ is exactly `Cov(escalation, gain)`, so the interval is closed-form; **checked against the
  10,000-draw bootstrap first, worst gap 0.21 points**, and the script stops if they disagree by
  more than a point.
- 🧪 **TASK 4 — a second labelling page, for real mistakes.**
  `scripts/build_labelling_page_real.py` builds
  `data/exports/AgentDoctor_Labelling_Page_Real.html` (1.3 MB, git-ignored like the first) from
  **30 Test A runs the cheap full-log arm got wrong** — 15 Hand-Crafted, 15 Algorithm-Generated,
  drawn with seed 20261230 and **committed to `data/splits/error_analysis_real_runs.txt` before
  anybody labels anything**. Same seven reasons, same rules, full step text; **new storage key and
  new file names** (`error_analysis_real_<name>.csv`) so the two sets cannot mix; step-jump buttons
  because these runs are **6–130 steps, median 12**, where a planted one is 6. Where Who&When
  records no failure type (null on all 30) the red box carries **the dataset's own sentence** on
  what went wrong. `compare_error_analysis.py` gained `--set real` and `--cross`, and **`--cross`
  refuses until both sets are complete**. Checked in Chrome: pick, browser-save, file-save name,
  the other-person guard, load, and the jump buttons — **then the test label was wiped; nothing is
  filled in**.

## 5. Milestones (re-dated 11 Dec, DEC-045)
| Milestone | Dates | Status |
|---|---|---|
| M1 Data foundation + first baseline | 11–24 Dec 2026 (⚡ target 16 Dec) | ✅ **done 11 Dec**, 5 days ahead of the fast-track target |
| Slack | 25–27 Dec | — |
| M2 Scorer v1 + frozen all-at-once baselines (🔒 prompt freeze **done 13 Dec**, 26 days before the 8 Jan deadline; ⚡ target was 28 Dec) | 28 Dec–17 Jan (⚡ target 17 Dec–3 Jan) | ⏳ **95%** — prompt **frozen 13 Dec**, strong arm run on all three sets, cheap arm now on a **daily free-tier runner** (DEC-070) with an estimated finish of **12 Jan**, inside the deadline. Seed 0: calibration set 100/100 **and Test B 120/120**; Test A not started |
| M3 Router (🔒 freeze 7 Feb; ⚡ target 17 Jan) | 18 Jan–7 Feb (⚡ target 4–17 Jan) | ⏳ **85% — 🔒 THE POLICY IS FROZEN, 22 Dec 2026** (`policy-freeze-v1`, post-call cascade τ = 0.80), **47 days before the 7 Feb deadline and 26 days before M3's window even opens**. What remains is applying it, which is M4 |
| M4 Final runs + results (🔒 novelty re-check 1 Feb; 🔒 frozen 28 Feb; ⚡ target 7 Feb) | 8–28 Feb (⚡ target 18 Jan–7 Feb) | — |
| M5 Paper draft (🔒 26 Mar 2027, fixed; ⚡ v1 to supervisor 28 Feb) | 1–26 Mar (⚡ from 8 Feb) | — |
| M6 RQ3 / ResearchDesk | 5 Apr–2 May | ⏸️ **30%, and a gap found on 29 Dec**: seed sampling, injection, diagnosis, the arms and the table are written and tested as library code with **nothing wired to the command line**, so DEC-091's dev/test seed split cannot be produced yet (`reports/rq3_readiness.md`). No paid call before 11 Jan 2027 |
| M7 Dashboard | 3–30 May (⚡ started 27 Dec 2026) | ⏳ **80% — ALL SEVEN PAGES BUILT on real data, read-only, hosted on Streamlit** (DEC-103), with 40 tests. Overview, Agent room (both sources), Runs, Diagnosis, Blame, Router and Lab; the three widths pass; nothing on any page is a constant copied from a report. **Upload is built too (DEC-106, 29 Dec)** — read in the browser, mocked answer, three widths checked. What is left: **Repair** (05b §5: added when it works, and it needs RQ3, which waits for 11 Jan 2027), the presented frame rate read with the window in front, and 05b §5.6's "11 of 181", which recomputes as 10 |
| M8 Final submission | 31 May–27 Jun | — |

## 5a. % complete (DEC-059 rule 3)

**Overall: 75.0%** · **Paper track (M1–M5): 91.4%** · *(28 Dec, twelfth session: **nothing moved** — a reference sweep, a fresh-install check and two blank annotation sheets are corrections and tooling, not milestone work. Previous: M7 15% → 70% under DEC-103.)*

*(**29 Dec, fifteenth session: M7 70% → 80% for the Upload page**, which is one of the two pages 05b had left; Repair cannot follow until RQ3 runs. On the standing convention nothing else moved — shortening `PROGRESS.md` is tooling, and an RQ3 readiness report with a **proposal** and a flag that ships **off** is preparation, not a deliverable. M6 stays at 30%: the CLI gap it found was always there, so naming it is not a regression. The per-session reasoning for every earlier move is in the archive.)*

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

0-NEWEST (29 Dec 2026, fifteenth session). **Two things need you, and one of them is a gap
nobody had noticed.**
  - **(a) 📄 PROPOSED DEC-107 IS WAITING, AND IT IS NOT APPROVED.** A bounded re-ask for a refused
    ResearchDesk turn: **+20% of agent calls**, full plan **$2.7680 → $3.2823**, turns still
    refused **17.05% → 0.50%**. It is **built and off** — `researchdesk.reask_on_refusal` in
    `configs/models.yaml`, `enabled: false`, 14 mocked tests. Read the decision and the
    alternatives (temperature 0.3; a JSON-schema contract), then accept, change or reject it.
    **Nothing can run before 11 Jan either way.**
  - **(b) 🔴 RQ3 HAS NO COMMAND LINE, AND THAT IS THE BINDING GAP.** `agentdoctor researchdesk`
    has two subcommands, `cost` and `pilot`. Seed sampling, injection, diagnosis, the arms and the
    table are **written and tested as library code with nothing wired to the CLI** — so DEC-091's
    first precondition, the committed dev/test seed split, **cannot be produced at all** until
    that is built. `reports/rq3_readiness.md` §6 lists exactly what each step must do.
  - **(c) 🗂️ THIS FILE IS 25 KB NOW, NOT 429 KB**, and the history is
    [`docs/PROGRESS_ARCHIVE.md`](PROGRESS_ARCHIVE.md), unchanged. **A test proves every line of
    the old file is still in one of the two.** From now on each session replaces §3 and the block
    it replaces is appended to the archive — rule 0 at the top.
  - **(d) 🖥️ UPLOAD IS BUILT AND MOCKED.** Try it: `uv run agentdoctor dashboard`, then the Upload
    page, and drop `sample_upload.json` (the link on the page downloads it). **It reads the file in
    your browser, calls nothing, writes nothing**, and says "Example answer. No model was called."
    in three places. **Repair stays unbuilt** — it needs RQ3.
  - **(e) 🟢 $11.8136 of $20 spent; the lock holds until 11 Jan 2027.** 1,443 tests pass, both
    paper checkers are green, and the only dated work outstanding is still the **1 Feb novelty
    re-check** and the **28 Feb M4 freeze**.

*(Every superseded "Next step" block is in the archive.)*

## 7. Open questions for Rehman

**One question is open. The rest are answered, held or filed, and all of them are in the archive.**

**❓ Q-X — THE ONLY QUESTION THAT MATTERS NOW, and it is a research decision rather than a technical one: what do we do about Test A?** The frozen policy **passes on Test B** (+10.8 [+5.0, +16.7] points at 38.1% of always-strong cost) and **fails its own criterion on Test A** (90% escalation, 103.1% of always-strong cost, Δ −2.2 [−4.9, +0.0], and it does not beat a random control at that rate). The cause is measured: the frozen scorer's recall@3 falls from 96.0% on the calibration set to **35.4%** on Test A, and five of the nine escalation signals depend on that scorer. **Three options.** (a) **Report it as the main limitation and stop** — a cost-aware router that works in domain and demonstrably fails under distribution shift, with the mechanism identified, is a publishable evaluation finding, and the pre-registration is what makes it credible rather than embarrassing. (b) **Pre-register a second study** that fits the policy on a calibration set drawn from *both* sources, which needs a new freeze, new calibration runs and roughly $1–2 of the $12.18 left — new work, not a repair, and it must be reported beside this result rather than instead of it. (c) Report Test B only, which I will not do and which §4.6 forbids. **I recommend (a), with (b) named in §8 as the obvious next study.** 🔒 **What is NOT available: refitting τ on Test A.** It would spend the pre-registration this entire project was built around, and every disclosure in §9 would become false. **Nothing is blocked on this** — it changes what §8 says, not what any number is.

*(Left exactly as filed on 23 Dec: its "$12.18 left" was the ledger that day — §6 now reads
**$8.1864 left** — and its §4.6/§8/§9 are now §5.6/§9/§10 of `draft.md`.)*

**⏸️ Q-W — HELD 22 Dec on instruction: leave the committed owner file alone unless Rehman says otherwise.** No history was rewritten, nothing was force-pushed, and the file stays untracked with `.gitignore` blocking `~$*`. The question is parked, not closed — it becomes live again only if the repository is made public *and* "Rizwan Trader" identifies someone other than Rehman. Original wording below.

## 8. Session log (newest first, one line each)

**The last five. The other 36 are in the archive.**

- **29 Dec 2026 (fifteenth session)** — Claude Code: **🗂️ PROGRESS.md IS 429 KB → 25 KB WITH THE HISTORY PROVED INTACT, THE UPLOAD PAGE IS BUILT, AND RQ3 TURNS OUT TO HAVE NO COMMAND LINE. $0, no API call.** `docs/PROGRESS_ARCHIVE.md` holds the whole of the old file unchanged and **a test reads the 429 KB version out of git and proves every line is still in one of the two**; rule 0 now says each session replaces §3 and the block it replaces is archived. **The Upload page (DEC-106)** reads the file **in the browser** — DEC-103 leaves no endpoint to post to — takes our own export and the Who&When format, shows steps, agents and problems **before any cost**, prices the call from `pricing.yaml`, and **mocks the answer with three places saying so**; checked in a browser for both schemas, **eight refusals**, a `<script>` payload that did not run, and the three widths. **RQ3 (TASK 3):** the refusals are measured — **200 of 1,173 calls at temperature 0.7, 17.05%**, Researcher ~52% — Groq's own reference shows our request is already the strictest the API offers, and **PROPOSED DEC-107** (not approved) adds a bounded re-ask for **+20% of calls**, built behind a flag that ships **off**. 🔴 **The binding gap is that seed sampling, injection, diagnosis, the arms and the table have no CLI at all**, so DEC-091's seed split cannot be produced. 1,443 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.

- **29 Dec 2026 (fourteenth session)** — Claude Code: **🔬 THE BENCHMARK ACCEPTS TWO STEPS WHERE WE SCORE ONE, AND NO CONCLUSION MOVES. $0, no API call.** **DEC-105**: 109 `macnet` runs carry `accepted_predictions`, the injected content sitting at the **critic** step our label points at and the behaviour it causes at the **rewriter** step after it. **All five counts verified exactly** and **`testA` carries none**, so the negative half cannot move for this reason. The single-step score stays the result; the sensitivity recomputes Test B, the calibration set and validation recall from predictions already in the database with **nothing refitted** and refuses to continue unless it reproduces `reports/m4_results.md` exactly. **NO CONCLUSION CHANGES, six verdicts checked:** cheap **75.8 → 78.3**, strong unchanged **79.2**, **router unchanged 90.0** (8 of the 9 affected runs were escalated), escalation **25%** and cost **38.1%** unchanged, difference from always-strong **+10.8 [+5.0, +16.7]** either way, margin over the control **+13.3 → +11.4**, **criterion PASSES both ways**. 🔴 The limit is stated everywhere: the field pairs each step with a **mode** and says the canonical (critic, `C.3`) pairing alone is not accepted, **and we score the step only**. The error analysis is **31 runs**, the three removed being where the cheap model named the accepted rewriter step, with the roster enforced exactly in both the comparison script and the exporter, **seven categories**, `other` needing a note, and the analysis recorded as **exploratory**. **TRIAGE's cost figures confirmed in its PDF** (Table 18's *estimated* **≈$15.53 for n = 178**, §4.3's *"a >80% reduction"*), so **nothing in G.2 is unverified**, with **≈$0.09 per trace labelled as our own division**. `REHMAN_REWRITE.md` renumbered and its word count corrected. 1,390 passed, ruff clean, freeze OK, both paper checkers green, main text **7,498 of 7,500**, $0 spent.

- **28 Dec 2026 (thirteenth session)** — Claude Code: **📄 THE PAPER HAS RELATED WORK, A REFERENCE LIST AND A G.2 THAT NAMES EVERY SOURCE, AND THE FREEZE IS GREEN ON A CLONE. $0, no API call.** **DEC-104** corrected the two CRLF hashes in `configs/frozen.yaml` from the git blobs **at the tag** (tag not moved, τ unchanged, both values matching the advisor's to the character) and a fresh clone at `C:\ad-fz` went from **six freeze violations to four** — the four being git-ignored `models/` artefacts. Two tests pin "every committed frozen text file is hashed from LF bytes" and both fail when the old values are restored. ⚠️ `models/scorer_lgbm_v1.txt` is **also** CRLF-hashed; git-ignored, reported, not changed. 🔴 **[19] TRIAGE's short-paper ID is HTTP 404** and pages 376–397 appear nowhere, so the long page is on the evidence the only page — the author correction (sole author **Xizhi Wang**) is confirmed and the venue **contradicts what was sent**. **[8] CHIEF was renamed AND its AG figures moved between versions** (v1 76.80/52.00, v3 76.7/51.6), so the old entry was v1 rather than invented. New **`scripts/check_references.py`** compares every entry's title and full author list with the arXiv API or its anthology page, writes a **dated snapshot** and runs **offline** in 17 tests: **35 of 37 agree, 2 checked by hand**. The paper gained **§2 (449 words)** saying plainly that TRIAGE cascades *stages* with one judge, a **G.2 table** citing a named paper for every number with TRIAGE's cost figures marked **not verified**, citations at first use, **five new bib entries**, a **generated** reference list, and three new checker rules (citation with no entry, entry nothing cites, external number with no citation). Main text **7,491 of 7,500** with nine blocks moved to appendices and nothing dropped. **`scripts/build_tmlr.py`** converts the paper to anonymous TMLR LaTeX at a pinned style commit with an Overleaf zip; **the PDF is not built, because there is no LaTeX here**. 1,372 passed, ruff clean, freeze OK, both paper checkers green, $0 spent.

- **28 Dec 2026 (twelfth session)** — Claude Code: **🔍 23 OF 32 REFERENCES WERE WRONG, AND A FRESH CLONE TRIPS OVER FOUR THINGS. $0, no API call.** Every bib entry checked against its source — 30 on the arXiv API, one on its anthology page, **one that could not be checked**. **21 had invented given names** (*Kaiyu* for **Kunlun**, *Zhi* for **Zhuangbin**, *Jun* for **Ji'an**), two titles were wrong — one changing what the paper is about — and one entry had **no author field**. **No claim moved.** 17 Dec's check verified the identifiers *resolve*, which they do, and never compared what they resolve *to*. **A clean clone following only the README** found `budget` **creating a 90 KB empty database**, `dashboard data` **crashing with a traceback**, and `freeze` **red on every clone** with two reasons reading as tampering — all three fixed. 🔴 **The fourth is deliberately NOT fixed: two frozen hashes were recorded from CRLF copies while `.gitattributes` pins LF, so the integrity check is red for everybody who is not on this laptop.** Content byte-identical; correcting it needs a dated decision. Also: 05b's **"11 of 181" → "10 of 181"**, `"Claude outputs/"` ignored, `docs/private/` confirmed never committed, **two blank annotation sheets** with a kappa script that **refuses below 34 rows filled in both**, and METHOD.md no longer says the dashboard does not exist. 1,314 passed, ruff clean, both paper checkers green, ledger unchanged at $11.8136.

- **28 Dec 2026 (eleventh session)** — Claude Code: **🖥️ THE DASHBOARD IS BUILT — ALL SEVEN PAGES, REAL DATA, ON STREAMLIT. $0, no API call.** **DEC-103** settles the blocked host with the smallest of the three options: the page is served as **files** from `static/`, not through a component. Verified on this laptop — every file with its own MIME type, the 3D room builds, **no frame and no double scroll bar** — and bound to **127.0.0.1 only**. The generator now cuts the prototype **by section comment**, because the sixth version moved every line range. **Overview, Agent room, Runs, Diagnosis, Blame, Router and Lab** all draw real data, and **nothing on any page is a constant copied from a report**: the Router's, the Overview's and the Lab's figures are parsed out of `m4_exploratory.md`, `m4_results.md` and `third_dataset.md`, and tests compare them row by row. The **Full log switch** (A4 ↔ A2) moves every number on Diagnosis and Blame; **Blame recomputes to 33 / 3 / 28 on A2 — 05b's own figures — and 33 / 1 / 30 on A4.** The **ResearchDesk room** is rebuilt from `llm_calls` alone with the question, corpus and gold answer **named as gaps rather than invented**. ⚠️ **Three numbers moved and one does not reproduce:** Test A escalated **165** not 166; the Lab's kept count is **28** not 23; a fixed-window parser gave Test A **Test B's** control rows; and **05b's "11 of 181" recomputes as 10 of 181** with the denominator matching exactly. **TASK 7 found two citation errors**: CoLFA's authors were *Yifan Luo* / *Yue Ling* where the record says **Yufei Luo** / **Yuchen Ling**, and the survey is **published**, not accepted. **M7 15% → 70%, overall 68.5% → 74.0%.** 1,293 passed, ruff clean, freeze OK, both paper checkers green, ledger unchanged at $11.8136.
