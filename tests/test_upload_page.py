"""05b §5.4's Upload page: it reads a file, prices a call it never makes, and writes nothing.

**What these tests can and cannot do.** The page runs in a browser, so the *behaviour* was
exercised there on 29 December 2026 — every refusal, both schemas, an HTML-and-script payload, the
size limit, and the mocked answer opening in Diagnosis — and `reports/upload_page.md` records what
was run and what came back. What is pinned **here** is everything a Python test can hold still:
the shape of the generated code, the absence of any route that could write or spend, the sample
file's provenance, and the meta block the page prices from.

The three things that would be worst to get wrong, in order:

1. **a mocked answer that looks like a measured one** — the banner, the zeroed figures and the
   explanation are all asserted;
2. **an upload reaching the database or a provider** — there is no path, and the tests say so by
   searching for one;
3. **HTML in an uploaded file running** — every string from the file reaches the page through
   `textContent`, and no `innerHTML` is allowed near it.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
STATIC = REPO / "src" / "agentdoctor" / "dashboard" / "static"
APP_JS = STATIC / "app.js"
INDEX = STATIC / "index.html"
APP_CSS = STATIC / "app.css"
SAMPLE = STATIC / "sample_upload.json"


@pytest.fixture(scope="module")
def js() -> str:
    return APP_JS.read_text(encoding="utf-8")


@pytest.fixture(scope="module")
def upload_js(js: str) -> str:
    """Just the Upload section of the generated script."""
    start = js.index("05b 5.4: Upload.")
    end = js.index("05b 9 asks for at least 30 frames per second")
    return js[start:end]


# --------------------------------------------------------------- the page exists and is linked


def test_the_page_is_in_the_markup_and_in_the_menu() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert '<main id="upload"' in html
    assert '<a href="#upload">' in html
    # The drop zone, the reading result, the button and the price all exist before any file does.
    for node in ("updrop", "upfile", "upread", "upfacts", "upprob", "upgo", "upcost", "upsay"):
        assert f'id="{node}"' in html, f"the Upload page has no #{node}"


def test_the_page_describes_itself_in_the_router(upload_js: str) -> None:
    assert "PG.upload=[" in upload_js
    assert "goes nowhere else" in upload_js


# --------------------------------------------------------------- a mock must look like a mock


def test_the_mocked_answer_says_so_in_three_places(upload_js: str) -> None:
    html = INDEX.read_text(encoding="utf-8")
    # 1. on the Upload page, above the reading result
    assert "Example answer. No model was called." in html
    # 2. on the Diagnosis page, whenever an uploaded run is open
    assert 'id="upmock"' in html
    assert "function upBanner()" in upload_js
    assert "e.hidden=!(RUNS[cur]&&RUNS[cur].mock)" in upload_js
    # 3. inside the answer itself, where a reader looking at the figures would see it
    assert "Example answer. No model was called. This placeholder always blames the first step" in (
        upload_js
    )


def test_the_mocked_answer_carries_no_number_that_could_pass_for_a_result(upload_js: str) -> None:
    """Confidence, both costs and the router value are zero, and the step is always the first."""
    body = upload_js[upload_js.index("function upDiagnose()") :]
    assert "p:1,pa:UPRUN.s[0][0],c:0,usd:0,cheap_usd:0" in body
    assert "router:0" in body
    assert "labels_open:false" in body


def test_the_price_is_an_estimate_in_the_words_the_spec_asks_for(upload_js: str) -> None:
    """05b §8: "List-price cost" with the note "tokens times public price"."""
    assert "at list price — tokens times public price" in upload_js
    assert "About $" in upload_js
    # ...and it comes from the config, not from a number typed into the page.
    assert "u.input_per_1m" in upload_js and "u.output_per_1m" in upload_js
    assert not re.search(r"0\.17|0\.36", upload_js), "a price is hard-coded in the page"


def test_live_calls_are_named_as_off_with_the_freeze_date(upload_js: str) -> None:
    assert "Live calls are off until" in upload_js
    assert "u.spend_freeze_until" in upload_js
    assert "spend nothing" in upload_js


# --------------------------------------------------------------- it refuses, politely


@pytest.mark.parametrize(
    "fragment",
    [
        "That file is not JSON.",
        "That file is empty (0 bytes).",
        "That file holds an empty list.",
        "No steps in that file.",
        "The steps field is a ",
        "That run has no steps in it.",
        ", not a step.",
        "over the ",  # the size limit
    ],
)
def test_every_refusal_has_a_sentence(upload_js: str, fragment: str) -> None:
    assert fragment in upload_js, f"no refusal says {fragment!r}"


def test_a_refusal_hides_the_reading_result_rather_than_leaving_it_stale(upload_js: str) -> None:
    """A refused file must not leave the previous file's facts on screen under a new error."""
    assert "function upClear(){UPRUN=null;const r=$('upread');if(r)r.hidden=true}" in upload_js
    assert upload_js.count("upClear()") >= 6


def test_the_size_limit_is_checked_before_the_file_is_read(upload_js: str) -> None:
    body = upload_js[upload_js.index("function upFile(") :]
    limit = body.index("over the ")
    read = body.index("fr.readAsText(file)")
    assert limit < read, "the file is read before its size is checked"


