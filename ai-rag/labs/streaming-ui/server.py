"""SSE server with resume, heartbeat, cancel and per-session authorization. Stdlib only.

    python server.py            # then open http://127.0.0.1:8032

Routes: POST /runs · GET /runs/{id}/events · POST /runs/{id}/cancel
`GET ...?drop_after=N` closes the socket after N events, to make reconnects visible.
"""

from __future__ import annotations

import json
import secrets
from http.cookies import SimpleCookie
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from runlog import TERMINAL, Event, RunStore

PAGE = Path(__file__).with_name("index.html")
HEARTBEAT_SECONDS = 15.0  # well under the common 60 s proxy idle timeout (chapter 32 §4)
CSP = (
    "default-src 'none'; script-src 'self' 'unsafe-inline'; style-src 'unsafe-inline'; "
    "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'"
)


def demo_script():
    """What the pretend model says, including three things a safe client must defuse."""
    text = (
        "Your order shipped on Tuesday and should arrive tomorrow. "
        "This tag is text, not markup: <img src=x onerror=\"document.title='pwned'\"> "
        "Here is the parcel, drawn from the component catalog."
    )
    for word in text.split(" "):
        yield "text.delta", {"text": word + " "}
    yield "ui.components", {
        "components": [
            {"id": "root", "component": "Card", "children": ["title", "eta", "track", "bad_link", "bad_type"]},
            {"id": "title", "component": "Heading", "text": "Parcel 7F-204"},
            {"id": "eta", "component": "Text", "path": "/eta"},
            {"id": "track", "component": "Link", "text": "Track parcel", "href": "https://example.com/7F-204"},
            {"id": "bad_link", "component": "Link", "text": "Unsafe link", "href": "javascript:document.title='pwned'"},
            {"id": "bad_type", "component": "Script", "text": "document.title='pwned'"},
        ]
    }
    yield "ui.data", {"path": "/eta", "value": "Arriving Thursday"}
    yield "ui.data", {"path": "/eta", "value": "Arriving tomorrow by 18:00"}


def frame(event: Event) -> bytes:
    body = json.dumps({"type": event.type, **event.data}, separators=(",", ":"))
    return f"id: {event.seq}\ndata: {body}\n\n".encode()


def make_server(store: RunStore, port: int = 8032, heartbeat: float = HEARTBEAT_SECONDS) -> ThreadingHTTPServer:
    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            url = urlsplit(self.path)
            parts = url.path.strip("/").split("/")
            if url.path == "/":
                self._page()
            elif len(parts) == 3 and parts[0] == "runs" and parts[2] == "events":
                self._events(parts[1], parse_qs(url.query))
            else:
                self._json(404, {"error": "not found"})

        def do_POST(self) -> None:
            session = self._session()
            origin = self.headers.get("Origin")
            if session is None:
                return self._json(401, {"error": "no session"})
            if origin and urlsplit(origin).netloc != self.headers.get("Host"):
                return self._json(403, {"error": "cross-origin request refused"})
            parts = urlsplit(self.path).path.strip("/").split("/")
            if parts == ["runs"]:
                return self._json(201, {"id": store.start(session).id})
            if len(parts) == 3 and parts[0] == "runs" and parts[2] == "cancel":
                run = store.get(parts[1], session)
                if run:
                    run.cancel()
                    return self._json(202, {"status": "cancelling"})
            self._json(404, {"error": "not found"})

        def _events(self, run_id: str, query: dict[str, list[str]]) -> None:
            run = store.get(run_id, self._session() or "")
            if run is None:  # same answer for "missing" and "not yours"
                return self._json(404, {"error": "not found"})
            try:
                seq = int(self.headers.get("Last-Event-ID") or 0)
                drop_after = int(query.get("drop_after", ["0"])[0])
            except ValueError:
                return self._json(400, {"error": "bad cursor"})

            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-store")
            self.send_header("X-Accel-Buffering", "no")
            self.end_headers()
            sent = 0
            try:
                self.wfile.write(b"retry: 300\n\n")
                while True:
                    events = run.read_after(seq, timeout=heartbeat)
                    if not events:
                        if run.done:
                            return
                        self.wfile.write(b": keep-alive\n\n")
                        continue
                    for event in events:
                        self.wfile.write(frame(event))
                        seq, sent = event.seq, sent + 1
                        if event.type in TERMINAL or sent == drop_after:
                            return
            except (BrokenPipeError, ConnectionResetError):
                return  # a reader left; the run carries on

        def _page(self) -> None:
            body = PAGE.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Security-Policy", CSP)
            self.send_header("Content-Length", str(len(body)))
            if self._session() is None:
                # Add `Secure` when serving over HTTPS.
                self.send_header("Set-Cookie", f"sid={secrets.token_urlsafe(32)}; HttpOnly; SameSite=Strict; Path=/")
            self.end_headers()
            self.wfile.write(body)

        def _session(self) -> str | None:
            morsel = SimpleCookie(self.headers.get("Cookie", "")).get("sid")
            return morsel.value if morsel and morsel.value else None

        def _json(self, status: int, payload: dict) -> None:
            body = json.dumps(payload).encode()
            self.send_response(status)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args) -> None:
            pass

    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


if __name__ == "__main__":
    server = make_server(RunStore(demo_script, delay=0.12))
    print("http://127.0.0.1:8032  (Ctrl+C to stop)")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        server.server_close()
