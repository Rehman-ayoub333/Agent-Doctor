# 05b: Front-end specification

**Date:** 28 December 2026 (sixth version: every page fills the window, livelier Agent room, two new pages). **Status:** proposed by the advisor; needs a DEC when the build starts.
**Replaces:** the look and wireframes in `05_dashboard_design.md`. **Keeps:** its six pages, user flows and safety rules (DEC-016, DEC-035).
**Visual reference:** the working prototype in `data/exports/frontend_prototype/` (`index.html`, `room.js`, `room.src.js`, `runs.json`, `desk.json`, `hanken.woff2`, git-ignored). When this text and the prototype differ on looks, follow the prototype. When they differ on data or safety, follow this text.

## 1. What it must do

A person who has never seen the project should understand one failed run in ten seconds: which step broke it, why, and what the diagnosis cost. An examiner should also see, without asking, that the router works on planted errors and fails on real ones.

## 2. The idea behind the look

A living control room. Six ideas come from Rehman's reference video, each with real AgentDoctor data and our own colours and characters:

| Idea in the video | Where it is used |
|---|---|
| Dotted sphere with lines in and out | Overview: the router |
| Lines meeting at one point | Lab: where the free scorer looked |
| Bars that show why things fail | Lab, now balls that sort themselves: what happened to the 280 new real runs |
| Star map with a "now" panel | Runs |
| List beside a detail view | Diagnosis |
| 3D room with agents at desks | Agent room |

**Sixth version, the rule against a "picture" or "PDF" feel:** a page is one live screen, not a document. On a computer the page itself never scrolls; only lists inside it do. No page starts with a big title and a paragraph: the title is in the top bar and the explanation is behind the "?" button. Lists, details and results sit on or beside the main drawing.

Everything can be touched. **Rose means the blamed step or a wrong result, and nothing else.** Do not copy the video's names, text, green-and-blue colours or figures.

## 3. Technology

- Streamlit stays the host and Python stays the only server language (DEC-016). Python reads SQLite and passes JSON to the page.
- **Host (tested by the advisor on 28 December with Streamlit 1.69.0):** put the whole page (`index.html`, `app.css`, `app.js`, `room.js`, fonts, data JSON) in the `static/` folder beside `app.py`, set `server.enableStaticServing = true`, and open `/app/static/index.html`. Streamlit sends `.js` as `application/javascript` and `.html` as `text/html`; the 3D room was built, with no frame and no double scroll bar. `app.py` reads the database, writes the data JSON into `static/` (git-ignored) and sends the visitor to the page. Do not pass scripts through `st.html`: large ones are removed.
- The visible pages are plain HTML, CSS and JavaScript files. No React, no build step, no chart library for the main visuals: they are canvas, as in the prototype. The 3D room uses three.js 0.180.0 (MIT, licence file included), already bundled in `room.js`. Its source is `room.src.js`. Copy the bundle; Node is only needed to change the room.
- Suggested layout: `src/agentdoctor/dashboard/app.py` (host), `data.py` (read-only queries), `web/index.html`, `web/app.css`, `web/app.js`, `web/room.js`, `web/fonts/`.
- Remove Streamlit's menu, footer, padding and colours. The page must fill the window.
- Check the current Streamlit component API and pin the version in an optional `dashboard` dependency group.
- If the static route fails on Rehman's laptop, use the small Python web server already written (`serve.py`) and say so in the HANDOFF.

## 4. Design tokens

| Token | Value | Use |
|---|---|---|
| bg | `#100B0E` with two very soft glows | page |
| panel | `#1B1318` to `#150E12`, 20px corners, thin line | all panels |
| sidebar | 92px rail on the left, icon with its name below; a bar at the bottom on phones | pages |
| ink | `#F7EEE9` | text, selected button, first agent |
| soft | `#B0A2A8` | secondary text |
| rose | `#FF5C85` | blamed step, wrong results |
| sage | `#A9CFA4` | cheap model, found, third agent |
| sand | `#EBC894` | strong model, second agent, played part of the time line |
| mauve | `#C8A4C4` | fourth agent |

- **Type:** Hanken Grotesk (variable, bundled with its licence), weights 250 to 450. Page title 19px in the top bar, text 16px.
- **Buttons:** pills at least 44px high; the selected one is filled ivory.
- **Motion:** on by default, one clock for all of it, only the visible drawing is updated. A "Pause motion" button is always in the header. In the final app, start paused when the system asks for reduced motion, but show a clear "Turn motion on" button. (The third version switched all motion off in that case without saying so, and the page looked like a picture.)

**Never use:** blue, cyan, purple gradients, rose for navigation, bold headings, giant text, large empty areas, tick marks or barcode-like bars, monospace numbers, stock 3D images, brains, emoji, "Welcome back", "System online", made-up trends, or a chart that shows no real data.

## 5. Pages

Seven pages: Overview, Agent room, Runs, Diagnosis, Blame, Router, Lab. Upload and Repair are added when they work; never show an empty page. Nine is the most there will ever be. Never write "Live": all runs are recordings.

Top bar on every page: page title, "?" (what this page shows), "Find a run" (also Ctrl+K: search tasks, agents and pages), the run being watched with its step, and "Pause motion". **The run and the step stay the same when the page changes** between Agent room and Diagnosis. Space plays and pauses; the arrow keys move one step.

### 5.1 Overview
- **Router sphere** fills the page. Choose a test set on the left. Each run travels in, the sphere ripples, and the run leaves as right or wrong on the right. The share of sand-coloured dots is the share sent to the strong model. Buttons: router, always cheap, always strong. A click on the sphere replays.
- The finding is the headline. Bars and one plain sentence for the chosen case at the bottom.
- The prototype knows the totals, not which single run went where. The real page must use the real per-run results.

