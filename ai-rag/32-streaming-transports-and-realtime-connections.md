# 32 — Streaming transports: SSE, WebSocket, WebRTC and runs that survive a dropped connection

> **Prerequisites:** [`07-generation-and-structured-output.md`](07-generation-and-structured-output.md)
> §10 (why we stream, and the partial-JSON problem), [`23-multi-llm-model-gateway.md`](23-multi-llm-model-gateway.md)
> §10 (streaming through a gateway, billing on disconnect). Useful:
> [`../distributed-systems/17-networking-protocols-and-communication.md`](../distributed-systems/17-networking-protocols-and-communication.md)
> §6 (the WebSocket handshake and scaling it) and
> [`../security/24-apis-graphql-and-live-connections.md`](../security/24-apis-graphql-and-live-connections.md)
> §6 (attacks on live connections).
>
> **Lab:** [`labs/streaming-ui/`](labs/streaming-ui/README.md) — an SSE server with resume,
> heartbeat, cancel and per-session authorization. Stdlib only, 8 tests, runs in your browser.
>
> **THESIS:** The transport is the easy decision: SSE for text, WebRTC for a user's microphone,
> WebSocket when both sides must talk at any time. The hard decision is **what owns the run**. If
> the model call lives inside the HTTP request, then a phone going through a tunnel destroys paid
> work, and "Stop" and "lost signal" look the same to the server. Make the run a durable event log,
> make connections disposable readers of that log, and make cancel an explicit command.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Three hops, three decisions](#1-three-hops-three-decisions)
2. [The transports compared](#2-the-transports-compared)
3. [The event contract](#3-the-event-contract)
4. [Everything between you and the browser](#4-everything-between-you-and-the-browser)
5. [Resumable runs: the log owns the run](#5-resumable-runs-the-log-owns-the-run)
6. [Stop, disconnect and steer](#6-stop-disconnect-and-steer)
7. [Backpressure and batching](#7-backpressure-and-batching)
8. [The hop to the model: WebSocket mode](#8-the-hop-to-the-model-websocket-mode)
9. [Capacity arithmetic](#9-capacity-arithmetic)
10. [Security](#10-security)
11. [What to measure](#11-what-to-measure)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A user asks your agent for a report. It runs for four minutes: it searches, calls
tools, writes. At minute two the user's phone switches from Wi-Fi to mobile data and the
connection dies. In the simplest design, the web server notices the closed socket and stops. Two
minutes of paid model work are gone, and the user sees half a sentence.

**The fix.**

1. **Split starting from watching.** `POST /runs` starts the work and returns an id.
   `GET /runs/{id}/events` watches it (§5).
2. **Write to a log, not to a socket.** The worker appends numbered events to a store. It does not
   know who is watching (§5).
3. **Reconnect with a number.** The client says "I have seen event 41". The server sends 42 onward (§5).
4. **Make Stop a command.** Closing a tab is not Stop. `POST /runs/{id}/cancel` is (§6).
5. **Send something every 15 seconds.** Proxies close quiet connections, often after 60 seconds (§4).

**Which transport?** Text to a browser: SSE. Microphone audio from a browser: WebRTC. Both sides
sending at any moment, or server-to-server audio: WebSocket.

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Run** | One execution of the agent for one request. It outlives any connection |
| **Event** | One numbered record in a run: some text, a tool call, a state change |
| **Terminal event** | The last event of a run: finished, cancelled or failed |
| **Cursor** | The number of the last event a client has seen |
| **SSE** | Server-Sent Events: a normal HTTP response that stays open and sends text frames |
| **WebSocket** | A two-way message channel that starts life as an HTTP request |
| **WebRTC** | The browser's system for live audio and video, normally over UDP |
| **WebTransport** | Streams and datagrams over HTTP/3 |
| **TTFT** | Time to first token |
| **Head-of-line blocking** | One lost packet holds up everything behind it. TCP does this |

---

## 1. Three hops, three decisions

> **In plain words.** "Should we use WebSockets?" is three questions, because there are three
> connections. The answer can be different for each one.
>
> **Real-world example.** A coding assistant sends text to the browser over SSE, passes events
> between its worker and API through Redis, and keeps a WebSocket open to the model provider
> because each task makes 40 tool calls.

```
 browser ──hop A──► API ──hop B──► worker ──hop C──► model provider
          SSE            log or queue        HTTP stream or WebSocket
```

| Hop | What matters | Default |
|---|---|---|
| **A. User to API** | Bad networks, proxies you don't control, reconnects | SSE for text, WebRTC for voice |
| **B. API to worker** | The run must survive a restart of either side | A durable event log (§5) |
| **C. Worker to provider** | Overhead per tool call | HTTP streaming; WebSocket for long tool chains (§8) |

Teams get into trouble by letting hop C decide hop A: the provider's SDK gives them an iterator, so
they pipe it straight into the response. That ties the run to the socket.

---

## 2. The transports compared

> **In plain words.** SSE is a one-way radio over normal HTTP. WebSocket is a phone line. WebRTC is
> a phone line built for voice: it would rather skip a word than make you wait for it.
>
> **Real-world example.** A support chat streams answers with SSE. The same company's phone-style
> voice assistant uses WebRTC, because a retransmitted syllable that arrives late is worse than a
> missing one.

| | **SSE** | **WebSocket** | **WebRTC** | **WebTransport** |
|---|---|---|---|---|
| Direction | Server to client | Both | Both | Both |
| Runs over | HTTP, any version | TCP (HTTP upgrade) | Normally UDP | HTTP/3 (QUIC) |
| Reconnect | Built in, with a cursor | You build it | You build it | You build it |
| Late data | Waits (TCP) | Waits (TCP) | Skips it and continues | Your choice per stream |
| Payload | Text only | Text and binary | Media tracks and a data channel | Bytes |
| Backpressure in the browser | Yes, if you read it with `fetch` streams | **None** in the `WebSocket` API | Media adapts its bitrate | Yes, through Streams |
| Infrastructure | Works with what you have | Upgrade support, connection draining | Signalling, NAT traversal, media servers | An HTTP/3 server that supports it |
| Browser support | Everywhere | Everywhere | Everywhere | Chrome 97, Firefox 114, Safari 26.4 |
| **Use it for** | **Text, tool progress, UI events** | **Collaborative editing, server-side audio** | **A user's microphone or camera** | Many independent streams; only once you've measured a need |

Three details the table hides:

- **The browser's `WebSocket` object has no backpressure.** MDN states it directly: if messages
  arrive faster than the page handles them, the page fills memory, burns CPU, or both.
  `WebSocketStream` fixes this, but it is non-standard and Chromium-only today.
- **SSE over HTTP/1.1 allows 6 connections per browser per domain**, across all tabs. A user with
  seven chats open gets a seventh that hangs. HTTP/2 raises the default to 100 streams. Serve SSE
  over HTTP/2.
- **`EventSource` can only send GET requests, with no custom headers.** That suits the split in §5:
  POST to start, GET to watch, a cookie to authenticate. If you must send a bearer token, use
  `fetch` and parse the stream yourself; you then have to write the reconnect logic too.

> **The decision rule.** Start with SSE. Move to WebSocket when the *client* must send many
> messages during a run, not just "stop" or "approve", which are ordinary POSTs. Move to WebRTC when a
> human is speaking ([`34`](34-realtime-voice-agents.md)).

**Tradeoff.** SSE plus POST means client messages travel separately from the stream, so they can
reach a different server. With the run in a shared log, that doesn't matter. With the run in one
server's memory, it does, and people then reach for WebSocket to solve a state problem.

---

## 3. The event contract

> **In plain words.** Don't stream raw text. Stream small labelled records, each with a number, and
> always send a clear "the end".
>
> **Real-world example.** A server crashes mid-answer. The client's text stops at "The refund is".
> Without an end marker the UI shows that as the finished answer.

```
id: 42
data: {"type":"text.delta","text":"Your order "}

: keep-alive

id: 43
data: {"type":"run.finished"}
```

Rules worth enforcing in tests:

1. **Every event has a type and a sequence number.** The number is the cursor.
2. **Exactly one terminal event, always last.** Finished, cancelled or failed.
3. **A stream that ends without a terminal event was cut off.** Show "connection lost", never "done".
4. **HTTP 200 means the stream opened, nothing more.** The status is sent before the work happens,
   so failures arrive as events. Claude's API does this too: under load an `error` event of type
   `overloaded_error` can arrive in the middle of a stream that began with 200.
5. **Clients ignore types they don't know.** Otherwise adding an event type breaks old apps.

You don't have to invent the vocabulary. AG-UI 1.0 defines 31 event types and rules very close to
these ([`33`](33-agent-user-interfaces-and-generative-ui.md) §3). The AI SDK has its own SSE-based
protocol with `text-delta`, `tool-input-delta`, `tool-approval-request`, `finish` and `abort` parts.

**Tool arguments stream as broken JSON.** The provider sends fragments of a JSON string. Collect
them and parse when the block closes. Never run a tool on partial arguments. With Claude's
fine-grained tool streaming (`eager_input_streaming`), the API skips its own buffering and
validation, so even the final string can be invalid if the token limit cuts it off.

---

## 4. Everything between you and the browser

> **In plain words.** Your stream passes through proxies and load balancers built for short
> responses. Some hold your data until the response is complete. Others hang up when it goes quiet.
>
> **Real-world example.** Streaming works on a laptop. In production the user sees nothing for 20
> seconds and then the whole answer at once. Nothing is broken: nginx is buffering, which is its default.

| Layer | Default | What to do |
|---|---|---|
| nginx `proxy_buffering` | **on** | Send `X-Accel-Buffering: no` on stream responses, or turn it off for that route |
| nginx `proxy_read_timeout` | **60 s** between two reads | Heartbeat well inside it |
| AWS ALB idle timeout | **60 s** (range 1–4,000) | Heartbeat, or raise it |
| Compression middleware | Often buffers to compress better | Exclude `text/event-stream`, or flush after each event |
| Serverless platforms | A maximum duration per request | Keep the run outside the request (§5) |
| Rolling deploys | Old servers are stopped | Let clients reconnect; don't wait for streams to end |

**Heartbeats.** An SSE comment line (`: keep-alive`) is ignored by the client but resets every idle
timer on the path. Every 15 seconds is a safe default. Agents need this more than chat does: one
slow tool call can be silent for minutes.

**Reconnect jitter.** When a server restarts, all its clients reconnect at once. SSE's `retry:`
field sets the delay in milliseconds. Send each client a slightly different value.

---

## 5. Resumable runs: the log owns the run

> **In plain words.** The worker writes to a notebook. Viewers read the notebook. If a viewer
> leaves, the worker keeps writing. When the viewer returns, they continue from the page they were on.
>
> **Real-world example.** A user starts a research task on a laptop, closes it, and opens the same
> chat on a phone. The phone replays the log from event 1 and then follows along live.

```
POST /runs ──► create run, enqueue ──► worker ──append──► event log (seq 1, 2, 3 …)
                                                              │
GET /runs/{id}/events  (Last-Event-ID: 41) ◄──── 42, 43 … ────┘
POST /runs/{id}/cancel ──► cancel flag ──► worker checks it between steps
```

The core of it, from the lab:

```python
def read_after(self, seq: int, timeout: float) -> list[Event]:
    """Events with a sequence number above `seq`; waits up to `timeout` for one."""
    with self._changed:
        self._changed.wait_for(lambda: len(self._events) > seq or self.done, timeout)
        return self._events[max(seq, 0):]
```

Replay and live tail are **the same query**. That matters. The common bug is doing them
separately: read history, then subscribe to live updates. Events written between the two steps are
lost. If your store forces two steps, subscribe first, then read history, then drop duplicates by
sequence number.

| Store | Good for | Watch out for |
|---|---|---|
| Redis Streams | The default. Ordered ids, blocking reads, expiry | Set a time limit; memory is not an archive |
| Postgres table plus `LISTEN/NOTIFY` | You already run Postgres; modest volume | One row per token is too many. Batch (§7) |
| A durable workflow engine | Runs lasting hours with timers and retries ([`21`](21-langgraph-deep-dive.md) §14) | Keep token text out of workflow history |
| The provider's own background mode | No infrastructure of your own | Covers one model call, not your whole agent |

**The provider option.** OpenAI's Responses API can run a response in the background while
streaming it. If the connection drops, you resume with `starting_after=<sequence_number>`. This is
the same design, hosted. The docs note that time to first token can be higher than for a normal
request.

**Not everything resumes.** Check before you assume:

- **AG-UI 1.0 over SSE has no resumption.** The spec says so: `Last-Event-ID` is not used and a
  broken stream can't be re-entered. A client may start a new run with what it kept.
- **MCP removed SSE resumption** in its 2026-07-28 revision ([`26`](26-mcp-and-agent-protocols.md) §5.4).
- **The AI SDK** supports it through `resume` and a Redis store that you set up. By default a
  resumed stream is a full replay, and the client rebuilds the message from the start.

Protocols can leave resumption out because it belongs one layer down, in your log.

**When to skip all this.** If answers take under ten seconds, a retry button is enough. Build the
log when runs are long, expensive, or have side effects.

---

## 6. Stop, disconnect and steer

> **In plain words.** The server can't tell "user pressed Stop" from "user entered a lift". Both
> close the connection. So Stop has to be its own message.
>
> **Real-world example.** A team adds resumable streams. A week later the token bill is up: the
> Stop button still only closes the connection, and now nothing else ends the run.

| The user… | The client sends | The run |
|---|---|---|
| Loses signal, refreshes, closes the tab | Nothing | **Continues** |
| Presses Stop | `POST /runs/{id}/cancel` | Ends with a cancelled event |
| Types a correction mid-run | `POST /runs/{id}/messages` | Picks it up at the next safe point |

The AI SDK documents this trap: in a resumable setup, `stop()` only closes the HTTP connection, and
you must add a separate stop endpoint.

**A correct cancel:**

1. Is idempotent. Users press it twice.
2. Names the run. A late cancel must not kill the *next* run.
3. Reaches the model call. Close a normal provider stream; for an OpenAI background response, call
   its cancel endpoint.
4. Does not cut a side effect in half. Let the current tool call finish or roll back, then stop
   ([`24`](24-tool-calling-and-enterprise-integration.md)).
5. Keeps the partial answer and marks it as stopped.
6. Bills what was generated ([`23`](23-multi-llm-model-gateway.md) §10.3).

**What about runs nobody returns to?** Continuing after a disconnect costs money. Set a limit that
matches the product: for cheap chat, cancel after a few minutes with no reader; for a research task
the user asked to run in the background, let it finish and notify them. Either way, use a budget
([`appendix L`](appendix-l-control-plane-guardrails-budgets-and-gateways.md)).

**Steering** means a new message during a run. Decide the policy, don't inherit it: queue it, inject
it before the next model call, or cancel and restart. Appendix J §5.2 covers the options.

---

## 7. Backpressure and batching

> **In plain words.** If you send faster than someone can read, the extra data piles up in your
> memory. With a log, you can simply let slow readers fall behind.
>
> **Real-world example.** One user on a slow train connection opens a very long answer. With a
> per-connection queue and no limit, that queue grows until the server runs out of memory.

With the log design, a slow reader is only a cursor that is further behind. Nothing piles up
per connection: write a batch, wait for the socket to accept it, then read the next batch. If you
use per-connection queues instead, give them a limit and drop the connection when it is reached.
The client will reconnect with its cursor.

**Batch the tokens.** One event per token is mostly packaging. A 4-byte token in the lab's format
costs about 45 bytes. Collecting text for 30–50 ms is hard to notice and cuts frames by the number
of tokens in that window. Send the *first* token immediately, so that TTFT doesn't suffer.

---

## 8. The hop to the model: WebSocket mode

> **In plain words.** An agent that makes 40 tool calls makes 40 requests, and each one repeats the
> setup. Keeping one connection open lets each step send only what is new.
>
> **Real-world example.** A coding agent reads a file, runs a test, edits, and runs it again. Each
> step adds a few hundred new tokens to a conversation of 80,000.

OpenAI's Responses API has a WebSocket mode for this. As documented (read 2026-12-29):

| Property | Value |
|---|---|
| How it works | One connection to `/v1/responses`; send new items plus `previous_response_id` |
| Claimed gain | "Up to roughly 40% faster end-to-end" for runs with 20 or more tool calls (vendor figure) |
| Parallel work | `stream_id` lanes: up to 16 responses at once, 32 named lanes per connection |
| Lifetime | 60 minutes, then reconnect |
| State | Kept in that connection's memory; works with `store=false` and zero data retention |
| Not supported | `background` |

**The cost is state.** With `store=false`, losing the connection loses the cached context, and the
next call returns `previous_response_not_found`. So your worker must still hold the full
conversation and be able to resend it. Treat the socket as a cache, not as storage.

**Use it when** a worker makes many quick tool calls. **Skip it when** a run makes one or two
calls, or when most of the time goes to generation, because there is little overhead to save.

> Several articles say this mode allows only one response at a time. That was true at launch. The
> current docs describe lanes.

---

## 9. Capacity arithmetic

> **In plain words.** Streams are cheap in CPU and expensive in time: each one holds a connection
> for as long as the run lasts.
>
> **Real-world example.** A product goes from 5-second chats to 60-second agents. Traffic is the
> same, but it needs twelve times as many open connections.

Open streams = starts per second × average duration (Little's law).

```
200 runs/s × 30 s                       = 6,000 open streams
6,000 streams × 40 tokens/s × 45 bytes  ≈ 10.8 MB/s ≈ 86 Mbit/s, one event per token
Batched every 50 ms (2 tokens, ~49 B)   ≈ 5.9 MB/s  ≈ 47 Mbit/s, and half the writes
```

- **Scale on open connections**, not CPU or requests per second.
- **Use async servers.** One thread per stream is fine for the lab and wrong at 6,000.
- **Check file descriptor limits** on servers and proxies. Each stream uses at least one, and a
  proxy uses two.
- **Plan for the reconnect storm.** If one of ten servers dies, 600 clients reconnect within
  seconds, and each reads history from the store.
- **Don't use sticky sessions to fix state.** With a shared log, any server can serve any reader.

---

## 10. Security

> **In plain words.** A run id in a URL is not a password. Check who is asking on every connection,
> including reconnects.
>
> **Real-world example.** A resume endpoint accepts any stream id. Someone reads ids from shared
> logs and watches other customers' conversations live.

- **Authorize every read, resume and cancel** against the run's owner and tenant. Answer 404 both
  for "missing" and for "not yours".
- **Never put long-lived tokens in a URL.** URLs end up in logs. Use a `Secure`, `HttpOnly`,
  `SameSite` cookie, or a single-use ticket that expires in seconds.
- **WebSockets skip the browser's cross-origin checks.** Check the `Origin` header during the
  handshake, or another site can open a socket with your user's cookies
  ([`../security/24`](../security/24-apis-graphql-and-live-connections.md) §6).
- **Recheck access during long streams.** A user removed at minute 2 should not still be reading
  at minute 40.
- **Limit open streams per user.** Holding connections open is a cheap way to exhaust you.
- **Keep provider keys on the server.** Browsers that connect directly get short-lived tokens
  ([`34`](34-realtime-voice-agents.md) §3).
- **Expire event logs.** They hold full conversations and fall under the same deletion rules as
  chat history ([`25`](25-memory-and-state-management.md)).
- **Send safe error text.** A stack trace in an error event is a data leak.

---

## 11. What to measure

| Metric | Why |
|---|---|
| TTFT measured **in the browser**, p50 and p95 | Server-side TTFT looks fine while a proxy buffers |
| Longest gap between events, per run | Finds silent tools and missing heartbeats |
| Streams that ended without a terminal event | Your real failure rate. HTTP status can't show it |
| Resume attempts, and how many succeeded | Whether §5 works outside the test suite |
| Time from cancel to stopped | A slow cancel is wasted money |
| Tokens generated with no reader connected | What your disconnect policy costs |
| Open streams per server | The scaling signal |

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Piping the provider's stream into the response | A lost connection kills paid work | The log owns the run (§5) |
| WebSocket "because it's real time" | You build reconnect, auth and draining for one-way text | SSE plus POST |
| Stop closes the connection | The run continues and keeps billing | A cancel endpoint (§6) |
| Reading history, then subscribing | Events in between are lost | One query, or subscribe first (§5) |
| No terminal event | Half an answer looks complete | Exactly one, always last (§3) |
| Sticky sessions for resume | Every deploy breaks open runs | A shared store |
| Raw 16-bit audio over a WebSocket from a phone | Late, bursty sound on real networks | WebRTC |
| Testing streaming on localhost only | Production buffers it | Test through the real proxy |

---

## 13. Interview questions

**1. SSE or WebSocket for a chat product?** SSE. Tokens flow one way, it is plain HTTP, and
reconnection with a cursor is built in. Stop and approve are ordinary POSTs. I'd choose WebSocket if
the client sent many messages during a run.

**2. A user's phone drops mid-answer. Walk me through it.** The worker is writing to a log, so it
doesn't notice. The client reconnects with its last event number, and any server reads from that
point and follows. The follow-up is the race between replay and live, which goes away when both are
one query.

**3. How does the server tell Stop from a disconnect?** It can't, from the connection alone. Stop is
an explicit, idempotent request naming the run. A disconnect changes nothing until an abandonment
limit is reached.

**4. Streaming works locally, but in production the answer arrives all at once.** Something is
buffering: usually nginx, whose `proxy_buffering` is on by default, or compression. Confirm by
comparing TTFT at the app and in the browser.

**5. Streams die after exactly 60 seconds, but only during tool calls.** An idle timeout. nginx and
ALB both default to 60 seconds. Text keeps the connection busy; a silent tool doesn't. Send heartbeats.

**6. Why not WebTransport for everything?** Text needs neither datagrams nor many streams. You'd add an
HTTP/3 server and a fallback, for no visible gain.

**7. How do you deploy without breaking 6,000 open streams?** Stop accepting new ones, tell clients to
reconnect with jitter, and close. Because runs live in workers and the log, closing a stream is
harmless. Workers drain separately.

---

## Sources

Read on 2026-12-29 unless noted:

- MDN Web Docs source (`mdn/content`): Using server-sent events (the 6-connection limit, comments, `id`,
  `retry`); WebSocket (no backpressure); WebSocketStream; WebTransport API. Browser versions from
  `mdn/browser-compat-data`: https://github.com/mdn/content
- nginx `ngx_http_proxy_module` (`proxy_buffering` on, `proxy_read_timeout` 60s): https://nginx.org/en/docs/http/ngx_http_proxy_module.html
- AWS Elastic Load Balancing API model (`idle_timeout.timeout_seconds`, 1–4000, default 60), from botocore: https://github.com/boto/botocore
- OpenAI, WebSocket mode: https://developers.openai.com/api/docs/guides/websocket-mode ; Background mode: https://developers.openai.com/api/docs/guides/background
- Claude docs, Streaming: https://platform.claude.com/docs/en/build-with-claude/streaming ; Fine-grained tool streaming: https://platform.claude.com/docs/en/agents-and-tools/tool-use/fine-grained-tool-streaming
- AI SDK 7, Chatbot resume streams and Stream protocols: https://ai-sdk.dev/docs/ai-sdk-ui/chatbot-resume-streams ; `resumable-stream`: https://github.com/vercel/resumable-stream
- AG-UI 1.0, HTTP + SSE binding ("No resumption"): https://github.com/ag-ui-protocol/ag-ui/tree/main/docs/spec/1.0

The capacity figures in §9 are arithmetic on stated assumptions, not measurements. The 15-second
heartbeat and the 30–50 ms batch are recommendations, not standards.
