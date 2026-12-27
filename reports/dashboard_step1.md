# Dashboard, step 1: Diagnosis and Agent room

**27 December 2026 · $0.00, no API call · DEC-102, following `docs/05b_frontend_spec.md` §10 step 1**

Both pages are built, they read the real database read-only, and they show the frozen pipeline's
own answers. **One thing is blocked and 05b §3 says to stop and report it rather than work around
it: the Streamlit host cannot run the page.** The detail is in §3 below, and the decision is
Rehman's.

---

## 1. What is built

| | |
|---|---|
| **Diagnosis** (05b §5.3b) | The run list with a suspicion sparkline per run, the task, "It broke at step *n*", the model's own stated reason, what the human annotators marked, the prices, the thread drawing, the time line and every step. **Plus the router value**, which 05b calls a final-page feature: *"0.33 · router value: below 0.80, so this run went to the strong model"*. |
| **Agent room** (05b §5.2) | The 3D room, one desk per agent, the working agent's desk and screen lit, the wall screen showing the task and the step number, name tags with each agent's status, drag to look around, three views. Real failed runs from Test A. |
| **Sidebar** | Agent room and Diagnosis only. The four unbuilt pages are not listed — 05b §5: *"never show an empty page"*. |
| **Data** | `data/agentdoctor.db`, opened `mode=ro`. A3 and A4 answers, scorer v1 suspicion scores, the ledger's list prices, and **true labels only for the three opened sets**. |

**Run the pages:**

```bash
uv run agentdoctor dashboard serve
# then open http://127.0.0.1:8765/#diagnosis
```

## 2. The numbers agree with the reports

`reports/m4_results.md` gives the strong arm on Test A as **35.9%** step-exact. The page's own run
list, recomputed from the rows it draws, gives **35.9% — 66 of 184**. A test asserts the two
against each other rather than against a constant, as 05b §7 requires.

The denominator is every run in the set. **181 of the 184 runs have a usable label**, and scoring
only those would read 36.5%, which is the flattering direction; the report scores all 184, so the
page does too.

The router value comes from `eval.m4.load_frozen_policy` — the same code that produced the paper's
numbers, never a re-implementation in JavaScript. Over the 184 runs it escalates **89.7%**, which
is the 90% the report gives.

**⚠️ It is cached, and the reason is a measurement.** Computing it live takes **198 seconds** for
Test A on this laptop, because the path refits the scorer's feature builder on the train split and
re-runs the frozen booster. 05b §9 asks for a first view under 3 seconds. So
`agentdoctor dashboard cache` computes it once into the git-ignored `data/cache/`, and the page
reads that. It is a deterministic function of the frozen booster, the frozen coefficients and the
trace; it reads no label; deleting it costs time and nothing else. **If it is missing the page says
"not computed" rather than showing a number.**

## 3. ⛔ THE STREAMLIT HOST IS BLOCKED, AND THIS IS THE REPORT 05b §3 ASKS FOR

05b §3: *"If Streamlit cannot show the prototype at full window size without a visible frame or
double scroll bars, stop and report it. The fallback, which needs Rehman's OK, is a small Python
web server using the same files."*

**Checked against Streamlit 1.69.0, the current release, on 27 December 2026. Both of its
component APIs were tried on the real page.**

**(a) `st.components.v1.html(html, width, height, scrolling)` — rejected on the API, not on a
trial.** It renders inside a **sandboxed iframe with a fixed pixel height**. `height` is a number
of pixels and there is no value meaning "fill the window". That is a visible frame and a second
scrollbar by construction, which is exactly the failure 05b names.

**(b) `st.html(body, unsafe_allow_javascript=True)` — not iframed, and it gets much further. It
still fails, and the failure is specific.** What worked, measured in the browser:

* the markup survives — `<aside>`, both `<main>` elements and the data tag are all in the DOM;
* the stylesheet applies, and the page **fills the window with no double scrollbar**
  (`document.body.scrollHeight` = `innerHeight` = 703, with Streamlit's menu, header, footer and
  padding removed by CSS);
* **small inline scripts run**: the 633-character payload parser executed and
  `window.AGENTDOCTOR_DATA` held all **184 runs**.

