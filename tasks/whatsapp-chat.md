## System Design Task: Chat and Messaging (WhatsApp)

### Problem Statement

Design a messaging service like WhatsApp or Messenger: one-to-one and group chats, delivered in
real time to online users and stored for offline ones, with delivery and read receipts, several
devices per user, and photos or videos in messages.

The question tests **real-time delivery to clients**: holding hundreds of millions of open
connections, routing a message to whichever server holds the recipient's connection, and keeping
ordering and delivery guarantees when phones go offline mid-conversation.

---

### Functional Requirements

1. Send a text message to one user or to a group of up to 1,000 members.
2. Online recipients receive it within about a second; offline recipients receive it when they
   reconnect, and get a push notification.
3. Sent, delivered and read receipts.
4. Chat history synced across up to 4 devices per user (phone plus linked devices).
5. Attach photos, videos and files up to 100 MB.
6. Show online status and "last seen" to contacts.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Daily active users | 500M |
| Messages | ~40 per user per day, so ~20B/day |
| Concurrent connections at peak | 200M |
| Delivery latency to an online user | p99 under 1 s within a region |
| Ordering | Messages in a conversation appear in the same order on every device |
| Durability | An acknowledged message is never lost |
| Privacy | End-to-end encrypted; the server cannot read message content |

### Out of Scope

Voice and video calls, payments, channels with millions of followers, message search on the server.

---

### What You Should Deliver

1. Requirements, the numbers that matter, and the API (including the client connection protocol).
2. Data model for conversations, messages and per-device delivery state.
3. High-level architecture.
4. Deep dives:
   - Choosing the transport (WebSocket, SSE, long polling) and holding 200M connections
   - Routing a message to the server that holds the recipient's connection
   - Ordering, at-least-once delivery and deduplication
   - Group fan-out and multi-device sync with end-to-end encryption
5. Failure handling (a gateway with 1M connections dies), abuse, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/whatsapp-chat-design.md) · [Networking: WebSocket](../distributed-systems/17-networking-protocols-and-communication.md) · [Kafka and event streaming](../distributed-systems/07-kafka-and-event-streaming.md) · [Sharding](../distributed-systems/10-sharding-and-consistent-hashing.md) · [Load control](../distributed-systems/34-adaptive-load-control-and-backpressure.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A gateway holding 1M connections crashes. What happens in the next 60 seconds? *(Reconnect with jittered backoff spread across gateways, resume from the last acknowledged sequence number, connection admission limits so the herd does not topple the next gateway.)*
2. Two members of a group send at the same instant. Do all members see the same order? *(One sequencer per conversation assigns the order.)*
3. The phone was offline for three weeks and has 40,000 pending messages. *(Paginated sync from a per-device cursor, not a push of everything.)*
4. A group grows from 200 to 100,000 members. *(Store once and fan out pointers or switch to pull; this is a channel, not a chat.)*
5. How does a new linked device read old messages if the server only stores ciphertext? *(Messages are encrypted per device; history is transferred from an existing device, not decrypted by the server.)*

**Must answer (security, privacy, operations):**

- What metadata the server can still see with end-to-end encryption, and how long it keeps it
- Spam and forwarding abuse without reading content
- How you deploy a new gateway version without disconnecting 200M people at once

**Phase it (MVP → Growth → Scale):** MVP: WebSocket servers, Postgres message table, Redis user → server map. Growth: Cassandra-style message store partitioned by conversation, per-device delivery cursors, push notifications, media via object storage. Scale: millions of connections per region, multi-region with home regions, E2EE with multi-device key management.

Score yourself with the [rubric](README.md#scoring-rubric).
