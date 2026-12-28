"""The FALLBACK host, and the measuring rig (05b §3, DEC-103). $0, stdlib only, no Streamlit.

**Streamlit is the host** (DEC-103). This is not a second one. It exists for three jobs:

* **05b §3's fallback.** "If the static route fails on Rehman's laptop, use the small Python web
  server already written (`serve.py`) and say so in the HANDOFF."
* **Measuring.** Frames per second has to be read on the page itself, not on the page inside a
  host, or the number measures the host.
* **Widths.** `/shot?w=390` puts the page in a same-origin iframe of exactly that size, which is
  the only faithful way to see it at a width a maximised window cannot take.

Since DEC-103 it serves `static/` **as files, exactly as Streamlit does** — including `runs.json`,
which `app.py` writes — so the bytes a browser gets here are the bytes it gets there. Nothing is
substituted and there is no template any more: that is what makes a measurement on one say
something about the other.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver

from agentdoctor.dashboard import data as data_mod
from agentdoctor.logging_setup import get_logger

log = get_logger("dashboard.serve")

DEFAULT_PORT = 8765


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves `static/`, plus the width harness at `/shot`."""

    #: 05b §9's widths, with §10's "compared with the prototype" pair first.
    SHOT_WIDTHS = (1440, 390, 1366, 1920, 1080, 768)

    def do_GET(self) -> None:  # noqa: N802 - the stdlib's name
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path in ("", "/"):
            self.send_response(302)
            self.send_header("Location", "/index.html")
            self.end_headers()
            return
        if path == "/shot":
            self._shot()
            return
        super().do_GET()

    def end_headers(self) -> None:
        # The page must not reach anything off this server. `'self'` covers app.css, app.js,
        # room.js, the font and the three JSON files, all served from here; `default-src 'none'`
        # means nothing else — no remote script, no remote font, no fetch anywhere else. A page
        # that silently reached the network would make a frame-rate measurement meaningless and
        # would be the first step towards a run's text leaving this laptop.
        #
        # `frame-src 'self'` is for `/shot` alone: a maximised Chrome window cannot be resized to
        # 1440 or 390, and a same-origin iframe of that size makes the page's own media queries
        # evaluate at that width.
        self.send_header(
            "Content-Security-Policy",
            "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' "
            "'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; "
            "connect-src 'self'; frame-src 'self'; base-uri 'none'; form-action 'none'",
        )
        super().end_headers()

    def _shot(self) -> None:
        from urllib.parse import parse_qs, urlsplit

        query = parse_qs(urlsplit(self.path).query)
        width = int(query.get("w", ["1440"])[0])
        height = int(query.get("h", ["900" if width > 900 else "844"])[0])
        page = query.get("page", ["diagnosis"])[0]
        links = " · ".join(f'<a href="/shot?w={w}&page={page}">{w}px</a>' for w in self.SHOT_WIDTHS)
        pages = " · ".join(
            f'<a href="/shot?w={width}&page={p}">{p}</a>' for p in ("diagnosis", "room")
        )
        body = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<title>AgentDoctor at {width}px</title><style>"
            "html,body{margin:0;background:#070506;color:#b0a2a8;"
            "font:350 14px/1.5 system-ui,sans-serif}"
            "p{margin:0;padding:8px 12px}a{color:#a9cfa4;margin-right:4px}"
            "iframe{border:0;display:block;background:#100b0e}"
            "</style></head><body>"
            f"<p>{width} x {height} &middot; {links} &middot; {pages}</p>"
            f"<iframe src='/index.html#{page}' width='{width}' height='{height}' "
            f"title='AgentDoctor at {width} pixels'></iframe>"
            "</body></html>"
        ).encode()
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, fmt: str, *args: object) -> None:
        log.debug("%s - %s", self.address_string(), fmt % args)


def serve(port: int = DEFAULT_PORT, *, set_name: str = data_mod.DEFAULT_SET) -> None:
    # Write the same files Streamlit's host writes, so the two serve identical bytes.
    meta = data_mod.write_static_data(set_name=set_name)
    bound = functools.partial(Handler, directory=str(data_mod.STATIC_DIR))

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), bound) as httpd:
        print(f"AgentDoctor dashboard (FALLBACK host, 05b s3): http://127.0.0.1:{port}/")
        print(
            f"  set {meta['set']}, {meta['n_runs']} runs, "
            f"{meta['n_with_router']} with a router value. Ctrl+C to stop."
        )
        print(f"  frames per second: http://127.0.0.1:{port}/index.html?fps=1#room")
        print(f"  at a fixed width : http://127.0.0.1:{port}/shot?w=390&page=diagnosis")
        httpd.serve_forever()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Serve the AgentDoctor dashboard locally ($0).")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--set", dest="set_name", default=data_mod.DEFAULT_SET)
    args = parser.parse_args(argv)
    try:
        serve(args.port, set_name=args.set_name)
    except KeyboardInterrupt:
        print("\nstopped")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
