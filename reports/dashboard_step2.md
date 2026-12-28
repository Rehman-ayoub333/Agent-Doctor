# Dashboard, the sixth-version build: all seven pages

**28 December 2026 · $0.00, no API call · DEC-103, following `docs/05b_frontend_spec.md` (sixth
version)**

**The host question from 27 December is settled, and it was the smallest of the three options.**
All seven of 05b's pages are built on real data, read-only. What is not finished is listed in §7.

---

## 1. The host: Streamlit, serving its own static folder

DEC-102 reported that `st.html` silently dropped `app.js` (30,932 characters) and `room.js`
(517,496), and listed three ways forward without choosing. **Rehman chose option (1)** (DEC-103),
and it is the one that needed no new technology: the page is not passed through a component at
all. `index.html`, `app.css`, `app.js`, `room.js`, the font and three JSON files sit in
`src/agentdoctor/dashboard/static/`, `server.enableStaticServing = true`, and the visitor is sent
to `/app/static/index.html`.

**Measured on this laptop, 28 December, Streamlit 1.69.0:**

| file | status | content type | bytes |
|---|---|---|---:|
| `index.html` | 200 | `text/html; charset=utf-8` | 8,607 |
| `app.js` | 200 | `application/javascript` | 79,305 |
| `room.js` | 200 | `application/javascript` | 540,438 |
| `app.css` | 200 | `text/css; charset=utf-8` | 32,168 |
| `runs.json` | 200 | `application/json` | 1,312,882 |
| `meta.json` | 200 | `application/json` | — |

The 3D room builds. **No frame and no double scroll bar**: at the Streamlit host, with the window
at 1536 × 647, `document.scrollWidth` = `clientWidth` = 1536 and `scrollHeight` = `clientHeight` =
647. That is 05b §3's own test.

`app.py` does three things: open the database read-only, write the JSON into `static/`, redirect.
`.streamlit/config.toml` binds to **127.0.0.1 only** — on 27 December Streamlit printed a LAN and
an external URL for a page that shows run text whose licences (05b §9) do not allow publishing.

**`serve.py` was not needed and is kept as 05b §3's fallback**, plus the frame meter and the width
harness. It now serves the same files as files, so the two hosts send identical bytes.

```bash
uv run agentdoctor dashboard                 # Streamlit, the host
uv run agentdoctor dashboard data            # write the JSON, start nothing
uv run agentdoctor dashboard serve           # the fallback, the fps meter and /shot
```

## 2. The seven pages, and where every number comes from

| Page | What it draws | Source |
|---|---|---|
| **Overview** | the router sphere, three set cards, the bars | `reports/m4_results.md` + `reports/third_dataset.md`, parsed |
| **Agent room** | the 3D room, two sources | `runs`/`steps`/`predictions`; ResearchDesk from `llm_calls` |
| **Runs** | 184 stars | the per-run rows |
| **Diagnosis** | the run list, the thread drawing, the time line, the router value | `predictions` A3/A4, `step_scores` v1, `llm_calls`, `labels` |
| **Blame** | who made the mistake against who got blamed | `labels.agent` against `predictions.agent`, per arm |
| **Router** | the draggable gate and the cost–accuracy curve | `reports/m4_exploratory.md` (d) and (g), parsed |
| **Lab** | the scorer fan, the worth-it balls, the results table | recomputed from the database; `reports/third_dataset.md` |

**Nothing on any page is a constant copied from a report.** The Router's figures, the Overview's
cards and the Lab's breakdown are parsed out of the reports by Python and handed to the page in
`meta.json`; the prototype's hand-written arrays survive only as a fallback for a page opened
without it. Tests compare the parsed values with the report, row by row.

## 3. Three numbers that moved, and one that does not reproduce

**(a) Test A's router escalated 165 runs, not 166.** `m4_results.md` rounds the escalation rate to
**90%**, and 90% of 184 is 165.6. The τ sweep gives **89.7%**, which is 165, and the count is what
the Overview draws as dots. The precise rate is used.

**(b) The Lab's "Kept the cheap answer" is 28, not 23.** *Missed help* is a **not-escalated**
category — the strong model would have fixed the run and was never called — so it belongs with the
kept answers. The five bars now sum to 280, which is the check that caught it.

**(c) A parser bug worth naming.** The first version of the Router parser took a fixed
6,000-character window over section (g); it ran out of Test A's table and into Test B's, and
because the rows are keyed by τ the second set silently overwrote the first. The wrong numbers
looked entirely plausible. The window is bounded by the next heading now, and a test asserts the
two sets' controls differ.

**(d) ⚠️ 05b §5.6's "11 of 181" does not reproduce. It is 10 of 181.** The spec says *"(recompute
from the database)"*, so it was recomputed. The **denominator matches exactly** — 181 Test A runs
have both a scored step list and a usable label. The numerator does not: both `rank = 1` and the
maximum score give **10**, and `steps.idx`, `step_scores.idx` and `labels.step` are all 1-based
and agree on the same run, so this is not an off-by-one here. **The page prints what was counted.**
For Rehman: this is one run, and it is the kind of difference worth knowing the cause of before
the figure appears in the paper.

