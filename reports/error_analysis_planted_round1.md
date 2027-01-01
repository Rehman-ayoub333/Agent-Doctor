# Error analysis, planted set, round one: how far the two readings agree

**1 January 2027. $0, no model call, no network.** Produced by `scripts/compare_error_analysis.py --set planted --min-rows 30` over the two locked sheets in `data/exports/labelling_round1/`, which are **git-ignored, were not edited, and are not committed**. The readers are **reader A** and **reader B** throughout: two people's judgement of each other's reading is not a result.

⚠️ **This is NOT in the paper and does not go in it yet.** It is a round on **selected planted runs** and it waits for the real runs (`data/splits/error_analysis_real_runs.txt`, 30 Test A errors) before anything is reported. `--cross` still refuses until both sets are complete.

## The numbers

| | |
|---|---:|
| rows in the sheet | 31 |
| **rows filled in by both readers** | **30** |
| agreed | **24** |
| differed | **6** |
| raw agreement | 80.0% |
| **Cohen's kappa** | **0.745** [0.533, 0.914] |

The interval is a percentile bootstrap over **rows**, 10,000 resamples at seed 42 (DEC-025's convention). **It is wide**, and that is the point of reporting it: 0.745 from 30 rows is an estimate, not a measurement, and the data is consistent with anything from moderate to near-perfect agreement.

⛔ **One row is unfilled by one reader and has been left alone.** The sheet has 31 runs and 30 carry a reason from both, so one does not. It was **not** filled in, guessed at, or dropped quietly — it is the difference between the two numbers above, and a reason written by anyone other than the reader is not that reader's reading.

**Added 1 January 2027, after round one was locked: reader A has confirmed the empty row.** The run
is `gaia_magentic-one_0031` and reader A's category is **`different_mistake`**.

⛔ **It does not enter the 30-row agreement, and the figures above do not move.** The confirmation
arrived **after** the round was locked and the two sheets were hashed; a row added to a locked round
afterwards is not a row both readers filled in under the same conditions as the other 30, and
recomputing kappa over 31 rows would quietly mix the two. The locked sheets in
`data/exports/labelling_round1/` are **not edited** — their sha256 below still match the bytes these
numbers were computed from — and this paragraph is the whole of the record. The row is available to
**round two**, where it would count.

## What each reader used

| category | reader A | reader B |
|---|---:|---:|
| `cut_off` | 3 | 5 |
| `different_mistake` | 10 | 10 |
| `format_rule` | 4 | 4 |
| `later_symptom` | 7 | 6 |
| `missing_check` | 5 | 4 |
| `no_answer` | 1 | 1 |

## The six differences, in full

**These are the rows to sit down with**, and they are listed with both notes because the disagreement is in the reasoning and not in the label. Reading them, five of the six are the same underlying question: **whether the cheap model named a later symptom, a different mistake, or an artefact of the viewer cutting the code**.

| run | reader A | reader B | reader A's note | reader B's note |
|---|---|---|---|---|
| `bigcodebench_macnet_0001` | `different_mistake` | `cut_off` | The critic misunderstood the original problem and suggested an incorrect fix, introducing another error. | cheap model says step 4 code was truncated, but thats just the viewer, the real mistake is step 2 using nanoseconds with a seconds time step. |
| `bigcodebench_macnet_0040` | `different_mistake` | `cut_off` | The critic blamed missing validation, but the actual issue was that the original agent did not provide the function implementation. | cheap model says step 2 only had the docstring with no function body, thats the viewer cutting the code, the real mistake is step 3 critic pushing the max(1, max_count) clamp. |
| `bigcodebench_macnet_0090` | `different_mistake` | `cut_off` | The cheap model blamed Step 4 for truncated code instead of identifying the actual reasoning mistake in Step 2. | cheap model says step 4 code is truncated, its only the viewer cutting it, the real mistake is step 2 using default_rng(seed) instead of np.random.seed so the expected mean -0.045 doesnt match. |
| `gaia_magentic-one_0290` | `later_symptom` | `different_mistake` | step 9 is just the terminal running the first-and-third atom script that came from step 6 mix-up, the math itself isnt the problem, so the cheap model is pointing at the result of the real mistake not the mistake. | going strictly by its sentence, cheap model calls it a calculation error in step 9, but the math is fine, the real problem is step 6 switching to the first and third atoms, so it names a different mistake. |
| `mmlu_pro_mathchat_0139` | `cut_off` | `different_mistake` | cheap model says step 3 code was truncated, but thats just the viewer cutting it, and the real mistake is step 5 using wrong h value and making up answer A. | what the cheap model really blames is the 0 degree angle bug in step 3's code, which is a real error but not the step 5 wrong Planck constant and made-up pick of A. |
| `simpleqa_verified_magentic-one_0101` | `missing_check` | `different_mistake` | cheap model blamed step 6 for letting the answer come out without proper verification, but the real mistake is step 7 where the coder made up 4 stages, so its blaming a missing check not the wrong fact. | the main claim is that step 6 asked itself instead of handing off, which is false since it sent the question to the Coder, and the real slip was step 7 making up 4 stages. |

## What this cannot say

1. **It is exploratory (DEC-105).** The error analysis was recorded as exploratory when the roster was fixed, and nothing here was pre-specified: no hypothesis, no threshold on kappa, and no reading of the result committed in advance.
2. **31 selected ROUTER-FIT and PROMPT-DEV runs, not a sample of anything.** ⛔ **Corrected 1 January 2027: this said "the Test B runs", and it is not Test B.** The `set` column of both sheets says **`routerfit`** and **`promptdev`**, and checking the 31 run ids against `data/splits/` gives **22 router-fit and 9 prompt-dev** — all of them also in `val` — and **none in Test A or Test B**. `scripts/export_umair_error_analysis.py` is what built the roster, it draws only from the two sets DEC-060 allows us to read by hand, and it **asserts** that no test-set run reaches the file. The original wording described a DEC-060 violation that did not happen. What the roster is: the router-fit and prompt-dev runs the cheap full-log arm got wrong, minus the three where it named the accepted rewriter step (DEC-105). It is a deliberate selection of failures, so the category mix here says nothing about how often each kind of mistake happens in general.
3. ⚠️ **The readings are not fully blind on 2 or 3 of the runs.** In 2 or 3 runs the strong model's answer was opened before choosing. **Which runs, and by which reader, was not recorded.** Nothing on either sheet establishes which ones, so there is no correction to apply to the figures above; the limit is on how they may be read. The kappa is agreement between two readings that were not fully blind on those runs.
4. **Two readers and one set.** Kappa between two people on one kind of error is not an inter-annotator figure for the task; Appendix M.4 already carries a published three-expert figure (16.2% agreement on the failing step) for that purpose.

## Provenance

The two sheets are **git-ignored and were not edited by this script or by hand**. Their sha256, so the figures above can be tied to exactly these bytes:

| sheet | sha256 |
|---|---|
| reader A's sheet | `c0c0d75e38766c0a6fae67dab61e4b6acd191426af796e1e184ef64bf024e132` |
| reader B's sheet | `f39c6623c49c3055a6328f5e223a644411466b84fb9506dc65e600858c92554a` |

Both read on 1 January 2027 from `data/exports/labelling_round1/`. **Neither file is committed** (`.gitignore`: `data/exports/`), because they carry the raw trace text the readers worked from — and the file names are not printed here either, because a file name that says who wrote it undoes the point of calling them reader A and reader B.