### 5.2 Agent room
- The 3D room fills the page; the running log is on the right and each line is a button.
- **Body language is the message.** Working: the agent faces its screen and types. Not working: it turns its chair and looks at whoever is speaking. Hand-off: the sender turns and throws a parcel of light, the receiver turns and catches it. Blamed: it turns to us, head and arms down, with rose eyes.
- The working agent's words appear in a bubble above it. Its desk and screen light up. The wall screen shows the task and the step number.
- Light paths on the floor join the agents that hand work to each other; a used path is brighter.
- At the blamed step the camera moves in, rings spread on the floor and a caption says whether people agree. After it, the room light turns rose, and so does the desk edge of every agent that worked after the mistake.
- Views: whole room, follow the work (the camera moves by itself; the default on phones), from above. Drag to look around, scroll to move closer, click an agent to sit beside it.
- Two sources: a real failed run, or ResearchDesk with its ten questions, the ten paragraphs as books on the shelf and as cards, the app's answer beside the correct one, and before and after our search fix.
- Actions come from fixed text rules, never from a model. The looks and gestures are our drawing, not data; say so in the "?" text of the final app.
- Without WebGL the flat view (silk spheres) is used by itself.

### 5.3 Runs
- Every run is a star: size = steps, green = found, rose = missed. Group by blamed agent, result or length. Search dims the rest.
- The panel on the right shows the run being looked at and moves on by itself every five seconds. The "List" button shows the same runs as a list.

### 5.3b Diagnosis (built first)
- List of runs on the left, each with its suspicion curve. On the right: the task, "It broke at step 13", the reason, what people marked, the prices, the live thread drawing, the time line and every step.
- The final page adds the router value ("0.62 is below 0.80, so this run went to the strong model") and a switch between "Full log" and "What the model saw".
- Unopened data never shows a true label.

### 5.3c Blame
- Left: the agent that people marked. Right: the agent that the model blamed. One thread per run: green when it is the same agent, rose when not. Point at a name for its numbers; click a thread to open that run.
- The prototype uses the strong model on the full log (A2). The real page uses A4 and has the "Full log" switch. Recompute every number: with A2, WebSurfer made 33 of the 184 mistakes and was blamed for 3 of those, and the Orchestrator got the blame for 28. This is descriptive and was looked at after the tests.

### 5.3d Router
- One ball per run, sorted by the router value. A gate can be dragged from 0.00 to 1.00 in steps of 0.10. Runs left of the gate fly up to the strong model.
- Beside it: found, random at the same rate, runs sent, cost as a share of always strong, and a small cost and accuracy curve.
- All numbers are the stored ones in `reports/m4_exploratory.md`, sections (d) and (g), and a test compares them. At 0.80 the page says "The setting we fixed before the test. This is the real result." At any other value: "Exploratory: not the setting we tested."
- Two sets: planted (Test B) and real (Test A). The third dataset is added only if its per-run router values are stored.

### 5.4 Upload
- Drop or choose a JSON file. Show the reading result before any cost: steps, agents, problems found.
- Show the estimated list price beside the button. Button text: "Diagnose with the cheap model".
- Live calls are off by default. Strong calls need `ALLOW_STRONG=1`.
- The result opens in the Diagnosis page. Uploaded text is always shown as text, never as HTML.

### 5.5 Repair (RQ3)
- Before results exist: "The repair test has not been run yet" and one line on what it will measure.
- Later: the fix on the left, then two rows of three runs, "With the fix" and "Plain re-run", and the verdict.

### 5.6 Lab
Three views behind three buttons, one at a time:
- **Where the scorer looked:** one line per real run. Each line adds up how much more suspicious than usual the scorer was (z-scores within the run, divided by the square root of the number of steps). All lines meet at the real mistake. Its top suspect was the real mistake in 10 of 181 runs (recomputed from the database on 28 December 2026; the sixth version said 11, which was an error).
- **Was it worth it:** the 280 new real runs as balls that sort themselves: 28 kept, 149 both wrong, 50 fixed, 38 already right, 15 broken.
- **All results:** the table.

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

- Works at 390, 768, 1080, 1440 and 1920px with no sideways scroll. From 901px up, a page fills the window and does not scroll, also at 1366 by 680. Below that it scrolls like a phone page.
- Text contrast at least 4.5:1. Nothing relies on colour alone. Every control works by keyboard with a visible focus ring. Every drawing has a text equivalent on the same page.
- At least 30 frames per second on Rehman's 8 GB laptop on every page, the 3D room included. If not: lower the room's resolution first, then its lights.
- First view under 3 seconds and opening a run under 0.5 seconds on an 8 GB laptop.
- Tests: every page opens; headline numbers match the reports; HTML in an uploaded file does not run; the app cannot write to the database; unopened labels are never sent.
- Do not deploy publicly until each dataset's licence allows its text to be shown online.

## 10. Build order

1. Done 27 December: Diagnosis and Agent room with real frozen-pipeline data (fifth-version look).
2. Host by static files, the new shell (rail, top bar, search, kept step), and Agent room and Diagnosis in the sixth-version look. ResearchDesk from the stored calls.
3. Overview, Runs, Blame, Router, Lab.
4. Upload with mocked answers. Repair after RQ3 has results.
5. Phone sizes, keyboard, tests and speed.

A page is done when its screenshots at 1440 and 390px have been compared with the prototype and the differences fixed or listed.
