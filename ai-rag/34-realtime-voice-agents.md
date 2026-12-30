# 34 — Realtime voice agents: transport, turn-taking, interruption and full duplex

> **Prerequisites:** [`appendix-n-multimodal-retrieval-and-generation.md`](appendix-n-multimodal-retrieval-and-generation.md)
> §6.2–§6.3 (pipeline or speech-to-speech, and what the clock does to agent patterns),
> [`32-streaming-transports-and-realtime-connections.md`](32-streaming-transports-and-realtime-connections.md).
> Useful: [`../solutions/video-conferencing-design.md`](../solutions/video-conferencing-design.md) (WebRTC at scale).
>
> **THESIS:** A voice agent is judged on **turns**: when it starts talking, when it stops, and
> whether it remembers what the user actually heard. The model is rarely what makes it feel slow. The
> wait to decide that the user has finished is often the largest delay you control, and the bug that
> embarrasses you is the agent believing it said something the user cut off.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Three architectures in late 2026](#1-three-architectures-in-late-2026)
2. [The latency budget](#2-the-latency-budget)
3. [Connecting: browser, server, phone](#3-connecting-browser-server-phone)
4. [Knowing when the user has finished](#4-knowing-when-the-user-has-finished)
5. [Interruption, done correctly](#5-interruption-done-correctly)
6. [Tools and slow work](#6-tools-and-slow-work)
7. [Evaluation: voice is not text with sound](#7-evaluation-voice-is-not-text-with-sound)
8. [Security and privacy](#8-security-and-privacy)
9. [Anti-patterns](#9-anti-patterns)
10. [Interview questions](#10-interview-questions)
11. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A caller says "I'd like to change my booking to… um… Thursday". A naive agent hears
the pause after "to" and starts talking. The caller talks over it. The agent keeps going, because
two seconds of its speech are already on the caller's phone. Then it books Tuesday.

**The four things to get right.**

1. **Decide when the user is done.** Too quick and you interrupt. Too slow and it feels dead (§4).
2. **Stop at once when they speak.** That includes sound already sent but not yet played (§5).
3. **Correct the memory.** The conversation must hold only what the user *heard* (§5).
4. **Never go silent.** If a tool takes three seconds, say something first (§6).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **VAD** | Voice activity detection: is someone speaking right now? |
| **Endpointing** | Deciding that the user's turn is over |
| **Barge-in** | The user speaks while the agent is speaking |
| **Backchannel** | "Mm-hm", "yeah": listening noises that are not a turn |
| **Half duplex / full duplex** | One side talks at a time / both can talk and listen at once |
| **STT, TTS** | Speech to text, text to speech |
| **SIP** | The protocol that connects phone systems |

---

## 1. Three architectures in late 2026

> **In plain words.** Either three separate parts (ears, brain, mouth), or one model that does it all,
> or one model that chats while another does the thinking.
>
> **Real-world example.** A clinic uses the three-part version because every sentence must be checked
> before it is spoken. A language-practice app uses a full-duplex model because natural conversation is
> the product.

| | **Pipeline** (STT, LLM, TTS) | **Speech-to-speech** | **Full duplex with delegation** |
|---|---|---|---|
| How | Three models in a chain | One model hears, decides and speaks | A live model talks; a separate back end reasons and calls tools |
| Example | LiveKit Agents, Pipecat, your own | OpenAI Realtime API | OpenAI GPT-Live |
| Check text before it is spoken | **Yes** | No | For the back end's answer |
| Tone and timing | Weakest | Good | Best |
| Keeps your existing text agent | Yes | No, it is rebuilt | **Yes** |

The third column is the new one, and it updates Appendix N. Appendix N §6.2 describes a choice between
inspectable text and natural conversation. Delegation softens it: your text agent, with its tools and
rules, stays as it is, while the live model handles the talking. You still don't control the exact
words the live model says.

> **The decision rule.** A pipeline, when spoken words need approval or a full record. Delegation, when
> you have a working text agent and want natural conversation. Speech-to-speech, for simple tasks where
> one model is enough.

**Models retire quickly here.** OpenAI's API definitions list `gpt-realtime` for shutdown on 2027-01-20
and `gpt-realtime-2` on 2027-06-01. Keep the model name in configuration, and keep the evals of §7
ready to rerun.

---

## 2. The latency budget

> **In plain words.** Add up every wait between the user's last word and the agent's first sound. The
> biggest is usually deliberate: waiting to see if they are finished.
>
> **Real-world example.** A team moves to a faster model and saves 100 ms. Nobody notices. They improve
> endpointing and save 400 ms. Everyone notices.

An **illustrative** pipeline budget. Replace each number with your own measurement:

| Step | Time | Can you hide it? |
|---|---|---|
| Endpointing wait | 500 ms | Partly: start the model early (below) |
| Final transcript | 100 ms | Yes, if STT streams |
| LLM first tokens | 350 ms | With a short prompt and caching |
| First sentence complete | 100 ms | Shorter first sentences |
| TTS first audio | 100 ms | A streaming TTS |
| Network and playback buffer | 100 ms | WebRTC, nearby region |
| **Total** | **1,250 ms** | |

**Start early.** When the user pauses, start the LLM before you are sure they have finished. If they
continue, throw the draft away. LiveKit Agents does this by default (`preemptive_generation`), for the
LLM but not for TTS, with a limit of 3 attempts per turn. The cost is wasted tokens. **Never run a tool
with side effects on a guess.**

**Use the median and the p95, from the caller's side.** An average hides the one call in twenty that
felt broken.

---

## 3. Connecting: browser, server, phone

> **In plain words.** From a phone or browser, use WebRTC. Between your own servers, a WebSocket is
> fine. For phone calls, use SIP.
>
> **Real-world example.** A demo sends audio over a WebSocket and works well in the office. On a train,
> one lost packet holds up everything behind it, and the agent stutters.

| Path | Use | Why |
|---|---|---|
| Browser or app to provider or media server | **WebRTC** | Handles loss and jitter, compresses audio, cancels echo |
| Your server to provider | **WebSocket** | A stable network; simple to run |
| Phone network | **SIP** | It is how phone numbers connect |

OpenAI's docs recommend WebRTC over WebSocket for browsers and mobile. **The bandwidth difference is
large.** Raw 16-bit audio at 24 kHz is 48,000 bytes per second, and 64,000 once base64-encoded for
JSON: about 512 kbit/s. Opus, the usual WebRTC codec, needs 28–40 kbit/s for full-band speech (RFC 7587).

**Echo.** Without echo cancellation the agent hears itself through the speaker and interrupts itself.
Browsers cancel echo for you when you use their audio capture (`echoCancellation`). On your own hardware it is your problem.

**Keys.** Never put your API key in a client. OpenAI offers two ways:

1. **Your server starts the call.** The browser sends its connection offer to you; you forward it with
   your key and return the answer. You can check the user and fix the configuration.
2. **A short-lived token.** Your server creates one and the browser connects directly.

Prefer the first when instructions or tools are sensitive. In both, the audio doesn't pass through you.

---

## 4. Knowing when the user has finished

> **In plain words.** Silence doesn't mean "done". People pause to think, especially when reading out a
> number.
>
> **Real-world example.** "My card number is 4021… 7733…" With a 500 ms rule, the agent interrupts
> after the first four digits.

| Method | How it decides | Good | Bad |
|---|---|---|---|
| Silence timer | N ms of quiet | Simple and predictable | Interrupts people who are thinking |
| Turn model on audio | A small model judges tone and rhythm | Fast; hears an unfinished sentence | Another model to run |
| Semantic | Judges the words | Good at trailing "and…" | Can wait too long |
| Push to talk | The user presses a button | Never wrong | Not hands-free |

**Defaults worth knowing:**

- **OpenAI `server_vad`** (the default): threshold 0.5, 300 ms of audio kept from before speech, 500 ms
  of silence to end a turn.
- **OpenAI `semantic_vad`**: `eagerness` low, medium or high waits at most 8, 4 or 2 seconds.
- **LiveKit Agents**: ends a turn between 0.5 and 3.0 seconds; 0.3 to 2.5 with streaming.
- **Smart Turn v3** (open source, about 8M parameters): 23 languages, as little as 10 ms on some CPUs.
  Runs only when a VAD hears silence.

**Change the setting with the question.** After "What's your card number?" be patient. After "Shall I
book it?" be quick. This costs nothing and few teams do it.

---

## 5. Interruption, done correctly

> **In plain words.** The server makes speech faster than anyone can listen. When the user interrupts,
> much of it is already waiting on their device. Throw that away, and tell the model it was never heard.
>
> **Real-world example.** The agent generates "Your refund is approved. It will take 10 days, and there
> is a $30 fee." The user interrupts after "approved". If you don't correct the history, the model
> believes it mentioned the fee, and never does again.

```
user starts speaking
  1. stop playback now            (client, without waiting for the server)
  2. cancel generation            (LLM and TTS)
  3. drop sound that hasn't played
  4. measure how much was heard   (from the player's clock)
  5. cut the history at that point
```

**Who does this?** With OpenAI's Realtime API over **WebRTC or SIP**, the server tracks playback and cuts
the unplayed audio itself. Over a **WebSocket**, your client must stop playback and send
`conversation.item.truncate` with `audio_end_ms`. This is a common bug when a team moves from one to the other.

A limit to know: truncating removes the text transcript of that item, because the model can't line up
words with audio exactly. For a precise "heard" record, use a pipeline with word timestamps from TTS.

**Not every sound is an interruption.** "Mm-hm", a cough or a passing bus shouldn't stop the agent.
LiveKit's defaults show the usual approach: at least 0.5 s of speech to count, and if no words follow
within 2 s, treat it as false and *resume* speaking.

**If a tool is already running,** don't drop it silently. Finish or undo it, and tell the user which.

---

## 6. Tools and slow work

> **In plain words.** Silence on a phone call sounds like a dropped call. Say what you're doing, then do it.
>
> **Real-world example.** "Let me check that for you" covers a two-second lookup and sounds more
> natural than a quick answer would.

- **Speak first, but don't promise.** "Let me check" is safe. "I've cancelled it" is only safe after the
  tool has succeeded.
- **Load what you can before the call starts:** the account, open orders, the likely reason for calling.
- **Search on partial speech**, and discard the result if the sentence changes. Reads only.
- **For longer work, keep talking.** With delegation, the conversation continues while the back end works.
- **Confirm what is easy to mishear.** Names, amounts, dates and codes. Read them back.
- **Send links and long lists by text.** Nobody can remember a spoken web address.

---

## 7. Evaluation: voice is not text with sound

> **In plain words.** An agent that passes your text tests can still fail most calls.
>
> **Real-world example.** An agent handles "change it to the fifteenth" in every text test. On the phone,
> some callers' "fifteenth" is heard as "fiftieth".

τ-voice (arXiv 2603.13686, March 2026) ran 278 grounded customer-service tasks:

| Setting | Tasks completed |
|---|---|
| Text, GPT-5 with reasoning | 85% |
| Voice agents, clean audio | 31–51% |
| Voice agents, noise and varied accents | 26–38% |

The authors attribute 79–90% of the failures to the agent's behaviour rather than the test setup. No
system was good at everything: the one with the fastest reactions (0.90 s) and a 100% responsiveness
score also scored 6% on ignoring sounds that weren't meant for it. **Tuning for speed alone gives you an
agent that answers coughs.** These models are months old by now; the gap between text and voice is the
lesson, not the ranking.

**Measure separately:**

| Metric | Question it answers |
|---|---|
| Task success, checked in the database | Did it do the job? |
| End of speech to first sound, p50 and p95 | Does it feel quick? |
| Agent interrupted the user, % of turns | Is endpointing too eager? |
| Time to stop after a barge-in | Does it listen? |
| Stopped for a non-interruption, % | Is it too nervous? |
| Accuracy on names, numbers and dates | Can it take an order? |

Test with real accents, real noise and phone-quality audio. Run every test on every change of model,
voice or turn setting.

---

## 8. Security and privacy

> **In plain words.** A voice proves nothing about who is speaking, and a recording is personal data.
>
> **Real-world example.** A caller says "I'm the account holder" in a cloned voice. An agent that accepts
> the voice as proof changes the payout account.

- **Don't use voice as a password.** Verify through another channel before anything sensitive.
- **Permissions stay on the server.** The model proposes; your code checks the verified caller
  ([`29`](29-agent-identity-and-delegated-authorization.md)).
- **Say it's an AI, and say if you record.** Laws differ by place. In the EU, the AI Act's duty to tell
  people they are talking to an AI has applied since 2 August 2026 (Art. 50(1); [`40`](40-ai-regulation-and-governance-for-engineers.md) §4). Ask a lawyer.
- **Take card numbers by keypad**, routed around the model and the recording, to keep PCI scope small.
- **Speech is untrusted input.** So is a voicemail or anything playing in the background.
- **Limit call length and concurrent calls.** An open call costs money every second, and phone lines
  attract toll fraud.
- **Set how long audio and transcripts are kept**, and delete them together.

---

## 9. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Tuning the model first | Saves 100 ms of 1,250 | Measure every step; start with endpointing (§2) |
| Not cutting history after a barge-in | The agent "remembers" unheard words | Truncate at what was played (§5) |
| Waiting for the server before stopping playback | It talks over the user for one more round trip | Stop locally first |
| One silence setting for every question | It interrupts card numbers | Change it per question (§4) |
| Long prompts and long answers | Slow start, bored caller | One or two sentences per turn |
| Testing with your own voice in a quiet room | Fails real callers | Noise, accents, phone audio (§7) |

---

## 10. Interview questions

**1. Your voice agent feels slow. Where do you look?** At a per-step timeline from the user's last word to
the first sound. Endpointing is often the largest part. Then start the LLM early, stream TTS, shorten the
first sentence and check the region.

**2. Why WebRTC rather than WebSocket?** On a lossy network, TCP holds back everything behind a lost packet.
WebRTC skips it. It also brings echo cancellation, a jitter buffer and compressed audio. Between servers,
WebSocket is fine.

**3. Walk through a barge-in.** Stop playback locally, cancel generation, drop the buffer, measure what was
heard, truncate the history. The follow-up is who does it: the server over WebRTC, you over WebSocket.

**4. When would you still choose a pipeline?** When words must be checked or recorded exactly before they are
spoken, or when I need to choose each component.

**5. How do you add voice to a working text agent?** Delegation: a live model for the conversation, the text
agent as its back end, permissions unchanged. Then new evals, because text results don't carry over.

---

## Sources

Read on 2026-12-29:

- OpenAI: Voice agents, Realtime WebRTC, VAD, Realtime conversations (interruption and truncation): https://developers.openai.com/api/docs/guides/voice-agents
- `openai-python` API types (VAD defaults, `semantic_vad` timeouts, model shutdown dates): https://github.com/openai/openai-python
- LiveKit Agents source, `voice/turn.py` (endpointing, interruption and preemptive generation defaults): https://github.com/livekit/agents
- Smart Turn v3.2: https://github.com/pipecat-ai/smart-turn
- τ-voice: https://arxiv.org/abs/2603.13686
- RFC 7587, RTP Payload Format for the Opus Codec (recommended bitrates; cited from the published text)

The budget in §2 is an example, not a measurement. The EU date comes from law-firm summaries, not from the
regulation itself.
