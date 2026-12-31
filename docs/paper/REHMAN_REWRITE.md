# What Rehman must rewrite in his own words

**Written 27 December 2026; a fifth item added 28 December 2026. This file contains no
replacement text, on purpose.**

Four sections of `docs/paper/submission.md` are the ones a reader judges the author by, and all four
are currently in a voice that is not yours. They have to come out of your own head, in your own
English, or the AI-use disclosure on page 1 is doing work it should not have to do.

**What this file is:** for each of the four, the facts the section must carry, and **where to check
each fact for yourself**. Nothing here is a draft. **Item 5, related work (§2), is a review job
rather than a writing job** — that section did not exist on 27 December and had to be written for
the paper to have a reference list at all — but it still has to end up in your voice. If you find a sentence in this file that reads
like paper prose, do not copy it — it is a description of a fact, not a way of saying it.

**How to use it.** Take one section at a time. Read the three to five facts. Open each source and
confirm the number with your own eyes — not because it is wrong, but because you cannot defend a
number in a viva that you have only ever read in a summary. Then close everything and write the
section from memory. Compare afterwards, and fix only what is actually wrong.

**Where you write it.** In **your own file**, not in `submission.md` — then paste the section to the
advisor, who sends back the doc changes and the next prompt (DEC-050's loop). Claude Code is the
only thing that commits to this repository, so a section edited here by hand is a section that can
be overwritten by the next task; a section pasted to the advisor arrives as a committed change with
the checkers run over it.

---

## Rules that apply to all four

These are not style preferences. Each one is either a decision in `docs/decisions.md` or a thing the
checkers will fail on.

1. **Never write "first".** Not "the first", not "to our knowledge the first", not "we are among the
   first". Three priority claims were withdrawn on 24 December 2026 under **DEC-092** because
   [arXiv:2612.08485](https://arxiv.org/abs/2612.08485) published a cheap-to-strong judge cascade on
   the same benchmark. `scripts/check_paper_consistency.py` fails the build if any of the withdrawn
   phrasings comes back. The existing sentence *"This is not the first cost-aware gating study for
   this task"* is a denial and must stay.
2. **Write "pre-specified", never "pre-registered".** The plan was fixed in this repository's own
   dated decision log, not lodged with an external registry. The checker fails on
   "pre-registered" anywhere in the paper.
3. **The main text has a hard budget of 7,500 words and now sits at 7,094 — you have 406 words.**
   They were freed on 1 January 2027 by moving **this paper's history of its own earlier drafts**
   into **Appendix A.5**: the cost-share denominator, the no-scorer gap an earlier draft misread,
   the three withdrawn priority claims, the superseded selection rule and the provenance
   correction. Nothing was dropped — **no limitation, no negative result and no protocol
   deviation** — and the emoji are out of the main text. The 406 words are for **your five sections
   and the labelling result**, not for restoring detail an appendix now carries. The checker prints
   the count on every run, so check it after each pass rather than at the end.
4. **Every negative result stays.** If your rewrite of a section loses one, the rewrite is wrong,
   not the result.
5. **Say "real errors" and "planted errors".** Not "natural faults" and not "injected faults" — the
   front-end spec and the paper use the plain pair, and mixing vocabularies across sections is what
   makes a paper read as assembled rather than written.

---

## 1. The abstract (currently 250 words)

It was rewritten on 27 December to carry the three-part story. The facts are now right; the
**voice** is the problem, and an abstract is the one paragraph everyone reads.

**The facts it must carry**

| # | Fact | Where to check it |
|---|---|---|
| 1 | One policy — signals, coefficients, threshold and prompt — was frozen **before any test label was read**, and the same artefact was then applied to three benchmarks without being refitted. | `configs/frozen.yaml`, the `policy:` block: `freeze_id: policy-freeze-v1`, `frozen_at: 2026-12-22`, `tau: 0.8000`. Then `git tag --list 'policy-freeze-v1'` and `git log -1 policy-freeze-v1` — the tag is dated before DEC-084 opened the test sets on 23 December. |
| 2 | **On planted errors it works:** 90.0% step-exact against always-strong's 79.2%, at 38.1% of the cost — 31.5% with both arms priced in one regime — on 120 runs. | `reports/m4_results.md` — the Test B rows; §3.5 and Appendix P for the two price regimes. |
| 2a | **The third dataset has 400 runs; the frozen policy was tested on 280.** The other 120 are its calibration split. Say which number you mean every time — §1.1, §5.6 and §8 all said "400" until 1 Jan 2027. | `reports/third_dataset.md`; the split is 120/280 by task group (DEC-099). |
| 3 | **On real errors it fails twice, both times expensively.** First set (184 runs): escalates 90%, costs **103.1%** of always-strong (96.4% priced alike), scores 2.2 points below it. Second set (280 held out of 400): escalates 90.0% at **104.0%** (97.0% priced alike), routing worth **+0.29 [−1.44, +2.06]**. ⛔ **"Costs more than the model it exists to avoid" is true only at the prices we paid** — say so, as §5.6 now does. The 104.0% itself is a correction of 31 Dec 2026, recorded in Appendix A.5. | `reports/m4_results.md` (Test A) and `reports/third_dataset.md` (the 280-run table and its dated correction). |
| 4 | **Local tuning is not established.** A rule fitted on the second real set's own 120-run calibration split reaches **+2.81 [+0.01, +5.59]** at **77.3%** of always-strong (published as 68%, same correction) — below the **3.4-point** effect 280 runs were powered to detect. | `reports/third_dataset.md` for +2.81; `reports/third_mde.md` for the 3.4-point floor, which was computed **before** any arm ran. |
| 5 | The second real set has **one agent with tools and a simulated user, not a multi-agent team**, so only step attribution is measured on it. | `reports/trajerrbench_check.md`: `n_agents = 1`, `is_multi_agent = False`, `label.agent` is `None` on all 400 runs. Also DEC-099's limit (1). |

**The trap.** The temptation is to lead with the in-domain 90.0%. Do not. The paper's claim is the
**pair**, and an abstract that opens on the good number and reaches the bad one in sentence four is
the exact rhetorical move §1.1 says the field should stop making.

---

## 2. The introduction (§1, §1.1, §1.3)

§1.2 is the prior-work section and can stay as drafted — it is a careful set of withdrawals and
should not be improvised. **§1, §1.1 and §1.3 are yours.**

**The facts it must carry**

| # | Fact | Where to check it |
|---|---|---|
| 1 | The problem: when a multi-agent run fails, someone must find **which agent** and **which step**, and with a frontier model the diagnosis can cost more than the run. The best reported exact-step accuracy on the main benchmark is about **50–55%**. | `docs/paper/draft.md` §2 and its §6.1 table; the 27 Dec survey [arXiv:2612.05702](https://arxiv.org/abs/2612.05702) independently puts the spread at **25%–52%**. |
| 2 | The **success criterion was fixed in advance** and is specific: keep ≥ 90% of the strong model's step accuracy at ≤ 50% of its cost, with the lower bound of the 95% interval on the difference above −5 points. | `docs/08_spec_freeze.md`; the figures it was evaluated against are in `reports/m4_results.md`. |
| 3 | **The three-part story**, in this order: works on planted errors → the same frozen router fails on one set of real errors → fails again on a second, disjoint set of real errors, while local tuning improves on it and cannot be established. | §5.3 and §5.6 of the submission; `reports/m4_results.md` and `reports/third_dataset.md`. |
| 4 | **The cause is the signal set as a whole, not the scorer and not the threshold.** A policy built only from the four signals that never touch the scorer *also* fails to beat its rate-matched control out of domain — 23.9% against 25.9%. | `reports/m4_exploratory.md`. This is a withdrawal the checker enforces: do not write that the scorer is the cause. |
| 5 | **"Pre-specified" is bounded**, and the bound is stated once: the plan was dated in this repository's version-controlled log, **not** lodged with an external registry, so a reader is trusting commit history rather than a third party's timestamp. | `docs/decisions.md`; Appendix A lists every amendment. |

**The trap.** §1.3 lists five contributions and two of them have already been narrowed —
contribution 2 is **not** a first, and the learned policy is **no longer claimed**, because §6.7
shows it makes the same calls as a one-signal rule on every in-domain test run and 180 of 184 out of
domain. Write the contributions as what is left, not as what was hoped for.

---

## 3. The discussion (§6, and §7's framing)

§6 is where the paper explains *why* it failed, and it is also where the paper is easiest to
overclaim in. The individual findings in §6.1–§6.7 are measured and should keep their numbers; what
you are rewriting is **the argument that holds them together**, plus the opening frame of §7.

**The facts it must carry**

| # | Fact | Where to check it |
|---|---|---|
| 1 | **Everything in §6 is post-hoc.** It was computed after the test sets were opened and the headline was already known. That sentence must survive your rewrite in some form. | DEC-084 records the opening — 23 December 2026, 12:27:58 UTC, at commit `ff75d4f`, committed *before* any test metric was computed. |
| 2 | **It is a targeting failure, not an absent opportunity.** There was real headroom to capture out of domain; the policy escalated the wrong runs. Its confidence is **inverted** on the one target that decides whether escalating pays. | §6.4 and §6.5; `reports/m4_exploratory.md`. |
| 3 | **No threshold would have rescued it.** On the pre-specified grid it beats the rate-matched random control at **none** of the 101 thresholds out of domain, against **71 of 101** in distribution. | `reports/escalation_thresholds.json` and Appendix F. |
| 4 | **One number bounds any method of this shape:** on **85 of 280** runs (30%) both models blame the *same wrong step*. Neither a disagreement rule nor a confidence threshold has anything to work with there. It is a property of the two models, not of the router. | Appendix N, Table N.1; `reports/third_dataset.md`. |
| 5 | **What we cannot say.** We cannot say which component is responsible, we cannot separate the fault's origin from the training corpus, and the second real set's labels were produced with model-assisted pre-annotation whose measured anchoring points at **Gemini (76.8%)**, not at the Claude family our strong arm belongs to (64.5%). | §6 limitation 2 and Appendix N limit 2; the figures are the source paper's own Table 4, recorded in DEC-099. |

**The trap.** Two sentences that look like conclusions are actually withdrawn claims. Do **not**
write that the scorer's collapse explains the policy's failure (fact 4 of the introduction), and do
**not** write that training on a corpus of natural failures fixed or failed to fix transfer in a way
that separates corpus from fault origin — 482 of that scorer's 697 training runs are planted. The
checker fails on both.

---

## 4. The conclusion (§8)

It currently carries the right facts and reads as a summary. A conclusion should be an argument.

**The facts it must carry**

| # | Fact | Where to check it |
|---|---|---|
| 1 | The answer to the title's question — *when is a cheap model enough?* — is **"it depends entirely on whether the signal transfers, and ours did not"**. | §5.3, §5.6. |
| 2 | **Two separate sets of real errors, two failures of the same frozen artefact**, which is what moves the claim from "it failed on one benchmark" to "it did not transfer". | `reports/m4_results.md` (Test A) and `reports/third_dataset.md` (Test 1). |
| 3 | **Non-inferiority alone is not a result.** Out of domain the policy cleared the non-inferiority margin on a technicality while delivering no saving at all — and the cost bar was written into the criterion in advance so that this case could not be reported as a success. **Which side of 100% the figure lands on depends on the price regime (103.1% as paid, 96.4% priced alike); that it is nowhere near 50% does not.** | `docs/08_spec_freeze.md` for the criterion; `reports/m4_results.md` and §3.5 for both figures. |
| 4 | **Three findings carry forward independently of the router:** the label leak (`'is_injected': True` in the step text of 9.6% of training and 8.2% of validation, always on the labelled step); the step scorer being beaten by a TF-IDF probe in domain and by a trivial first-step rule out of domain; and trimming not being free — the 9 out-of-domain prompts over the provider's cap scored 0 of 9. | `reports/rq1_baselines.md`, `reports/m1_baselines.md`, `reports/m4_results.md`. |
| 5 | **What was deliberately not done:** the threshold was never refitted after the test sets were read. The value of the negative half rests entirely on it having been impossible to tune away. | `configs/frozen.yaml` — `tau: 0.8000`, unchanged since 22 December; and DEC-099's stop clause, confirmed by **DEC-101 (c)**. |

**The trap.** A conclusion is where "future work" turns into an implied promise. RQ3's paid runs
cannot start before **11 January 2027** and are Groq-only (DEC-101 (d)), and DEC-099's stop clause
means **there is no second router attempt**. Do not write a closing paragraph that implies the next
version will fix this.

---

## 5. Related work (§2) — added 28 December 2026, renumbered 29 December

**This one is different from the four above: a draft exists.** §2 was written on 28 December
because the paper had no related-work section and no reference list at all, and a submission
cannot go out in that state. It is **440 words**, condensed from `docs/paper/draft.md` §2, and
every figure in it was re-checked at its source the same day. **So this is a review job, not a
writing job** — but it is in your voice that it has to end up, like the other four, because a
reviewer reads §2 as the authors' own judgement of the field.

**The facts it must carry** (all of them are in the draft already; the column on the right is how
to check each one yourself rather than take it from me).

| # | Fact | Where to check it |
|---|---|---|
| 1 | **The benchmarks bound the task before any method is judged.** The three-expert agreement figure — only **16.2%** of failing steps chosen by all three of three experts, [7] — is a ceiling on every exact-step number in this literature, ours included, and it is the single most important sentence in §2. | Appendix G.2's row for [7]; the figure was read in that paper's full text on 28 Dec 2026, recorded in `reports/reference_snapshots/references_2026-12-28.json`. |
| 2 | **TRIAGE [19] cascades *stages*, not *models*** — suspicion scoring, then structural impact, then simulated replay of the top-ranked steps, with one judge throughout. It does not choose between a cheap model and a strong one, and that distinction is the whole of our question. **Say it plainly**; an earlier draft left a reader to work it out. | The paper's own abstract at <https://aclanthology.org/2026.aacl-long.287/> — *"a zero-shot, cost-aware cascade combining LLM-as-judge suspicion scoring, structural impact, and LLM-simulated replay"*. |
| 3 | **Light scorers are our scorer's own family, and one of them beats it.** ReCast [15] reports 91.4% hit@1 on the injected-fault benchmark against our 84.6% recall@1 — different split, different protocol, and still the reason the scorer is presented as a free component rather than as a result. | Appendix G.2's rows for [15] and Appendix C.1 for ours. |
| 4 | **Routing between models is established outside this task** — [26], [25], [27] — and [28] is where our four reference policies come from. §2 must not imply we invented the controls. | `docs/decisions.md` DEC-092 for why; Appendix G.2's routing rows. |
| 5 | **The closest work [34] is named in §2 and argued in §1.2 and Appendix G.1, not three times over.** §2 points at it in one sentence on purpose. Check the three withdrawn claims are still withdrawn wherever you touch this. | `scripts/check_paper_consistency.py`'s `RETRACTED` list — it fails if a withdrawn phrasing returns. |

**The trap, and it is a new one.** §2 is the first part of this paper with a **citation apparatus**,
and the apparatus is now checked: `check_paper_consistency.py` fails on a citation with no bib
entry, on a bib entry nothing cites, and on an external percentage or price with no citation in
§1, §2, G.2 or G.3. So if you cut a sentence, you may orphan a reference; if you add a figure from
a paper, it needs a `[n]`. **Run the checker after every pass.** The reference list is generated —
do not edit it by hand:

```bash
uv run python scripts/build_reference_list.py          # regenerate from references.bib
uv run python scripts/check_references.py              # offline: every entry vs its snapshot
```

**Nothing in §2's supporting table is unverified any more.** The one entry that was —
TRIAGE's cost figures — was confirmed in its PDF on 29 December: its Table 18 is an *estimated*
decomposition totalling **≈$15.53 for n = 178** and its §4.3 states the gate cuts replay from 34–42
calls per trace to 6, *"a >80% reduction"*. **The ≈$0.09 per trace is our own division** of $15.53
by 178 and the paper does not state it, so it is labelled that way wherever it appears. Keep that
label if you move the figure.

---

## When you have rewritten all four

```bash
uv run python scripts/check_paper_consistency.py   # 7,500-word ceiling, retractions, citations
uv run python scripts/check_paper_claims.py        # 63 claims against the reports
uv run python scripts/build_reference_list.py --check   # the list still matches references.bib
uv run python scripts/build_tmlr.py                     # re-convert to docs/paper/tmlr/ + a zip
```

The last one is why the rewrite does not have to be done twice: **the LaTeX is generated from the
markdown**, so rewriting a section in `submission.md` and running that command produces the TMLR
sources again. It does **not** build a PDF — there is no LaTeX here — and the zip it writes to
`data/exports/` is for Overleaf.

Both must pass. If the word count fails, move text to an appendix. If a retraction fires, the
checker prints which phrasing came back and why it was withdrawn — read the reason before deciding
it is a false positive, because every one of those entries exists because the claim was published
and then found to be wrong.
