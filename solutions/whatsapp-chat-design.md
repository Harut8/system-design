# Chat and Messaging (WhatsApp): Design Document

An interview-length design for the [chat task](../tasks/whatsapp-chat.md). The pattern under
test is **real-time delivery to clients**: long-lived connections, routing to the right
connection, and delivery guarantees across flaky mobile networks.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Concurrent connections | 200M | Connection gateways are their own tier. At a conservative 500K connections per tuned server, that is ~400 gateway servers per peak, plus headroom. |
| Messages | 20B/day ≈ 230K/s average, ~700K/s peak | The message store must take ~2M writes/s at peak: each send is a message insert plus a `send_dedup` entry, and receipts and cursor updates come on top. A wide-column store partitioned by conversation fits. |
| Fan-out | Average group ~10 members, max 1,000 | Delivery work is several times the send rate. |
| Message size | ~1 KB ciphertext + metadata per copy | A 1:1 message is stored once per recipient device plus the sender's other devices (up to 7 copies with 4 devices each), so several KB; a group message is one sender-key copy. Tens of TB/day if kept forever; keep undelivered messages only, for at most 30 days (see §5.4). |

Two properties to state up front: **at-least-once delivery with client-side dedup**, and **one
order per conversation**.

---

## 2. Transport and API

### Choosing the transport

| Option | Direction | Good for | Problems here |
|---|---|---|---|
| Short polling | Client asks every N seconds | Simple dashboards | Wasteful, slow, drains batteries |
| Long polling | Server holds the request until there is data | Fallback when nothing else works | A new request after every message; awkward for high message rates |
| Server-Sent Events | Server → client only, over HTTP | Feeds, live comments, seat maps, token streaming | Client → server needs separate requests; fine for many apps, not ideal for chat |
| **WebSocket** | Both ways on one TCP connection | Chat, games, collaborative editing | Stateful servers; needs explicit heartbeats and reconnect logic |
| MQTT over TCP/WebSocket | Both ways, small binary frames | Mobile chat on weak networks | Another protocol to run |

**Choice: WebSocket** (or a custom binary protocol over TCP/TLS for the mobile apps). Chat sends
and receives at high rates in both directions, and one connection per device keeps the battery
and data cost low.

### Frames on the connection

```text
client → server
  SEND   {client_msg_id, conversation_id, devices_version, ciphertext_per_device[], media_ref?}
  ACK    {conversation_id, up_to_seq}               "I have stored everything up to seq, with no gaps"
  READ   {conversation_id, up_to_seq}
  SYNC   {cursors: {conversation_id: last_seq}}     on reconnect
  PING
server → client
  SENT   {client_msg_id, conversation_id, seq}      the server has durably stored it
  MSG    {conversation_id, seq, sender, client_msg_id, ciphertext, sent_at}
  RECEIPT{conversation_id, user, delivered_up_to, read_up_to}
  ERROR  {client_msg_id, code}                      stale device list or membership; store busy, retry
  GOAWAY {retry_after}                              reconnect elsewhere (draining, admission limits)
  PONG
```

HTTP for everything else: `POST /media/uploads` (returns a presigned URL), `GET /conversations`,
key management endpoints.

---

## 3. Data model

```text
conversations        (conversation_id PK, type, created_at)
members              (conversation_id, user_id, role, joined_seq, left_seq?)  PK (conversation_id, user_id)
messages             PARTITION (conversation_id, bucket) CLUSTER seq DESC
                     {seq, sender_id, client_msg_id, sent_at, payload_by_device(map<device_id, blob>), media_ref}
send_dedup           (conversation_id, client_msg_id) → seq, TTL ~7 days                 read and written by the sequencer
device_cursors       (user_id, device_id, conversation_id) → delivered_seq, read_seq
user_conversations   (user_id) → list of conversation_id ordered by last activity     the chat list
user_devices         (user_id) → device_ids, list_version        bumped on link or unlink; checked against SEND's devices_version
sessions (Redis)     device_id → {gateway_id, conn_id}, TTL ~10 min, refreshed in batches by the gateway
last_seen            (user_id) → timestamp, written on disconnect
```

