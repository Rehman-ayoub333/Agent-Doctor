"""Turn `web/index.html` plus a payload into the HTML a browser is served (DEC-102).

One function, shared by both hosts — the Streamlit app and the plain local server — so the page
Rehman screenshots and the page Streamlit shows are byte-identical apart from where they are served
from. Without that, a measurement on one says nothing about the other.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from agentdoctor.dashboard.data import WEB_DIR

PLACEHOLDER = "__AGENTDOCTOR_DATA__"


def payload_script(payload: dict[str, Any]) -> str:
    """JSON safe to put inside a `<script type="application/json">` tag.

    `</script>` inside a string would end the tag early and turn data into markup, so the three
    sequences that can do that are escaped. `json.dumps` already escapes nothing of the sort —
    this is the one piece of injection defence the standard library does not do for us.
    """
    text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return text.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")


def render(payload: dict[str, Any], *, web_dir: Path | None = None) -> str:
    """The full page, with the payload substituted in."""
    directory = web_dir or WEB_DIR
    template = (directory / "index.html").read_text(encoding="utf-8")
    if template.count(PLACEHOLDER) != 1:
        raise RuntimeError(
            f"web/index.html must contain exactly one {PLACEHOLDER}; "
            f"found {template.count(PLACEHOLDER)}"
        )
    return template.replace(PLACEHOLDER, payload_script(payload))


def render_inline(payload: dict[str, Any], *, web_dir: Path | None = None) -> str:
    """The same page with `app.css`, `room.js` and `app.js` inlined and the font embedded.

    Needed because a Streamlit component cannot fetch sibling files from the Python package: there
    is no URL they are served at. Inlining is the honest way to get the identical page into one
    string, rather than copying the files into Streamlit's static directory and hoping the two
    copies stay the same.
    """
    directory = web_dir or WEB_DIR
    html = render(payload, web_dir=directory)
    css = (directory / "app.css").read_text(encoding="utf-8")

    font = (directory / "fonts" / "hanken.woff2").read_bytes()
    import base64

    encoded = base64.b64encode(font).decode("ascii")
    css = css.replace(
        'src:url(fonts/hanken.woff2) format("woff2")',
        f'src:url(data:font/woff2;base64,{encoded}) format("woff2")',
    )

    html = html.replace('<link rel="stylesheet" href="app.css">', f"<style>{css}</style>")
    for name in ("room.js", "app.js"):
        source = (directory / name).read_text(encoding="utf-8")
        html = html.replace(
            f'<script src="{name}"></script>', f"<script>\n{source}\n</script>"
        )
    return html