**What failed: the two large scripts were silently dropped.** Python inlines five scripts —
JSON payload 1,189,773 chars, parser 633, frame meter 2,403, `app.js` 30,932 and `room.js`
517,496. Verified on the Python side that all five are in the string handed to `st.html`.
**In the browser only the first three are in the DOM.** `app.js` and `room.js` are gone, so
`window.makeRoom` is undefined and the page sits on "Loading runs" forever.

So the cut is **between 2,403 and 30,932 characters for executable inline JavaScript**, while a
1.19 MB `application/json` script passed untouched — consistent with the DOMPurify sanitisation
`st.html` documents, though **the exact mechanism was not established**: a probe app that rendered
padded scripts of increasing size froze the renderer and the measurement was abandoned rather than
guessed at.

**What this does NOT mean.** It is not "Streamlit cannot host this". It is "`st.html` will not run
a 500 KB three.js bundle". Three things might fix it and none is mine to choose:

1. serve `room.js` and `app.js` as **files** from Streamlit's static directory
   (`server.enableStaticServing = true`) and reference them by URL instead of inlining — the
   sanitiser's size limit would then never see them;
2. accept `st.components.v1.html` with a fixed height and a visible frame, against 05b §3;
3. adopt the small Python web server as the host, which is 05b's own named fallback.

**🔒 Not switching technology.** `src/agentdoctor/dashboard/app.py` is written, pinned and
committed, with option (b)'s findings in its docstring. The local server exists because 05b §9's
frame-rate target and §10's screenshots have to be measured on the page itself rather than inside
a host — not as a decision to replace Streamlit. **Rehman chooses.**

## 4. Frames per second: what was measured, and why it is not the number 05b asks for

**05b §9 wants at least 30 fps on both pages. That number could not be measured in this session,
and the reason is specific rather than a shrug.**

**Chrome throttles `requestAnimationFrame` to about one frame a second when the browser window is
occluded by another window** — and it does so while `document.hidden` stays `false` and
`document.hasFocus()` returns `true`, so a script cannot tell "this page is slow" from "this window
is behind the terminal". Measured here with the window behind: **1015.7 ms between frames**, which
is the 1 Hz floor exactly and is a property of the window manager, not of the page.

What **is** measurable, because it is never throttled, is how long the page's own per-frame work
takes. Timed by wrapping `requestAnimationFrame` and measuring each callback:

| page | median work per frame | p95 | implied rate if nothing throttles it | 30 fps needs |
|---|---:|---:|---:|---:|
| **Diagnosis** | **5.5 ms** | 40.2 ms | ~182 fps | ≤ 33.3 ms |
| **Agent room** (3D, WebGL) | **15.9 ms** | 169 ms | ~63 fps | ≤ 33.3 ms |

**Both medians sit inside the 33.3 ms budget**, the room with about half of it to spare. The p95
figures are high, but every sample was taken at the throttled 1 Hz rate where each frame is
effectively a cold first frame, so they are not a fair reading of a page running at speed.

Two earlier readings, taken when the window was partly visible and so only partly throttled:
**Diagnosis 37.4 fps, Agent room 11.9 fps.** Both are contaminated and **neither is reported as the
answer.**

**Resolution was tested as the lever 05b names first, and it is not the bottleneck.** The room caps
its own pixel ratio at 1.5 and reads it from `devicePixelRatio` each frame. Forcing that to 1.25,
1.0, 0.75 and 0.5 — canvas backing store 1538×562 down to 615×225 — moved the frame rate by less
than the run-to-run noise. **So the room's lights have not been touched either**: 05b says lower
the resolution *first*, and lowering it bought nothing, which is evidence that neither knob is the
one that matters here.

**🔧 For Rehman, so the real number can be had in one command.** The page has a frame meter, off
unless asked for:

```bash
uv run agentdoctor dashboard serve
# open http://127.0.0.1:8765/?fps=1#room  — WITH THE WINDOW IN FRONT
```

It shows both readings side by side — frames actually presented, and milliseconds of work a frame
— and says **"WINDOW IS OCCLUDED: Chrome is capping this at 1 fps"** when it detects the throttle,
so a bad number cannot be mistaken for a slow page.

## 5. Screenshots

A maximised Chrome window on this machine refuses to resize, so neither 1440 nor 390 px could be
set directly. `/shot?w=<width>` puts the real page in a same-origin iframe of exactly that size,
which makes **the page's own media queries evaluate at that width** — scaling a 1536 px screenshot
down would show the 1536 px layout smaller, which is the one thing that would hide a responsive
bug.

