"""A plain local web server for the dashboard (DEC-102). $0, stdlib only, no Streamlit.

05b §3's fallback — "a small Python web server using the same files" — needs Rehman's OK and is
**not** being adopted as the host. This exists for two jobs the Streamlit host cannot do:

* **Measuring.** Frames per second and the 1440/390 px screenshots have to be taken on the page
  itself, not on the page inside a host's chrome, or the number measures the host.
* **Opening the files at all.** 05b says to open the prototype "through a local web server"
  because `file://` blocks the font and the module-ish script loading in some browsers.

It serves `web/` as-is and substitutes the payload into `index.html` on the way out, so the bytes a
browser gets are the same ones `page.render` produces.
"""

from __future__ import annotations

import argparse
import functools
import http.server
import socketserver

from agentdoctor.dashboard import data as data_mod
from agentdoctor.dashboard import page as page_mod
from agentdoctor.logging_setup import get_logger

log = get_logger("dashboard.serve")

DEFAULT_PORT = 8765


class Handler(http.server.SimpleHTTPRequestHandler):
    """Serves `web/`, with `index.html` rendered rather than read."""

    payload: dict = {}

    def do_GET(self) -> None:  # noqa: N802 - the stdlib's name
        # The query string is split off before matching. Without that, `/?v=3` — which is what a
        # cache-busting reload sends — falls through to the static handler and serves the template
        # with its `__AGENTDOCTOR_DATA__` placeholder still in it. The page then says "No runs were
        # loaded from the database", which is true of what it was sent and misleading about why.
        path = self.path.split("?", 1)[0].split("#", 1)[0]
        if path in ("/", "/index.html"):
            body = page_mod.render(self.payload).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            # The page must not be able to reach anything off this server. `'self'` covers
            # app.css, app.js, room.js and the font, which are served from here; `default-src
            # 'none'` means nothing else - no remote script, no remote font, no `fetch` to
            # anywhere. A page that silently reached the network would make a frame-rate
            # measurement meaningless and would be the first step towards a run's text leaving
            # this laptop.
            self.send_header(
                "Content-Security-Policy",
                # `frame-src 'self'` is here for one reason: 05b §10 asks for screenshots at
                # 1440 and 390 px, and a maximised Chrome window cannot be resized to either.
                # Putting the page in a same-origin iframe of exactly those sizes makes its own
                # media queries evaluate at that width, which is the only faithful way to take
                # them. It permits framing by this server and nothing else.
                "default-src 'none'; style-src 'self' 'unsafe-inline'; script-src 'self' "
                "'unsafe-inline'; font-src 'self' data:; img-src 'self' data:; "
                "frame-src 'self'; connect-src 'none'; base-uri 'none'; form-action 'none'",
            )
            self.end_headers()
            self.wfile.write(body)
            return
        if path == "/shot":
            self._shot()
            return
        super().do_GET()

    #: 05b §9's widths, and §10's "compared with the prototype" pair first.
    SHOT_WIDTHS = (1440, 390, 1920, 1080, 768)

    def _shot(self) -> None:
        """A screenshot harness: the real page in a same-origin iframe of an exact size.

        **Why this exists.** 05b §10 says a page is done when its screenshots at 1440 and 390 px
        have been compared with the prototype. A maximised Chrome window cannot be resized to
        either, and scaling a 1536 px screenshot down to 1440 would show the 1536 px *layout* at a
        smaller size — a different thing, and the one that would hide a responsive bug. A page
        inside an iframe evaluates its own media queries against the **iframe's** width, so this
        is the faithful way to see the page at a width the window cannot take.

        `/shot?w=390` renders one width; `/shot` lists them.
        """
        from urllib.parse import parse_qs, urlsplit

        query = parse_qs(urlsplit(self.path).query)
        width = int(query.get("w", ["1440"])[0])
        height = int(query.get("h", ["900" if width > 500 else "844"])[0])
        page = query.get("page", ["diagnosis"])[0]
        links = " · ".join(
            f'<a href="/shot?w={w}&page={page}">{w}px</a>' for w in self.SHOT_WIDTHS
        )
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
            f"<iframe src='/#{page}' width='{width}' height='{height}' "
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
    payload = data_mod.page_payload(set_name=set_name)
    # Class attribute rather than an instance one: `SimpleHTTPRequestHandler` is constructed per
    # request by the server, so there is no instance to hand it to.
    Handler.payload = payload
    bound = functools.partial(Handler, directory=str(data_mod.WEB_DIR))

    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", port), bound) as httpd:
        print(f"AgentDoctor dashboard: http://127.0.0.1:{port}/")
        print(
            f"  set {payload['set']}, {payload['n_runs']} runs, "
            f"{payload['n_with_router']} with a router value. Ctrl+C to stop."
        )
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
