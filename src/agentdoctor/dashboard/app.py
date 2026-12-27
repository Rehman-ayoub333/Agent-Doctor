"""The Streamlit host for the AgentDoctor dashboard (DEC-102, 05b §3). $0, no API call.

Streamlit stays the host and Python stays the only server language (DEC-016). This module does as
little as a host can: it reads the database read-only, renders `web/index.html` with the payload
substituted in, and gets out of the way.

**Which component API, and why.** Checked against **Streamlit 1.69.0** on 27 December 2026:

* `st.components.v1.html(html, width, height, scrolling)` renders inside a **sandboxed iframe with
  a fixed pixel height**. `height` is a number; there is no "fill the window" value. That is a
  visible frame and a second scrollbar by construction, which is the failure 05b §3 says to stop
  and report rather than work around.
* `st.html(body, width="stretch", unsafe_allow_javascript=True)` is **not iframed** — it injects
  into the page itself and, since the `unsafe_allow_javascript` flag exists, runs script. That is
  the API this host uses, with Streamlit's own header, footer, menu and padding removed by CSS so
  the page fills the window.

**`st.html` sanitises with DOMPurify**, and what survives that is an empirical question, not a
documented one. `agentdoctor dashboard check` measures it and `tests/test_dashboard.py` pins what
the check found. If a future Streamlit tightens the sanitiser, that test fails rather than the page
quietly losing its canvas.

Run it with `uv run streamlit run src/agentdoctor/dashboard/app.py`, or `agentdoctor dashboard`,
which prints the command.
"""

from __future__ import annotations

from agentdoctor.dashboard import data as data_mod
from agentdoctor.dashboard import page as page_mod

#: Everything Streamlit draws of its own accord. 05b §3: "Remove Streamlit's menu, footer, padding
#: and colours. The page must fill the window."
HOST_CSS = """
#MainMenu, header[data-testid="stHeader"], footer, [data-testid="stToolbar"],
[data-testid="stDecoration"], [data-testid="stStatusWidget"] { display: none !important; }
[data-testid="stAppViewContainer"], [data-testid="stAppViewBlockContainer"],
.stMainBlockContainer, .block-container, section.main {
  padding: 0 !important; margin: 0 !important; max-width: none !important;
}
[data-testid="stVerticalBlock"] { gap: 0 !important; }
html, body, [data-testid="stApp"] { background: #100b0e !important; }
/* One scrollbar, on the page itself. Without this the app container scrolls inside a body that
   also scrolls, which is 05b section 3's "double scroll bars". */
[data-testid="stAppViewContainer"] { overflow: visible !important; }
"""


def main() -> None:
    import streamlit as st

    st.set_page_config(
        page_title="AgentDoctor",
        layout="wide",
        initial_sidebar_state="collapsed",
    )
    st.html(f"<style>{HOST_CSS}</style>")

    try:
        payload = data_mod.page_payload()
    except data_mod.DashboardDataError as exc:
        # Named, not swallowed. 05b section 7: "Missing data is named."
        st.html(
            "<div style='color:#f7eee9;font:350 17px/1.5 sans-serif;padding:40px'>"
            f"<p>The dashboard could not read the database.</p><p>{exc}</p></div>"
        )
        return

    st.html(page_mod.render_inline(payload), unsafe_allow_javascript=True)


if __name__ == "__main__":
    main()
else:  # pragma: no cover - Streamlit imports the module and expects the script to have run
    # `streamlit run app.py` executes this file as `__main__`, so the branch above is the real
    # entry point. Importing it from a test must NOT start drawing, which is why there is nothing
    # here.
    pass