```bash
http://127.0.0.1:8765/shot?w=1440&page=diagnosis
http://127.0.0.1:8765/shot?w=390&page=diagnosis
http://127.0.0.1:8765/shot?w=1440&page=room
http://127.0.0.1:8765/shot?w=390&page=room
```

**Taken: Diagnosis at 1440 px**, and it matches the prototype — the 216 px sidebar, the run list
with sparklines, the task, the thread drawing, "It broke at step 5" in rose, the reason, the
annotators' note, and the facts row.

⚠️ **Not taken: the 390 px pair.** Chrome's navigation stopped responding in this session before
they could be captured, and a screenshot of the wrong width is worse than none. **The URLs above
are the whole job**, and 05b §10's "compared with the prototype and the differences fixed or
listed" is not finished until they have been.

## 6. Differences from the prototype, listed rather than hidden

| # | Difference | Why |
|---|---|---|
| 1 | **The Agent room's ResearchDesk source is not available.** The source pills are hidden and only "A real failed run" is active. | The prototype's `desk.json` is ten hand-built questions with their paragraphs. Nothing in `runs`/`steps` holds them — the ResearchDesk pilot exists only as `llm_calls` rows under `purpose = 'researchdesk'` — so wiring it is its own piece of work, not a step-1 detail. |
| 2 | **The sidebar has two entries, not six.** | 05b §5: never show an empty page. |
| 3 | **"See the full diagnosis of this run" leads nowhere from the room.** | It targets the Runs page, which is step 2. |
| 4 | **The facts row shows this run's own cheap-model price and the router value.** The prototype printed a hard-coded `$0.0011` "on average" and no router value. | 05b §4 forbids "a chart that shows no real data", and §5.3b asks for the router value. A run with no stored cheap answer says **"not stored"**; a missing router value says **"not computed"**. |
| 5 | **The ticker, the run list and the step list are the prototype's, now carrying 184 real runs.** | No difference intended; recorded because the text differs from the prototype's sample. |

## 7. The tests 05b §9 asks for

`tests/test_dashboard.py`, **22 tests**, all passing.

| 05b §9 | How it is tested |
|---|---|
| every page opens | both `<main>` elements present and routable; the page renders with real data; the inlined page is self-contained |
| headline numbers match the reports | step-exact accuracy recomputed from the drawn rows against `reports/m4_results.md`'s own figure, parsed out of the report; the router value's τ and escalation rate against `configs/frozen.yaml` |
| HTML in a log does not run | a step whose text is `<script>window.__pwned=1</script>` and one that is `</script><script>bad()</script>`: the payload escapes `<`, `>` and `&` so the data tag cannot be closed, the text survives intact, and the prototype's `esc()` is asserted to still be the thing the step list uses |
| the app cannot write to the database | `mode=ro`: `UPDATE`, `DELETE` and `CREATE TABLE` all raise `readonly`. Not "we do not write" — it cannot |
| unopened labels are never sent | the allowlist is `{testA, third_cal, third_test}`, tested from both ends: a run whose label **is in the database** sends it on `testA` and sends `None` on `train`, and the whole payload is searched for the reason text. The label query is not even run for a closed set, so the values are never loaded into the process |
| the flat view works without WebGL | asserted on the code: `room3d()` wraps `makeRoom` in `try`/`catch`, and on failure sets `RM = 0`, hides the view buttons and **never assigns `SC.ext`** — so the 2D silk-sphere `Stage` keeps drawing. A browser without WebGL cannot be started from pytest, so the mechanism is pinned instead of the behaviour |

Two more, not asked for:

* **`app.js` really is the prototype's code.** It is generated by `scripts/build_dashboard_js.py`
  from five named line ranges plus **six** explicit patches, and the test regenerates it and
  compares byte for byte. "We reused the prototype" is therefore checkable rather than claimed.
* **`room.js` is byte-identical** to the prototype's (sha256 compared), with `LICENSE-three.txt`
  beside it, and the page can reach nothing on the network — no `fetch`, no `XMLHttpRequest`, no
  absolute URL in the markup, and the server sends `connect-src 'none'`.

## 8. What is left in step 1

* the **390 px screenshots**, and the 1440 px Agent room one (§5);
* **Rehman's decision on the host** (§3);
* a **frame-rate reading with the window in front** (§4).

Nothing else in 05b §10 step 1 is outstanding.