- `bucket` bounds partition size (for example one bucket per 100K messages or per month).
- `client_msg_id` (UUID generated on the phone) is how retries are deduplicated. The `messages`
  key cannot find it, so `send_dedup` maps it to the assigned `seq`.
- `payload_by_device` holds one ciphertext per recipient device for one-to-one chats because of
  end-to-end encryption (see §5.4). Groups of any size use a sender key, so the payload is
  encrypted once.

---

## 4. High-level design

```text
 Phone ══WebSocket══▶ ┌──────────────┐   SEND    ┌─────────────────┐  write   ┌───────────────┐
                      │ Chat gateway │──────────▶│ Message service │─────────▶│ Message store │
 Phone ◀═════════════ │ (stateful,   │           │ (per-conversation│         │ (wide-column) │
                      │ 500K conns)  │◀──────────│  sequencer)      │         └───────────────┘
                      └──────┬───────┘  deliver  └────────┬────────┘
                             │ register device→gateway    │ look up recipients' gateways
                             ▼                            ▼
                      ┌──────────────┐            ┌────────────────┐     offline    ┌──────────┐
                      │ Session      │◀───────────│ Delivery router│──────────────▶│ Push svc │→ APNs/FCM
                      │ registry     │            └────────────────┘                └──────────┘
                      │ (Redis)      │
                      └──────────────┘
  Media: phone ──presigned PUT──▶ object storage ──▶ CDN ; message carries only the media reference + key
```

Gateways keep connections and nothing else. Everything durable lives behind them, so a gateway
can die without losing data.

---

## 5. Deep dives

### 5.1 Holding 200M connections

- **Per server:** tune file descriptor limits, small per-connection buffers, an event loop
  runtime (Erlang/BEAM, Go, Netty, Rust). Memory per idle connection is the budget: at ~20 KB,
  500K connections need ~10 GB.
- **Heartbeats:** the client pings every ~30 s (mobile networks silently drop idle connections
  behind NAT). The server closes connections that miss two heartbeats and deletes the session entry.
- **Registry writes:** refreshing Redis on every heartbeat would be 200M / 30 s ≈ 6.7M writes/s.
  Instead the gateway answers pings locally and refreshes its entries in batches every few
  minutes (TTL ~10 min). Deletes and refreshes are conditional: they touch the entry only if it
  still names this gateway and connection, so a late delete or refresh from an old gateway (a
  half-dead connection not yet timed out) cannot erase or take back the entry a new gateway wrote
  after a reconnect.
- **Load balancing:** an L4 load balancer spreads new connections by least-connections. Because
  connections last hours, balancing happens only at connect time, so deploys and new servers need
  deliberate **draining**: a gateway being replaced sends a "reconnect elsewhere" frame to small
  batches of clients over minutes, not all at once.

### 5.2 Routing a message to the recipient's gateway

Three options:

| Option | How | Trade-off |
|---|---|---|
| **Session registry** (chosen) | Gateways write `device → gateway` to Redis on connect. The delivery router looks it up and sends directly to that gateway over RPC. | One lookup per recipient device; registry must be fast and partitioned. Stale entries expire by TTL. |
| Pub/sub per user | Gateways subscribe to a channel per connected user; senders publish to it | Simple, but hundreds of millions of channels and subscription churn on every reconnect |
| Consistent hashing of users to gateways | A user always connects to "their" gateway | No lookup, but rebalancing on gateway changes moves many users at once |

With the registry, a delivery is: store → look up each recipient device → send `MSG` to its
gateway → if no session, mark for push notification.

### 5.3 Ordering, delivery guarantees, dedup

- **Ordering:** each conversation has one sequencer at a time. The message service owns
  conversations by hashing `conversation_id` to a partition (for example a Kafka partition or a
  shard of the service with a lease). Within that partition, it assigns `seq = last_seq + 1` and
  writes messages in seq order (batched), retrying a failed write instead of skipping its seq, so
  an epoch has no holes. Every device sorts by `seq`, so all devices show the same order.