## 4. The Blame page's own recomputation

05b §5.3c: *"The real page uses A4 and has the 'Full log' switch. Recompute every number: with A2,
WebSurfer made 33 of the 184 mistakes and was blamed for 3 of those, and the Orchestrator got the
blame for 28."*

| | made the mistake | blamed correctly | the Orchestrator got the blame for |
|---|---:|---:|---:|
| **A2**, the full log — 05b's own figures | 33 | **3** | **28** |
| **A4**, the frozen pipeline — what the page opens on | 33 | **1** | **30** |

Both reproduced from the database and pinned by a test. The page's opening sentence was the
prototype's hard-coded A2 count on a page that opens on A4; it is now counted from the same table
the threads are drawn from, and it changes with the switch.

## 5. The ResearchDesk source: rebuilt, and what could not be

05b §5.2's second source is rebuilt from `llm_calls` alone — the prompt, the corpus and the gold
answer were never written to the ledger.

**Rebuilt:** the replies in order; **who spoke**, from fixed text rules on the reply itself
(`SEARCH`/`READ`/`FOUND` is the Researcher, `ANSWER`/`REWORK` the Verifier-Writer, the first reply
the Planner) which is what 05b §5.2 asks for; what was searched for; the app's answer; and before
and after the search fix, counted from the rows: **83 of 123 sittings asked for a paragraph before
the fix, 191 of 200 after**.

**Named on the page and left empty, never invented:** the question (only the Planner's restatement
was stored, and it is labelled as a restatement), the ten paragraphs (the corpus is read from disk
at run time), and the correct answer. The paragraph shelf is **hidden** rather than drawn as ten
blank cards.

## 6. The checks 05b §9 asks for

**Widths**, measured inside a same-origin iframe of exactly each size, so the page's own media
queries evaluate there:

| width × height | sideways scroll | page scrolls | 05b §9 says |
|---|---|---|---|
| 1440 × 900 | **no** (1440 = 1440) | **no** (900 = 900) | fills the window, does not scroll |
| 1366 × 680 | **no** (1366 = 1366) | **no** (680 = 680) | named explicitly; same |
| 390 × 844 | **no** (375 = 375) | yes, 1701 of 844 | "below that it scrolls like a phone page" |

All three as specified. At 390 the rail becomes a bottom bar with all seven icons and the run list
becomes a horizontal strip, which is 05b §4's "a bar at the bottom on phones".

**HTML in a log does not run.** The step list contains **0** `<script>` or `onerror` elements after
rendering 184 real runs, and `window.__pwned` is undefined. Every string reaching the DOM goes
through the prototype's `esc()`, and a test asserts `esc` is still what the step list uses.

**Keyboard.** Ctrl+K opens the search. The arrow keys move a step — the watched-run badge went
from step 7 to step 8 on three right presses — and exactly one step carries `aria-current`. **218
visible controls, 0 without a name** (text, `aria-label` or `title`).

**Frames per second — measured as far as this machine allows, and the rest is one command.**

Chrome throttles `requestAnimationFrame` to **1 Hz** when the browser window is occluded, while
`document.hidden` stays false, so the presented rate cannot be read from an automated session.
What is never throttled is how long the page's own per-frame work takes:

| page | work per frame | implied rate | 30 fps needs |
|---|---:|---:|---:|
| **Diagnosis** | **4.4 ms** | ~227 fps | ≤ 33.3 ms |
| **Agent room** (3D) | **12.4 ms** | ~81 fps | ≤ 33.3 ms |

Both are comfortably inside the budget, and the room is faster than the fifth version's 15.9 ms.
**The room's resolution and lights are untouched**, because 05b §9's first lever was already
measured on 27 December as not the bottleneck.

🔧 **For Rehman, with the window in front:**

```
http://127.0.0.1:8501/app/static/index.html?fps=1#room
```

The meter shows both readings and says **"WINDOW IS OCCLUDED: Chrome is capping this at 1 fps"**
when it detects the throttle, so a bad number cannot be mistaken for a slow page.

## 7. What is not finished

* **The presented frame rate** has not been read with the window in front (§6).
* **Upload and Repair** are not built. 05b §5: *"added when they work"*; Repair needs RQ3, which
  cannot start before 11 January 2027 (DEC-100, DEC-101).
* **The Router's third dataset** is absent from the gate, as 05b §5.3d allows: *"The third dataset
  is added only if its per-run router values are stored."* They are not — only the escalation
  decisions are, in `reports/third_routing.json`.
* **05b §5.6's "11 of 181"** is unexplained (§3d).
* The Overview's **three verdict sentences** are still the prototype's wording. Every number on
  that page is the report's; those three sentences are prose about what the numbers mean, and
  rewriting them from a table would lose the point each is making. Listed rather than hidden.
