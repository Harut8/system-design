## System Design Task: Video Conferencing (Zoom)

### Problem Statement

Design a video conferencing service like Zoom or Google Meet: people join a meeting from a browser
or app and see and hear each other with low delay, on networks that range from fiber to a shaky
phone connection. Meetings range from 2 people to 1,000, and webinars to 50,000 viewers.

The question tests **real-time media**, which is a different world from request/response:
UDP, NAT traversal, media servers that forward rather than mix, adapting quality per receiver, and
placing servers near people.

---

### Functional Requirements

1. Create a meeting, join by link, leave.
2. Two-way audio and video for up to 1,000 participants; screen sharing.
3. Show active speakers and a gallery; each participant chooses what to view.
4. Chat in the meeting; recording to the cloud.
5. Webinars: a few speakers, up to 50,000 viewers.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Concurrent participants | 10M at peak worldwide |
| Mouth-to-ear latency | Under 200 ms within a region, under 400 ms across continents |
| Quality | Adapts to each receiver's bandwidth; audio stays clear when video degrades |
| Join time | Under 3 s |
| Reliability | A media server failure interrupts a meeting for at most a few seconds |

### Out of Scope

Codec internals, noise suppression models, phone dial-in (mention it).

---

### What You Should Deliver

1. Requirements, numbers (bandwidth per participant, server egress), and the main protocols.
2. High-level design: signaling, NAT traversal, media servers, recording.
3. Deep dives:
   - Mesh vs MCU vs SFU, and why
   - Connecting through NAT and firewalls (ICE, STUN, TURN)
   - Adapting quality per receiver (simulcast, SVC, bandwidth estimation)
   - Global meetings: server placement and cascading
   - Webinars at 50,000 viewers
4. Failure handling, end-to-end encryption, abuse, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/video-conferencing-design.md) · [Networking: UDP, QUIC, WebSocket](../distributed-systems/17-networking-protocols-and-communication.md) · [WhatsApp chat](whatsapp-chat.md) (signaling and presence) · [YouTube](youtube.md) (streaming to large audiences)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A corporate firewall blocks all UDP. *(TURN relay over TCP/TLS on port 443; worse latency, but it connects.)*
2. One participant on 3G slows the meeting for everyone. *(SFU forwards a lower simulcast layer only to that receiver; the sender is not asked to lower quality for all.)*
3. Participants in Tokyo and New York share a meeting. *(Each connects to a nearby SFU; SFUs cascade between regions over a backbone.)*
4. The media server hosting a meeting crashes. *(Detect in 2-3 s from SFU health checks or lost media, not ICE consent timeouts; signaling assigns another SFU; clients set up a fresh connection with a new DTLS handshake, since an ICE restart cannot change servers; subscriptions rebuilt from signaling; a few seconds of freeze.)*
5. Customers demand end-to-end encryption. *(Encrypt media frames on the client so the SFU forwards ciphertext; cloud recording and server features change.)*

**Must answer (security, privacy, operations):**

- Meeting access: links, passcodes, waiting rooms, stopping uninvited guests
- What the server can see with and without end-to-end encryption
- Recording consent and storage

**Phase it (MVP → Growth → Scale):** MVP: WebRTC mesh for up to 4 people with a signaling server and STUN/TURN. Growth: SFUs per region, simulcast, active speaker selection, recording. Scale: cascaded SFUs across regions, webinar mode via streaming, E2EE option, capacity per region.

Score yourself with the [rubric](README.md#scoring-rubric).
