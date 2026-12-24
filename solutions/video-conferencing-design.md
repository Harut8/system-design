# Video Conferencing (Zoom): Design Document

An interview-length design for the [video conferencing task](../tasks/video-conferencing.md).
The pattern is **real-time media**: UDP, NAT traversal, servers that forward packets (decrypting
and re-encrypting SRTP per hop, but never decoding or mixing video), and quality chosen per receiver.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Upload per participant | ~1.5-2.5 Mbps with simulcast (three video layers) + ~50 kbps audio | Senders send each layer once to a server, not once per receiver. |
| Download per participant | ~2-4 Mbps (speaker in HD, thumbnails small) | Each receiver gets a custom mix of layers. |
| Total egress | 10M participants × ~3 Mbps ≈ **30 Tbps** | Media servers are a large, network-bound fleet placed near users; bandwidth is the main cost. |
| Per media server | ~10-25 Gbps NIC → a few thousand participants each, often fewer: packets per second and per-receiver SRTP re-encryption limit a server before the NIC does | Thousands of media servers across regions; load-test packets/s, not just bandwidth. |
| Latency budget | < 200 ms mouth to ear | Media over UDP, servers in the same region as users, no transcoding in the path. |
| Join time | < 3 s | Auth and SFU assignment (~0.3 s), ICE + DTLS (a few round trips, ~0.5 s), first keyframe. Gather ICE candidates while signaling runs, request a keyframe at once on subscribe, and play audio first. |

---

## 2. Protocols

- **WebRTC** in browsers and apps: RTP/RTCP over UDP for media, encrypted with SRTP (keys agreed
  with DTLS). Audio with Opus; video with VP8/VP9/AV1 or H.264.
- **Signaling** (who is in the meeting, offers and answers describing media) is not part of
  WebRTC; we run it over WebSocket.
- **ICE** finds a working network path: direct, through the NAT using the public address learned
  from a **STUN** server, or relayed via a **TURN** server when nothing else works. Media never
  flows through STUN.
- **In-meeting chat** goes over the signaling WebSocket (small, ordered, needs reliability, not
  low latency) and is stored with the meeting.

---

## 3. High-level design

```text
 Client ══WebSocket══▶ Signaling service ──▶ Meeting state (who, which SFU, permissions)
   │                          │ assigns SFU in the nearest region with capacity
   │                          ▼
   │ RTP/UDP (or TURN over TCP 443)     ┌─────────────────────┐   cascade over backbone   ┌──────────┐
   └───────────────────────────────────▶│ SFU (region A)      │◀────────────────────────▶│ SFU (B)  │◀── remote participants
                                        │ forwards layers per │                           └──────────┘
                                        │ receiver; no mixing │
                                        └─────────┬───────────┘
                                                  │ selected streams
                                                  ▼
                                    Recording workers (compose, encode) ──▶ object storage
                                    Webinar mode: compose ──▶ HLS/LL-HLS via CDN to 50K viewers
```

---

## 4. Deep dives

### 4.1 Mesh vs MCU vs SFU

| Topology | How | Good | Bad |
|---|---|---|---|
| Mesh | Every participant sends to every other | No servers for media | Upload grows with N; breaks above ~4 people |
| MCU (mixing) | Server decodes all streams, mixes one video, re-encodes per receiver | One stream down; easy for weak clients | Heavy CPU per meeting, added latency, poor flexibility |
| **SFU (forwarding)** | Server receives each stream once and forwards chosen packets to each receiver | Low latency, little CPU, per-receiver choice | Downlink grows with what you choose to view |

**Choice: SFU.** It scales on network bandwidth, which is cheap compared with CPU for transcoding,
and it keeps latency low. MCU-style composing is used only for recording, webinars and phone
dial-in.

### 4.2 NAT traversal

Most clients sit behind NAT. ICE gathers candidates (local address, public address from STUN,
TURN relay address) and tests pairs until one works. With an SFU, clients connect to the server's
public address, so most connections work directly over UDP. For networks that block UDP, **TURN
over TCP/TLS on port 443** looks like web traffic and gets through, at a latency cost. Run TURN in
every region.

