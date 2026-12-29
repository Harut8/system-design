"""The behaviours chapters 32 and 33 claim, as assertions against a real socket."""

import http.client
import json
import threading
import time

import pytest

from runlog import Run, RunStore, produce
from server import make_server

WORDS = [("text.delta", {"text": f"w{i}"}) for i in range(10)]


@pytest.fixture
def serve():
    servers = []

    def start(script=WORDS, delay=0.005, heartbeat=5.0):
        server = make_server(RunStore(lambda: script, delay), port=0, heartbeat=heartbeat)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        servers.append(server)
        return server.server_address[1]

    yield start
    for server in servers:
        server.shutdown()
        server.server_close()


def call(port, method, path, sid="alice", **headers):
    conn = http.client.HTTPConnection("127.0.0.1", port, timeout=5)
    conn.request(method, path, headers={"Cookie": f"sid={sid}"} | headers)
    res = conn.getresponse()
    return res, res.read().decode()


def new_run(port, sid="alice"):
    return json.loads(call(port, "POST", "/runs", sid)[1])["id"]


def parse(body):
    out = []
    for block in body.split("\n\n"):
        fields = dict(line.split(": ", 1) for line in block.splitlines() if not line.startswith(":"))
        if "data" in fields:
            out.append((int(fields["id"]), json.loads(fields["data"])))
    return out


def test_resume_after_drops_delivers_every_event_exactly_once(serve):
    port = serve()
    run, seen, connections = new_run(port), [], 0
    while not seen or seen[-1][1]["type"] != "run.finished":
        cursor = {"Last-Event-ID": str(seen[-1][0])} if seen else {}
        seen += parse(call(port, "GET", f"/runs/{run}/events?drop_after=3", **cursor)[1])
        connections += 1
    assert [seq for seq, _ in seen] == list(range(1, 13))  # started + 10 words + finished
    assert connections == 4


def test_run_finishes_with_nobody_connected():
    store = RunStore(lambda: WORDS, delay=0.001)
    run = store.start("alice")
    deadline = time.monotonic() + 3
    while not run.done and time.monotonic() < deadline:
        time.sleep(0.005)
    assert run.read_after(0, 0)[-1].type == "run.finished"


def test_cancel_stops_the_producer_and_is_idempotent(serve):
    port = serve(script=WORDS * 100, delay=0.02)
    run = new_run(port)
    assert [call(port, "POST", f"/runs/{run}/cancel")[0].status for _ in range(2)] == [202, 202]
    events = parse(call(port, "GET", f"/runs/{run}/events")[1])
    assert events[-1][1]["type"] == "run.cancelled"
    assert len(events) < 100


def test_another_session_cannot_read_or_cancel(serve):
    port = serve()
    run = new_run(port)
    assert call(port, "GET", f"/runs/{run}/events", sid="mallory")[0].status == 404
    assert call(port, "POST", f"/runs/{run}/cancel", sid="mallory")[0].status == 404


def test_cross_origin_post_is_refused(serve):
    assert call(serve(), "POST", "/runs", Origin="https://evil.example")[0].status == 403


def test_heartbeat_fills_silence_and_buffering_is_disabled(serve):
    port = serve(script=WORDS[:1], delay=0.2, heartbeat=0.03)
    res, body = call(port, "GET", f"/runs/{new_run(port)}/events")
    assert ": keep-alive" in body
    assert res.headers["X-Accel-Buffering"] == "no"


def test_failure_still_ends_the_stream_without_leaking_details():
    def broken():
        yield "text.delta", {"text": "hi"}
        raise RuntimeError("secret connection string")

    run = Run("alice")
    produce(run, broken(), delay=0)
    last = run.read_after(0, 0)[-1]
    assert last.type == "run.error"
    assert "secret" not in str(last.data)


def test_bad_cursor_is_a_400(serve):
    port = serve()
    assert call(port, "GET", f"/runs/{new_run(port)}/events", **{"Last-Event-ID": "x"})[0].status == 400
