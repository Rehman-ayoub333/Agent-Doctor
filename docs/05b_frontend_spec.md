# 05b: Front-end specification

**Date:** 27 December 2026 (fifth version, after Rehman's reference video). **Status:** proposed by the advisor; needs a DEC when the build starts.
**Replaces:** the look and wireframes in `05_dashboard_design.md`. **Keeps:** its six pages, user flows and safety rules (DEC-016, DEC-035).
**Visual reference:** the working prototype in `data/exports/frontend_prototype/` (`index.html`, `room.js`, `room.src.js`, `runs.json`, `desk.json`, `hanken.woff2`, git-ignored). When this text and the prototype differ on looks, follow the prototype. When they differ on data or safety, follow this text.

## 1. What it must do

A person who has never seen the project should understand one failed run in ten seconds: which step broke it, why, and what the diagnosis cost. An examiner should also see, without asking, that the router works on planted errors and fails on real ones.

## 2. The idea behind the look

A living control room. Seven ideas come from Rehman's reference video, each with real AgentDoctor data and our own colours and characters:

| Idea in the video | Where it is used |
|---|---|
| Dotted sphere with lines in and out | Overview: the router |
| Pipeline with counts | Overview: how one failed run is checked |
| Lines meeting at one point | Lab: where the free scorer looked |
| Bars that show why things fail | Lab: what happened to the 280 new real runs |
| Star map with a "now" panel | Runs |
| List beside a detail view | Diagnosis |
| 3D room with agents at desks | Agent room |

Everything can be touched. **Rose means the blamed step or a wrong result, and nothing else.** Do not copy the video's names, text, green-and-blue colours or figures.

## 3. Technology

- Streamlit stays the host and Python stays the only server language (DEC-016). Python reads SQLite and passes JSON to the page.
- The visible pages are plain HTML, CSS and JavaScript files loaded as a Streamlit component. No React, no build step, no chart library for the main visuals: they are canvas, as in the prototype. The 3D room uses three.js 0.180.0 (MIT, licence file included), already bundled in `room.js`. Its source is `room.src.js`. Copy the bundle; Node is only needed to change the room.
- Suggested layout: `src/agentdoctor/dashboard/app.py` (host), `data.py` (read-only queries), `web/index.html`, `web/app.css`, `web/app.js`, `web/room.js`, `web/fonts/`.
- Remove Streamlit's menu, footer, padding and colours. The page must fill the window.
- Check the current Streamlit component API and pin the version in an optional `dashboard` dependency group.
- **If Streamlit cannot show the prototype at full window size without a visible frame or double scroll bars, stop and report it.** The fallback, which needs Rehman's OK, is a small Python web server using the same files.

## 4. Design tokens

| Token | Value | Use |
|---|---|---|
| bg | `#100B0E` with two very soft glows | page |
| panel | `#1B1318` to `#150E12`, 20px corners, thin line | all panels |
| sidebar | 216px, on the left; becomes a row on phones | pages |
| ink | `#F7EEE9` | text, selected button, first agent |
| soft | `#B0A2A8` | secondary text |
| rose | `#FF5C85` | blamed step, wrong results |
| sage | `#A9CFA4` | cheap model, found, third agent |
| sand | `#EBC894` | strong model, second agent, played part of the time line |
| mauve | `#C8A4C4` | fourth agent |

- **Type:** Hanken Grotesk (variable, bundled with its licence), weights 250 to 450. Page title 29 to 46px, text 16px, the agent's words 19px.
- **Buttons:** pills at least 44px high; the selected one is filled ivory.
- **Motion:** on by default, one clock for all of it, only the visible drawing is updated. A "Pause motion" button is always in the header. In the final app, start paused when the system asks for reduced motion, but show a clear "Turn motion on" button. (The third version switched all motion off in that case without saying so, and the page looked like a picture.)

**Never use:** blue, cyan, purple gradients, rose for navigation, bold headings, giant text, large empty areas, tick marks or barcode-like bars, monospace numbers, stock 3D images, brains, emoji, "Welcome back", "System online", made-up trends, or a chart that shows no real data.

## 5. Pages

Sidebar: Watch (Overview, Agent room), Failed runs (Runs, Diagnosis), Evidence (Lab). Upload and Repair are added when they work; never show an empty page. The top bar shows real recorded actions and the words "Recorded runs". Never write "Live".

### 5.1 Overview
- Title = the finding. Five numbers: runs in the final tests, router result on the three test sets, spend.
- **Router sphere:** choose a test set on the left. Each run travels in, the sphere ripples, and the run leaves as right or wrong. The share of sand-coloured dots is the share sent to the strong model. Buttons: router, always cheap, always strong. A click on the sphere replays.
- **Pipeline:** failed run, free scorer, cheap model, router, strong model, answer, with run counts.
- **Bars** and one plain sentence for the chosen case.
- The prototype knows the totals, not which single run went where. The real page must use the real per-run results.

### 5.2 Agent room
- A 3D room. One desk per agent. The working agent types, its desk and screen light up, and the screen shows its action and its words. The wall screen shows the task and the step number.
- A parcel of light flies between desks at each hand-off. The blamed step turns the desk rose, with rings on the floor.
- Views: whole room, follow the work, from above. Drag to look around. Click an agent to sit beside it and read: what it is doing, its words, its part in the run.
- Two sources: a real failed run, or ResearchDesk with its ten questions, the ten paragraphs as books on the shelf and as cards, the app's answer beside the correct one, and before and after our search fix.
- Actions come from fixed text rules, never from a model.
- Without WebGL the flat view (silk spheres) is used by itself.

### 5.3 Runs
- Every run is a star: size = steps, green = found, rose = missed. Group by blamed agent, result or length. Search dims the rest.
- The panel on the right shows the run being looked at and moves on by itself every five seconds. The same runs are listed below.

### 5.3b Diagnosis (built first)
- List of runs on the left, each with its suspicion curve. On the right: the task, "It broke at step 13", the reason, what people marked, the prices, the live thread drawing, the time line and every step.
- The final page adds the router value ("0.62 is below 0.80, so this run went to the strong model") and a switch between "Full log" and "What the model saw".
- Unopened data never shows a true label.

### 5.4 Upload
- Drop or choose a JSON file. Show the reading result before any cost: steps, agents, problems found.
- Show the estimated list price beside the button. Button text: "Diagnose with the cheap model".
- Live calls are off by default. Strong calls need `ALLOW_STRONG=1`.
- The result opens in the Diagnosis page. Uploaded text is always shown as text, never as HTML.

### 5.5 Repair (RQ3)
- Before results exist: "The repair test has not been run yet" and one line on what it will measure.
- Later: the fix on the left, then two rows of three runs, "With the fix" and "Plain re-run", and the verdict.

### 5.6 Lab
- **Where the free scorer looked:** one line per real run. Each line adds up how much more suspicious than usual the scorer was (z-scores within the run, divided by the square root of the number of steps). All lines are moved so that they meet at the real mistake. Its top suspect was the real mistake in 11 of 181 runs (recompute from the database).
- What happened to the 280 new real runs, and whether the strong model was worth calling: 149 both wrong, 50 fixed, 38 already right, 15 broken.
- Table of all final results. Later: a cost and accuracy curve with a threshold slider. The frozen 0.80 is marked; any other value shows "Exploratory: not the value we tested".

## 6. Main components

### 6.1 Time line
A smooth hill of the scorer's suspicion, agent colours below it, a handle to pull, marks for the blamed step and the real mistake. Arrow keys work. Long runs play faster.

### 6.2 Thread drawing
One group of threads per step, all joining at the blamed step, moving gently, with small lights travelling in. Hover names a step; a click goes to it. It is a drawing of the run, not measured attention.

## 7. Data

Read-only connection to `data/agentdoctor.db`.

| Shown | Source |
|---|---|
| task, steps, agents | `runs`, `steps` |
| suspicion | `step_scores`, version v1 |
| true step, reason | `labels` |
| cheap and strong answers | `predictions`, A3 and A4 (frozen pipeline); A1 and A2 only when marked "full log" |
| reason text, tokens, price | `llm_calls` |
| router value | frozen signals and coefficients, via existing code in `router/`; never re-implemented in JavaScript |

- Send one run at a time. The run list carries only what the rows need.
- Headline numbers come from the same functions as `reports/m4_results.md`. A test fails if they differ.
- A dataset that is not opened never sends its labels to the browser, not even hidden.
- Missing data is named: "No cheap answer is stored for this run."

## 8. Words on screen

Plain words. "Real errors", not "natural faults". "Blamed step", not "predicted decisive step". "List-price cost" with the note "tokens times public price". Sentence case. A button says what it does. Never say the tool works on all failures.

## 9. Quality bar

- Works at 390, 768, 1080, 1440 and 1920px with no sideways scroll. The right column moves under the main one below 1160px.
- Text contrast at least 4.5:1. Nothing relies on colour alone. Every control works by keyboard with a visible focus ring. Every drawing has a text equivalent on the same page.
- At least 30 frames per second on Rehman's 8 GB laptop on every page, the 3D room included. If not: lower the room's resolution first, then its lights.
- First view under 3 seconds and opening a run under 0.5 seconds on an 8 GB laptop.
- Tests: every page opens; headline numbers match the reports; HTML in an uploaded file does not run; the app cannot write to the database; unopened labels are never sent.
- Do not deploy publicly until each dataset's licence allows its text to be shown online.

## 10. Build order

1. Host, sidebar, tokens, fonts, Diagnosis and Agent room with real frozen-pipeline data. **Stop for Rehman's review.**
2. Overview and Runs.
3. Lab.
4. Upload with mocked answers, then Repair.
5. Phone sizes, keyboard, tests and speed.

A page is done when its screenshots at 1440 and 390px have been compared with the prototype and the differences fixed or listed.