### 4.3 Adapting quality per receiver

- **Simulcast:** each sender encodes the same video at, say, three resolutions/bitrates. The SFU
  forwards to each receiver the layer that fits that receiver's bandwidth and layout (a thumbnail
  gets the low layer, the active speaker the high one).
- **SVC (scalable video coding)** is the layered alternative: one stream with layers the SFU can drop.
- **Bandwidth estimation** from RTCP feedback (packet loss, delay) tells the SFU how much each
  receiver can take; it switches layers at keyframes.
- **Pause unwatched layers:** in a 1,000-person meeting most senders are thumbnails or off
  screen. The SFU tells each sender which layers anyone is watching, and the sender stops
  encoding and uploading the rest.
- **Keyframe requests:** switching a receiver to another simulcast layer, up or down, needs a
  keyframe on that layer (a PLI/FIR request to the sender), because each layer is a separate
  encoding; with SVC, dropping layers needs none. Many receivers switching at once would storm
  the sender, so the SFU combines requests per sender and rate-limits them (for example at most
  one per second).
- **Audio first:** audio is small and matters most; under congestion, drop video layers before
  audio, and protect audio with forward error correction.
- **Active speaker:** the SFU tracks audio levels and forwards only the top few speakers' audio
  in large meetings, so a 1,000-person meeting does not send 999 audio streams to everyone.

### 4.4 Global meetings

Each participant connects to an SFU in their nearest region. The SFUs for one meeting form a
**cascade**: each forwards streams to the others over the provider's backbone, once per region
rather than once per remote participant. Signaling stores which SFUs host the meeting.

### 4.5 Webinars

50,000 viewers do not need sub-second interactivity. Speakers join an SFU; a composer produces
one stream; it is distributed with low-latency HLS through a CDN (a few seconds of delay). Viewers
who are promoted to speak are moved into the SFU path.

---

## 5. Failure handling

| Failure | What happens |
|---|---|
| SFU crash | Signaling detects it through SFU health checks, or the client sees ICE disconnected or no media for 2-3 s (ICE consent expiry alone takes ~30 s). The new SFU has a new DTLS certificate, so an ICE restart is not enough: the client sets up a fresh connection (new offer/answer and DTLS handshake). Subscriptions and cascade links to other regions' SFUs are rebuilt from meeting state in signaling, and keyframe requests are rate-limited. A few seconds of freeze. |
| Packet loss | NACK retransmission for video, FEC for audio, lower layers chosen |
| Region overload | Signaling routes new meetings to the next region; latency rises but meetings start |
| Signaling outage | Ongoing media continues (it does not pass through signaling); joins fail and in-meeting chat pauses until it recovers |

---

## 6. Security and privacy

- Meeting access: unguessable meeting ids, passcodes, waiting rooms, host controls (lock, remove).
- Media is always encrypted on the wire (SRTP). The SFU can decrypt in the default mode.
- **End-to-end encryption:** clients encrypt frames with keys the server never sees (for example
  with SFrame), so the SFU forwards ciphertext using unencrypted headers. It cannot read the codec
  payload, so layer switching needs layer information in an RTP header extension (for example
  the AV1 Dependency Descriptor), and active-speaker selection needs the audio-level header
  extension (RFC 6464). Keys rotate whenever someone joins or leaves (for example with MLS).
  Cloud recording, live transcription, phone dial-in and composed webinar streaming no longer
  work in that mode; say so.
- Recording needs a visible indicator and consent; recordings are access-controlled with retention.

---

## 7. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | WebRTC mesh up to 4, signaling, STUN/TURN | Meetings over 4 people |
| Growth | Regional SFUs, simulcast, active speaker, recording | Global customers, big meetings |
| Scale | Cascaded SFUs, webinar streaming, E2EE option, per-region capacity planning | |

---

## 8. What changes by level

- **Mid:** WebRTC, signaling vs media, SFU vs mesh.
- **Senior:** ICE/STUN/TURN, simulcast and bandwidth estimation, active speaker forwarding, SFU failover.
- **Staff:** egress sizing and server placement, cascading across regions, webinars as a different
  product, E2EE trade-offs.
