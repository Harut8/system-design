# Lab: resumable streaming and safe generative UI (`../../32-streaming-transports-and-realtime-connections.md`, `../../33-agent-user-interfaces-and-generative-ui.md`)

A pretend agent streams text and a small UI to a real browser. You can cut the connection every few
events, watch it resume without losing or repeating anything, and press Stop.

**Status: rung 2 — implemented.** Stdlib only (Python 3.10+), no API key; 8 tests pass.

```bash
python server.py     # then open http://127.0.0.1:8032
```

```bash
pytest -v
```

| File | What it shows |
|---|---|
| `runlog.py` | The run belongs to the log, not to the connection: numbered events, replay after a cursor, cancel as a separate action |
| `server.py` | SSE with `Last-Event-ID`, heartbeat, proxy-buffering header, per-session access to runs, Origin check, CSP. `?drop_after=N` cuts the stream on purpose |
| `index.html` | `EventSource` client: text added once per frame and always as text, a fixed catalog of components, https-only links |
| `test_streaming.py` | Resume without gaps or repeats, disconnect versus cancel, access control, as assertions |

The script contains three hostile items: an `<img onerror>` tag, a `javascript:` link and an unknown
`Script` component. A correct client shows the first as text, the second without a link, and drops the third.

What this deliberately is not: production storage. The log lives in memory in one process. Exercise 32.4 in
[`../../LABS.md`](../../LABS.md) moves it to Redis Streams.