- **Fencing:** a lease alone can leave two sequencers live during a handover. The lease carries
  an `epoch` (fencing token), bumped on every sequencer or region failover. The epoch sits in the
  high bits of seq, and the new owner starts at `(epoch << 40) + 1`, past any number an older owner
  could have issued (even one never replicated). So plain seq never repeats and only grows, which
  ACKs, SYNC cursors, `delivered_seq`, `joined_seq` and receipts rely on. The store accepts a
  message only as a conditional insert: `(conversation_id, seq)` must be absent and the epoch not
  older than the conversation's current one. A paused old sequencer's writes are rejected.
- **Send path is idempotent:** the phone sends `client_msg_id`. The sequencer checks `send_dedup`;
  on a retry after a timeout it returns the same `seq` instead of assigning a new one. It writes
  the dedup entry only after the message insert succeeds, so a fenced or failed insert never
  leaves an entry pointing at a seq that does not exist; a crash between the two can at worst
  store the message twice, which receivers drop (below). The sender's single grey tick means
  "durably stored".
- **At-least-once delivery:** the gateway pushes `MSG`; the device `ACK`s only the highest seq
  below which it has everything. Live pushes and `SYNC` pages can arrive out of order, so on a gap
  the device asks for the missing range instead of acknowledging past it. The server advances
  `device_cursors.delivered_seq`; anything above the cursor is re-sent on reconnect. The device
  drops duplicates by `seq`, and by `(sender, client_msg_id)` for a message stored twice, keeping
  the lower seq so every device places it the same way. The jump to a new epoch (the high bits
  change) looks like a gap. Range reads go to a quorum, the old epoch is fenced and an epoch has
  no holes, so a range answer is final: a seq it omits holds nothing for this device, and an empty
  answer closes the gap.
- **Offline sync:** on reconnect the device sends its cursors; the server streams the gap in pages
  (newest conversations first). Three weeks offline means a paginated catch-up, never a single burst.
- **Receipts** are just more small messages, aggregated: "delivered up to seq N" instead of one
  receipt per message.

### 5.4 Groups, multi-device and end-to-end encryption

- **Small groups (up to ~1,000):** fan-out on write. The message is stored once in the conversation
  partition; delivery fans out to each member's devices. Members not online get it through sync.
- **End-to-end encryption:** each device has its own key pair. For one-to-one chats the sender
  encrypts the message once per recipient device (and for its own other devices). For groups of
  any size (as WhatsApp does), a **sender key** shared with members through pairwise channels lets
  the sender encrypt once, and the server distributes one ciphertext. Rotating the sender key
  when someone leaves is what keeps a removed member from reading new messages.
- **Membership and device changes during a send:** joins and leaves go through the conversation's
  sequencer and get a seq (`joined_seq`, `left_seq`), so each message goes to exactly the members
  as of its seq. `SEND` carries the version of the device lists and membership the phone encrypted
  for; if it is stale, the sequencer answers `ERROR` without assigning a seq, and the phone fetches
  the new list, sends its sender key pairwise to new devices (or rotates it after a removal) and
  resends with the same `client_msg_id`. Otherwise a new device could not decrypt the message, and
  a removed member, who still holds the old sender key, could read it. A device that still gets a
  message it cannot decrypt asks the sender's device to re-encrypt it for that device.
- **What the server sees:** who talks to whom and when, message sizes, and group membership. It
  cannot read content. Say this out loud; it shapes retention and abuse handling.
