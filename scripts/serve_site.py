"""Serve the website on this computer only: http://localhost:3004"""

from __future__ import annotations

import functools
import http.server
from pathlib import Path

PORT = 3004
SITE = Path(__file__).resolve().parent.parent / "site"


class Handler(http.server.SimpleHTTPRequestHandler):
    def end_headers(self) -> None:
        # Use the same security headers as the real host, so problems show up here first.
        for line in (SITE / "_headers").read_text("utf-8").splitlines():
            if line.startswith("  "):
                name, _, value = line.strip().partition(": ")
                self.send_header(name, value)
        self.send_header("Cache-Control", "no-store")
        super().end_headers()


class Server(http.server.ThreadingHTTPServer):
    request_queue_size = 128  # A page asks for many icons at once; the default of 5 refuses some.


if __name__ == "__main__":
    handler = functools.partial(Handler, directory=str(SITE))
    with Server(("127.0.0.1", PORT), handler) as server:
        print(f"http://localhost:{PORT}")
        server.serve_forever()
