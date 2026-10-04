"""Threaded HTTP server serving the REST API and offline-ready static UI."""

from __future__ import annotations

import importlib.resources
import mimetypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

from msp_command_center.api import handle_api_request
from msp_command_center.runner import ToolRunner
from msp_command_center.store import Store


STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}


class MSPCommandCenterServer(ThreadingHTTPServer):
    """ThreadingHTTPServer bound to a Store and ToolRunner."""

    daemon_threads = True
    allow_reuse_address = True

    def __init__(
        self,
        server_address: tuple[str, int],
        store: Store,
        runner: ToolRunner,
        *,
        quiet: bool = False,
    ) -> None:
        self.store = store
        self.runner = runner
        self.quiet = quiet
        super().__init__(server_address, MSPRequestHandler)

    def server_close(self) -> None:
        super().server_close()
        self.runner.shutdown(wait=True)
        self.store.close()


class MSPRequestHandler(BaseHTTPRequestHandler):
    """HTTP request handler for static assets and /api/* routes."""

    server: MSPCommandCenterServer

    def log_message(self, format: str, *args: Any) -> None:
        if not self.server.quiet:
            super().log_message(format, *args)

    def _read_body(self) -> bytes:
        length_header = self.headers.get("Content-Length")
        if not length_header:
            return b""
        try:
            length = int(length_header)
        except ValueError:
            return b""
        return self.rfile.read(max(0, length))

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.send_header(
            "Content-Security-Policy",
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data:; object-src 'none'; base-uri 'self'; frame-ancestors 'none'",
        )
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        if extra_headers:
            for key, value in extra_headers.items():
                self.send_header(key, value)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _handle_any(self) -> None:
        parsed_path = urlparse(self.path).path
        if parsed_path.startswith("/api/"):
            resp = handle_api_request(
                method=self.command,
                raw_path=self.path,
                body_bytes=self._read_body(),
                store=self.server.store,
                runner=self.server.runner,
            )
            self._send_bytes(resp.status, resp.body, resp.content_type, resp.headers)
            return

        if self.command not in {"GET", "HEAD"}:
            self._send_bytes(405, b'{"error":"Method not allowed"}', "application/json; charset=utf-8")
            return

        target = STATIC_FILES.get(parsed_path)
        if not target:
            # SPA fallback to index.html for unknown non-asset paths
            if "." not in Path(parsed_path).name:
                target = STATIC_FILES["/"]
            else:
                self._send_bytes(404, b"Not Found", "text/plain; charset=utf-8")
                return

        filename, content_type = target
        try:
            static_root = importlib.resources.files("msp_command_center").joinpath("static")
            data = static_root.joinpath(filename).read_bytes()
        except FileNotFoundError:
            self._send_bytes(404, b"Static asset missing", "text/plain; charset=utf-8")
            return

        guessed, _ = mimetypes.guess_type(filename)
        self._send_bytes(200, data, content_type or guessed or "application/octet-stream")

    def do_GET(self) -> None:
        self._handle_any()

    def do_HEAD(self) -> None:
        self._handle_any()

    def do_POST(self) -> None:
        self._handle_any()

    def do_PATCH(self) -> None:
        self._handle_any()

    def do_DELETE(self) -> None:
        self._handle_any()


def create_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    db_path: str | Path = "msp.db",
    quiet: bool = False,
    simulated_delay: float = 0.05,
) -> MSPCommandCenterServer:
    """Instantiate Store, ToolRunner, and MSPCommandCenterServer."""
    store = Store(db_path)
    runner = ToolRunner(store, simulated_delay=simulated_delay)
    return MSPCommandCenterServer((host, port), store, runner, quiet=quiet)


def run_server(
    *,
    host: str = "127.0.0.1",
    port: int = 8080,
    db_path: str | Path = "msp.db",
    quiet: bool = False,
) -> None:
    """Start the HTTP server and block until interrupted."""
    server = create_server(host=host, port=port, db_path=db_path, quiet=quiet)
    actual_host, actual_port = server.server_address[:2]
    print(f"MSP Command Center listening on http://{actual_host}:{actual_port} (db: {db_path})")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down MSP Command Center...")
    finally:
        server.server_close()
