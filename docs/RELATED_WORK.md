# AgentDoctor — related work and the novelty correction

The front page states in two sentences what this project does and does not claim against the
published literature. This file is the long version, including the correction that produced it. The
full sweep of what was searched, where and when is `reports/novelty_check_2026-12-24.md`.

Back to the front page: [README.md](../README.md).

---

## The novelty correction, 24 December 2026

> ⚠️ **Novelty correction, 24 December 2026.** An earlier version of this README and of the paper
> claimed that no published study routes between a cheap and a strong judge for failure attribution.
> **That is not true.** [arXiv:2612.08485](https://arxiv.org/abs/2612.08485) (5 December 2026) gates
> an LLM judge behind a rule-based debugger on the same 184 Who&When runs we use, and its §5.5.5
> adds an exploratory **cheap-judge-to-strong-judge cascade**, its §5.5.4 a **random gate** at equal
> call budgets, and its §3.3 a **threshold fixed in advance**. We make **no priority claim**. What
> is particular to this project is narrower and is the only thing we now assert: a **learned**
> policy rather than a constant, **both** models priced in dollars rather than compared by call
> count, and **planted and natural** errors rather than natural alone. That paper could not price
> its cheap judges ("we could not price the cheap judges, so we compare calls") and evaluates
> natural failures only. Full sweep: `reports/novelty_check_2026-12-24.md`.

## How the correction is enforced rather than remembered

`scripts/check_paper_consistency.py` carries the withdrawn phrasings as patterns and fails on any
of them reappearing in the paper, the README, `docs/RESULTS.md` or this file — including the hedged
forms, because a "to our knowledge" in front of a claim known to be false is not a hedge. A
paragraph may quote a withdrawn phrasing in order to disown it, and must say so in the same
paragraph; the allowance is a literal marker, so an accidental reintroduction still fails.

## Three more works, read 27 December 2026

Read in full and added to the paper's related work the same day. **None of them overturns a claim in
the paper**; two narrow one and one corroborates the framing. Full treatment is in the submission's
**Appendix G.3** and in `docs/paper/draft.md` §2.1, §2.4 and §2.6.

| Work | What it is | What it changes here |
|---|---|---|
| **ModCue**, [arXiv:2612.26013](https://arxiv.org/abs/2612.26013) (16 Dec 2026) | **One** LLM call per trace to extract ⟨agent, action, state⟩ triples, then term-suspiciousness scores and a 16-state Markov chain do the attribution. 68.37% agent / 37.77% exact step on Who&When, 184 calls, 84.3–85.2% fewer tokens than CHIEF | **Narrows the cheap-component claim** — statistics instead of a second LLM is cheaper than our trained scorer plus a cheap LLM, and scores higher in its own protocol. ⚠️ **But it fits its scores on Who&When itself over 20 task-grouped 80/20 splits, so that is an in-domain cross-validated figure and ours (Who&When as a pure test set, never trained on) are not comparable with it.** It does not route between models and reports one point with no interval |
| **CoLFA**, [arXiv:2611.14980](https://arxiv.org/abs/2611.14980) (11 Nov 2026) | Already cited as [18]; read in full now. Reorganises the log using hand-off cues. 66–90% fewer tokens, **97.6%** at best, Cost-of-Pass down **71–74%** on LongRCA | **Nearest thing in the literature to a joint accuracy-and-cost measure** — still one point per configuration, not a curve. **Its stated limitation is one our filtered view shares:** it needs collaboration to be *observable* in the log |
| **Trajectory-analysis survey**, [arXiv:2612.05702](https://arxiv.org/abs/2612.05702) (3 Dec 2026, IEEE TSE) | 55 papers, early 2025 to April 2026 | Puts Who&When step accuracy at **25%–52%** and TraceElephant at ~33%, which is the source of our "50–55% for the best reported result". **Across all 55 papers, no enhancement method consumes the "responsible agent" output of an attribution method** — a published reason to expect RQ3's repairs to be hard. And it records a **definitional drift we do not follow**: the field increasingly defines the failure step as the earliest *unrecoverable* step, where we keep Who&When's earliest *decisive* step, so our numbers are not comparable with work using the newer convention |

⚠️ **These three have not been through `reports/reference_check.md`'s arXiv API sweep.** The
identifiers, dates, titles and authors recorded for them come from an indexed research corpus, not
from arXiv's export API, and should be verified before submission the way the 14 December set was.

## What is still checked, and when

A novelty re-check against new publications is scheduled for **1 February 2027** (see the roadmap on
the front page). Its output is a dated file in `reports/`, like
`reports/novelty_check_2026-12-24.md`, rather than an edit to this one.

## Related benchmark checks

Three candidate fresh-failure datasets were checked on metadata only, with no model scored and $0
spent, before the third dataset was chosen: `reports/fresh_dataset_check.md`,
`reports/traceelephant_check.md` and `reports/trajerrbench_check.md`. What each one overlaps with,
and why two of the three were unusable, is recorded there and summarised in
[`docs/RESULTS.md`](RESULTS.md).
