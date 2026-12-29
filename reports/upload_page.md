# The Upload page: what was built, and what was run in a browser

**29 December 2026. $0, no API call, nothing written anywhere.** 05b §5.4, built under DEC-106.

## 1. The route, and why it is this one

The page is served as **static files** from Streamlit's `static/` directory (DEC-103): the visitor
is redirected to `/app/static/index.html`, and Streamlit never sees another request from it. There
is therefore **no endpoint an upload could be posted to**, and adding one would mean either a
Streamlit widget on a page that has none or a second server — both of which 05b §3 tells us to
report rather than adopt.

**So the file is read in the browser, with `FileReader`.** That is not a workaround: it is the
simplest route that works, and it has a property the server route does not — **the file never
leaves the laptop**. DEC-106 records the choice.

## 2. What it does

| Step | What the page does |
|---|---|
| Choose or drop | A file input and a drop zone, both on the existing `.glass` card. 2 MB limit, checked **before** the file is read |
| Read | Our own export (`steps` / `s`) **and** the Who&When format (`history`), normalised to the shape the Diagnosis page already draws |
| Show first | File name, step count, agent count, whether the file carries an answer of its own, the agents it read, and the problems found — **all before any cost is shown** |
| Price | "About $0.0007 at list price — tokens times public price, 113 in and 2000 out on `openai/gpt-oss-20b`", from `configs/pricing.yaml` through `meta.json`. **No price is typed into the page** |
| Refuse to spend | "Live calls are off until 2027-01-11, so this button will show an example answer and spend nothing", with the date read from DEC-100's `spend_freeze.until` |
| Diagnose | A **mocked** answer that always blames the first step and says so, opened in Diagnosis under a banner |

**Problems it reports while reading:** steps with no text, steps that name no agent, a file with no
answer of its own, and a trace over the frozen 7,500-token prompt cap ("a real run would be
trimmed, which changes the question").

## 3. A mocked answer must never look like a result

Three places say so, and a test asserts each one:

1. on the Upload page, above the reading result;
2. on the Diagnosis page, as a banner, for as long as an uploaded run is open;
3. **inside the answer itself** — "Example answer. No model was called. This placeholder always
   blames the first step, so it is not a diagnosis of anything."

Every figure it carries is zero: confidence 0%, strong cost $0.0000, cheap cost $0.0000, router
value 0.00. There is no number on the screen that could be mistaken for a measurement.

## 4. What was run in a browser, 29 December 2026

Chrome, against `http://127.0.0.1:8501/app/static/index.html#upload`. Each file was delivered as a
real `drop` event carrying a real `File`.

| Case | What came back |
|---|---|
| our own sample (`sample_upload.json`) | "Read 5 steps. Nothing has been sent anywhere." |
| Who&When shape (`history`, `mistake_agent`, `mistake_step`) | "Read 3 steps…", its own answer shown as the file's claim |
| not JSON | "That file is not JSON. The reader stopped at: Unexpected token 'h'…" |
| 0 bytes | "That file is empty (0 bytes)." |
| `{"question":"x"}` | "No steps in that file. A run needs a "steps" list (our export) or a "history" list (the Who&When format)." |
| `{"steps":"not a list"}` | "The steps field is a string, not a list." |
| `[]` | "That file holds an empty list. Choose a run." |
| `{"steps":[1,2,3]}` | "Step 1 is a number, not a step." |
| 2 MB + 1 | "That file is 2.0 MB, over the 2 MB this page reads. Upload one run rather than a whole dataset." |
| **HTML and a `<script>` in two fields** | shown as **text**: `window.__pwned` stayed `false`, `document.querySelectorAll('#upload script, #upload img, #upload b, #upload h1')` returned **0**, and the agent name read back as the literal `<b>bold</b>` |

**Nothing was written and nothing was sent.** `fetch` and `XMLHttpRequest` were wrapped before the
run; the only request in the whole exercise was the `GET sample_upload.json` the test itself made.

## 5. The three widths (05b §9)

Measured through `serve.py`'s width harness, which is the only way to see a width a maximised
window cannot take.

| Width | Result |
|---|---|
| 1440 (1536 inner) | no sideways scroll — `scrollWidth` 1536 = `clientWidth` 1536 |
| **1366 × 680** | **fills the window and does not scroll**: `scrollHeight` 680 = `innerHeight` 680, `scrollWidth` = `clientWidth` = 1366 |
| 390 | scrolls like a phone page, no sideways scroll (375 = 375), rail as a bottom bar like every other page |

**No new look.** The drop zone is the existing `.glass` card with a dashed edge; the facts are a
plain definition list; the only new CSS is that edge, the sand colour for the example-answer line,
and the grid for the facts.

## 6. What is not built

**Repair**, deliberately: 05b §5 adds a page when it works, and Repair needs RQ3, which cannot
start before **11 January 2027** (DEC-100). The upload is also **not** scored — the page says so
when the file carries no answer of its own — and the mocked answer is not a diagnosis of anything.
