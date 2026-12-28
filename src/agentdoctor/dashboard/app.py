"""The Streamlit host (DEC-103, 05b §3). $0, no API call, and it cannot make one.

**It does three things and nothing else:** read the database read-only, write the page's data into
`static/`, and send the visitor to `/app/static/index.html`.

**Why the page is not rendered through a component.** DEC-102 measured both of Streamlit 1.69.0's
component APIs on this page. `st.components.v1.html` renders in a sandboxed iframe with a *fixed
pixel height* — a visible frame and a second scroll bar by construction, which 05b §3 names as the
failure to stop on. `st.html(..., unsafe_allow_javascript=True)` is not iframed and got much
further — markup, styles, full window, no double scroll bar, and the data parsed — but it
**silently dropped the two large scripts**: `app.js` at 30,932 characters and `room.js` at 517,496
both vanished from the DOM while a 1.19 MB JSON block survived.

So the scripts never go through a component at all. `server.enableStaticServing = true` makes
Streamlit serve everything in `static/` as ordinary files with their own MIME types, which is the
route the advisor tested on 28 December 2026 against the same version: the 3D room builds, there
is no frame and no double scroll bar. That is DEC-103, and it keeps DEC-016's Python-only stack
untouched — there is still no second server.

**Run it:** `uv run agentdoctor dashboard`, which prints the address and starts Streamlit with the
settings in `.streamlit/config.toml`. `serve.py` is the fallback 05b §3 provides for, and is also
what the frame-rate meter and the width harness run on.
"""

from __future__ import annotations

from agentdoctor.dashboard import data as data_mod

#: Where Streamlit serves `static/` from once `server.enableStaticServing` is on.
PAGE_URL = "/app/static/index.html"

#: Everything Streamlit draws of its own accord. The host page is a redirect, so this only has to
#: stop it flashing its own chrome on the way (05b §3: "Remove Streamlit's menu, footer, padding
#: and colours").
HOST_CSS = """
#MainMenu, header[data-testid="stHeader"], footer, [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
[data-testid="stAppViewContainer"], [data-testid="stAppViewBlockContainer"],
.stMainBlockContainer, .block-container, section.main {
  padding: 0 !important; margin: 0 !important; max-width: none !important;
}
html, body, [data-testid="stApp"] { background: #100b0e !important; color: #b0a2a8;
  font: 350 16px/1.5 "Segoe UI", system-ui, sans-serif; }
a { color: #a9cfa4; }
.boot { padding: 48px max(3vw, 18px); }
"""


def main() -> None:
    import streamlit as st

    st.set_page_config(page_title="AgentDoctor", layout="wide", initial_sidebar_state="collapsed")
    st.html(f"<style>{HOST_CSS}</style>")

    try:
        meta = data_mod.write_static_data()
    except data_mod.DashboardDataError as exc:
        # Named, not swallowed, and not redirected past. 05b §7: "Missing data is named."
        #
        # The exception's own message already names the file and says what to run, so it is shown
        # on its own rather than followed by the same advice in different words — which is what a
        # fresh clone saw on 28 December, and reads as though two things went wrong.
        st.html(
            "<div class='boot'>"
            "<p><strong>The dashboard has no data to show.</strong></p>"
            f"<p>{_escape(str(exc))}</p>"
            "<p>The database is git-ignored, so a fresh clone does not have one. Everything "
            "else in the repository — the tests, the reports, the paper — works without it.</p>"
            "</div>"
        )
        return

    # A real link as well as the redirect: if static serving is off, the meta refresh goes nowhere
    # and the visitor is left on a blank page with no way to tell why. The link makes the failure
    # visible and clickable rather than silent.
    st.html(
        f"<meta http-equiv='refresh' content='0; url={PAGE_URL}'>"
        f"<div class='boot'><p>Opening the dashboard — "
        f"<a href='{PAGE_URL}'>{PAGE_URL}</a></p>"
        f"<p>{meta['n_runs']} runs from <code>{_escape(str(meta['set']))}</code>, "
        f"{meta['n_with_router']} with a router value.</p>"
        "<p>If this page does not move, static serving is off: check that "
        "<code>.streamlit/config.toml</code> sets "
        "<code>server.enableStaticServing = true</code>.</p></div>",
        unsafe_allow_javascript=False,
    )


def _escape(text: str) -> str:
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;").replace('"', "&quot;")
    )


if __name__ == "__main__":
    main()