# --------------------------------------------------------------- nothing runs, nothing is written


def test_no_text_from_the_file_reaches_the_page_as_html(upload_js: str) -> None:
    """05b §9: HTML in an uploaded file does not run. The way to be sure is to have no path."""
    assert "innerHTML" not in upload_js, "the Upload code assigns innerHTML somewhere"
    assert "insertAdjacentHTML" not in upload_js
    assert "document.write" not in upload_js
    assert "eval(" not in upload_js
    # It builds nodes and sets their text instead.
    assert "createElement" in upload_js and "textContent" in upload_js


def test_the_page_cannot_send_the_upload_anywhere(upload_js: str) -> None:
    for forbidden in ("fetch(", "XMLHttpRequest", "navigator.sendBeacon", "WebSocket", "method:"):
        assert forbidden not in upload_js, f"the Upload code uses {forbidden}"


def test_the_dashboard_never_opens_a_writable_database_or_a_provider(js: str) -> None:
    """The upload is never written: the whole page is read-only by construction.

    `app.py` opens the database read-only and writes JSON; nothing in the dashboard package
    imports a provider client. Asserted on the source rather than trusted.
    """
    app = (REPO / "src" / "agentdoctor" / "dashboard" / "app.py").read_text(encoding="utf-8")
    assert "upload" not in app.lower(), "app.py has grown an upload path"
    package = REPO / "src" / "agentdoctor" / "dashboard"
    for module in sorted(package.glob("*.py")):
        source = module.read_text(encoding="utf-8")
        # Imports and calls, not mentions: `upload_meta` names both providers in a string, to ask
        # the spend freeze about them, which is the opposite of reaching one.
        for forbidden in ("import groq", "import anthropic", "from groq", "from anthropic",
                          "run_arm(", ".chat.completions", "messages.create("):
            assert forbidden not in source, f"{module.name} reaches a provider: {forbidden}"
    assert "INSERT INTO" not in js and "sqlite" not in js.lower()


def test_the_only_file_the_page_fetches_are_its_own(js: str) -> None:
    urls = set(re.findall(r"fetch\(['\"]([^'\"]+)['\"]", js)) | set(
        re.findall(r"\['([a-z.]+json)','([a-z.]+json)','([a-z.]+json)'\]", js)[0]
        if re.findall(r"\['([a-z.]+json)','([a-z.]+json)','([a-z.]+json)'\]", js)
        else []
    )
    for url in urls:
        assert not url.startswith(("http:", "https:", "//")), f"the page fetches {url}"


# --------------------------------------------------------------- the sample file is ours


def test_the_sample_file_is_small_valid_and_written_by_us() -> None:
    raw = SAMPLE.read_text(encoding="utf-8")
    data = json.loads(raw)
    assert len(raw.encode("utf-8")) < 4096, "the sample is meant to be small"
    assert isinstance(data["steps"], list) and len(data["steps"]) >= 3
    for step in data["steps"]:
        assert isinstance(step["name"], str) and isinstance(step["content"], str)
    # It must say where it came from, because a sample with no provenance is a licence question.
    assert "Written by hand" in data["note"]
    assert "No benchmark text" in data["note"]
    # ...and it must not be a benchmark run: no run id from either corpus, no ground-truth block.
    assert "mistake_agent" not in raw and "is_injected" not in raw
    assert not re.search(r"(gaia|macnet|magentic|mathchat|humaneval|bigcodebench)", raw, re.I)


def test_the_page_offers_the_sample_and_no_other_download() -> None:
    html = INDEX.read_text(encoding="utf-8")
    assert 'href="sample_upload.json" download' in html


# --------------------------------------------------------------- the meta block it prices from


def test_the_upload_meta_is_read_from_config_and_spends_nothing() -> None:
    from agentdoctor.dashboard import upload_meta

    block = upload_meta.build()
    assert block["cheap_model"], "no cheap model to price"
    assert block["input_per_1m"] > 0 and block["output_per_1m"] > 0
    assert block["prompt_cap_tokens"] == 7500, "the frozen prompt cap (DEC-065)"
    assert block["max_bytes"] == 2 * 1024 * 1024
    # DEC-100's date, from the config rather than typed here.
    assert block["spend_freeze_until"] == "2027-01-11"
    assert block["frozen"] is True, "the freeze is in force until 11 Jan 2027"
    source = (REPO / "src" / "agentdoctor" / "dashboard" / "upload_meta.py").read_text(
        encoding="utf-8"
    )
    assert "client" not in source.lower() and "requests" not in source


def test_the_written_meta_carries_the_upload_block() -> None:
    meta = STATIC / "meta.json"
    if not meta.is_file():
        pytest.skip("meta.json is git-ignored; run `agentdoctor dashboard data` first")
    block = json.loads(meta.read_text(encoding="utf-8")).get("upload")
    assert block, "meta.json has no upload block, so the page would price at zero"
    assert block["cheap_model"] and block["spend_freeze_until"]


def test_the_page_reads_the_meta_lazily(upload_js: str) -> None:
    """A const read at parse time is empty — META arrives with the fetch, and the price was $0."""
    assert "const UP=()=>" in upload_js
    assert "const UP=(META" not in upload_js