- **Retention:** the server keeps messages until every device has acked them (plus a short buffer),
  then deletes them. A lost or unused device would block that forever, so undelivered messages are
  deleted after 30 days (WhatsApp's limit) and devices inactive that long are unlinked. History on
  a new device is transferred from an existing device, because the server cannot decrypt old
  messages for it.

### 5.5 Media

The phone encrypts the file with a random key, uploads the ciphertext straight to object storage
with a presigned URL, and sends a normal message containing the object reference and the key.
Recipients download from the CDN and decrypt locally. Gateways and the message store never carry
large payloads.

### 5.6 Presence and last seen

- **Online status** is derived from sessions and kept only in memory (the presence service, fed
  by gateway connect and disconnect events). It is never written per heartbeat. A gateway that
  crashes sends no disconnects, so the presence service also marks all of a gateway's users
  offline when that gateway stops heartbeating to it.
- **Last seen** is written once, on disconnect (after a short grace period so a flaky reconnect
  does not count).
- **Subscriptions:** a device subscribes to presence only for the chats open on its screen, and
  unsubscribes when it leaves them. No one gets presence for their whole contact list.
- **Privacy:** users choose who sees last seen and online (everyone, contacts, nobody); the
  server filters before sending.
- **Fan-out limits:** presence updates are best-effort, debounced (a few seconds) and dropped
  first under load. Groups show "typing" but not the online status of all 1,000 members.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Gateway with 500K-1M connections dies | Clients reconnect with exponential backoff and **full jitter** to other gateways; gateways cap new-connection rate and shed with "retry in N seconds" so the herd does not take down the next one. Clients `SYNC` from their cursors; nothing is lost because nothing durable lived on the gateway. |
| Session registry partition lost | Entries rebuild as gateways re-register their connections; meanwhile deliveries fall back to push notifications and sync on next open. |
| Message store slow | Sends queue in the message service with a bounded buffer; past it, gateways reply "retry" and the phone keeps the message pending (single clock icon). |
| Push provider outage | Messages still wait in the store; users get them when they open the app. |
| Region outage | Users have a home region for their conversations. Each message is replicated to a second region before `SENT` and before delivery (adds tens of ms), so no device holds a message the promoted region lacks, and promoting that region loses no acknowledged message. Messages without `SENT` stay pending on the phone and are resent; dedup by `client_msg_id` makes that safe. Promotion bumps the epoch, which sits in the high bits of seq, so every seq the new region assigns is above any a device already holds and none collides. |

---

## 7. Security and abuse

- End-to-end encryption by default; private keys never leave devices. The server hands out public
  keys, so it could substitute its own; safety-number verification, key change notifications and
  a public key transparency log let users detect that, they do not prevent it.
- Abuse without reading content: rate limits on new conversations, forwarding limits on viral
  messages (a "forwarded many times" counter travels with the message), user reports that include
  the reported messages decrypted on the reporter's device, and metadata-based spam scoring.
- Gateways authenticate devices with a handshake that proves the device holds its own static
  private key (WhatsApp uses the Noise protocol, where this is a Diffie-Hellman exchange, not a
  signature), not a bearer token. A stolen bearer token would let an attacker connect,
  read metadata and ACK (delete) messages, even without the E2EE keys.
- Metadata minimization: short retention for delivery logs. Contact discovery cannot rely on
  hashed phone numbers, because hashing every possible number is cheap; use private set
  intersection or lookup inside a secure enclave.

---

## 8. Evolution

| Phase | What to build | Signal to move on |
|---|---|---|
| MVP | WebSocket servers, Postgres messages table with per-conversation seq, Redis session map, push notifications | One Postgres cannot take the write rate |
| Growth | Wide-column message store, per-device delivery cursors, media via presigned URLs, receipts aggregation | Millions of concurrent connections, deploys start hurting |
| Scale | Dedicated gateway tier with draining, per-conversation sequencers on partitioned logs, multi-region home regions, E2EE multi-device | |

What not to build yet: server-side search (incompatible with E2EE), a custom transport protocol
before WebSocket stops being enough.

---

## 9. What changes by level

- **Mid:** chooses WebSocket with reasons, stores messages, explains online vs offline delivery.
- **Senior:** session registry routing, per-conversation ordering, idempotent sends, cursor-based
  sync, push notifications, reconnect storms.
- **Staff:** connection-tier capacity and draining, E2EE implications for retention, multi-device
  and abuse handling, multi-region home placement, and when a group stops being a chat.

---

## 10. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Transport | WebSocket | Stateless servers | Updates are one-way only (use SSE) |
| Routing | Session registry lookup | One extra hop | Very low scale, where pub/sub is simpler |
| Delivery | At-least-once + dedup by seq and `client_msg_id` | Exactly-once on the wire | Never; exactly-once is achieved at the client |
| Order | One sequencer per conversation | Throughput of one hot conversation | A broadcast channel with millions of members |
| Storage | Keep until all devices ack, at most 30 days | Server-side history | Product wants cloud history (then encrypted backups) |
