# 38 — Reasoning models and effort control

> **Prerequisites:** [`07-generation-and-structured-output.md`](07-generation-and-structured-output.md) §11.3 (thinking
> in one call) and the generation-settings table in its opening section, [`23-multi-llm-model-gateway.md`](23-multi-llm-model-gateway.md)
> (routing, usage records), [`06-context-engineering.md`](06-context-engineering.md) §12 (prompt caching). Useful:
> [`appendix-l-control-plane-guardrails-budgets-and-gateways.md`](appendix-l-control-plane-guardrails-budgets-and-gateways.md)
> (budgets), [`14-agent-evaluation.md`](14-agent-evaluation.md) (measuring agents).
>
> **THESIS:** Thinking is a setting on every request, like a timeout. It buys accuracy on multi-step problems and
> costs output tokens, latency and sometimes accuracy on easy ones. You pay for all of it even when you don't see it.
> So choose the level per route from your own evals, pin it, log it, keep it stable inside a cached conversation, and
> budget output room for it.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [What thinking costs](#1-what-thinking-costs)
2. [The controls, by provider](#2-the-controls-by-provider)
3. [When thinking helps and when it hurts](#3-when-thinking-helps-and-when-it-hurts)
4. [Choosing a level per route](#4-choosing-a-level-per-route)
5. [Limits: max tokens, long requests, task budgets](#5-limits-max-tokens-long-requests-task-budgets)
6. [Multi-turn and tool loops: send reasoning back, keep the cache](#6-multi-turn-and-tool-loops-send-reasoning-back-keep-the-cache)
7. [Latency and what the user sees](#7-latency-and-what-the-user-sees)
8. [Routing by difficulty](#8-routing-by-difficulty)
9. [Don't treat the reasoning as an explanation](#9-dont-treat-the-reasoning-as-an-explanation)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A team moves its support assistant to a newer model. Answers get a little better. The bill goes up
by half, the first word appears two seconds later, and some answers are cut off. Nobody changed a prompt. The new
model thinks before it answers, by default, and the thinking is billed as output.

**What to do.**

1. Treat the thinking level as a per-request setting. Set it explicitly. Don't inherit the model's default (§2, §4).
2. Use low levels for extraction, classification and short chat. Use higher levels for planning, code and hard
   multi-step questions, where your evals show a gain (§3, §4).
3. Leave room in `max_tokens` for thinking, or the answer is cut off before it starts (§5).
4. In tool loops, send the model's reasoning blocks back unchanged, and don't change the thinking settings in the
   middle of a cached conversation (§6).
5. Hiding the thinking makes the answer start sooner. It doesn't make it cheaper (§7).
6. Don't show the reasoning to users as the reason for an answer. It isn't a reliable account (§9).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Reasoning model** | A model trained to produce hidden reasoning tokens before its answer |
| **Thinking tokens** | Those reasoning tokens. Billed as output, whether or not you see them |
| **Effort** | A request setting that tells the model how much to think and how thorough to be |
| **Thinking budget** | An older control: a target number of thinking tokens. Being replaced by effort levels |
| **Adaptive thinking** | The model decides per request whether to think and for how long |
| **Test-time compute** | Spending more computation while answering, instead of training a bigger model |
| **Overthinking** | Long reasoning on a problem that didn't need it |
| **Signature** | An encrypted copy of the reasoning that some APIs return, so you can send it back later |

---

## 1. What thinking costs

> **In plain words.** You pay for three things: more output tokens, a later first visible word, and context space
> in later turns.
>
> **Real-world example.** Anthropic's pricing docs work one through: on Claude Opus 5.5 at $4 per million input
> tokens and $20 per million output tokens, a 2,000-token prompt, 3,000 thinking tokens and a 500-token answer cost
> $0.008 + $0.06 + $0.01. Thinking is the largest part of the bill.

| Cost | Why | Where it shows |
|---|---|---|
| **Output tokens** | All three large providers bill thinking at the output rate, and output costs several times input | The usage record, if you read the thinking-token field |
| **Latency** | The model thinks before the first visible token | Time to first visible token, not time to first token |
| **Context in later turns** | Some models keep earlier thinking in the conversation, and it is billed as input there | Input tokens grow faster than the visible conversation |
| **Cache misses** | Changing thinking settings can invalidate a cached prefix (§6) | Cache-read share drops |
| **Variance** | Thinking length varies a lot from one request to the next | p95 cost and latency far above the mean |

Two consequences for design:

- **Log thinking tokens separately.** Anthropic reports them as `usage.output_tokens_details.thinking_tokens`. OpenAI
  and Gemini report reasoning or thought token counts too. Without the split, you can't tell whether a cost rise is
  longer answers or longer thinking ([`23`](23-multi-llm-model-gateway.md) has the usage record).
- **Budget by p95, not by mean.** A route whose mean thinking is 500 tokens can have a tail of 8,000.

---

## 2. The controls, by provider

> **In plain words.** The three large providers moved from "a number of thinking tokens" to "a level". The names
> differ. The idea is the same.
>
> **Real-world example.** Code written in 2025 that sets `budget_tokens` on Claude gets a 400 error from Claude 4.7
> and later models, which no longer accept it.

The table is a snapshot read on 2026-12-30. These details change with each model release, so check the model's own
page before you rely on a row.

| | Anthropic (Claude) | OpenAI | Google (Gemini) |
|---|---|---|---|
| **Main control** | `output_config.effort`: `low`, `medium`, `high`, `xhigh`, `max` | `reasoning.effort`: values such as `none`, `minimal`, `low`, `medium`, `high`, `xhigh`, `max`, depending on the model | A thinking level on Gemini 3 and later. Gemini 2.5 used a token budget |
| **Default** | Depends on the model: `medium` on Opus 5.5 and 5.6, Sonnet 5.6 and Haiku 5.5; `high` on other models that support effort | `medium` when omitted | Depends on the model |
| **Model decides per request** | Adaptive thinking, the default on current models | Within the chosen effort | Dynamic thinking |
| **Old style** | `budget_tokens` (extended thinking): deprecated, rejected by 4.7 and later | — | Token budget on 2.5 |
| **Can it be turned off?** | Depends on the model and effort level | `none` on some models | Not on some models |
| **Billing** | Thinking billed as output, in full | Reasoning billed as output | Thinking billed as output |
| **Send back in tool loops** | Thinking blocks with signatures, unchanged and in order | Reasoning items (encrypted in stateless mode) | Thought signatures or thought blocks, unchanged |

**Open models** have their own switches. DeepSeek's API thinks by default and requires the reasoning to be sent back
during tool calls. Qwen3's first release had one model with a thinking switch; the July 2025 releases split it into
separate instruct and thinking models. If you self-host, your serving engine decides how the switch is exposed.

**Effort is more than thinking.** Anthropic's docs describe effort as a behavioural signal that affects all output
tokens, not only thinking: at lower effort the model also makes fewer tool calls and writes less. A level that saves
money on a chat route can make an agent stop checking its work.

**Defaults move between model versions.** On Claude Opus 5 and earlier Opus models the default is `high`. On Opus 5.5
it is `medium`. A request that omits effort runs one level lower after the upgrade. Set the level explicitly so a
model change doesn't silently change behaviour, and re-run your effort sweep after each model change (§4).

---

## 3. When thinking helps and when it hurts

> **In plain words.** Thinking helps most on problems with several steps that depend on each other: math, logic,
> code, planning. It helps little on recall and simple extraction, and it can hurt on some easy or judgement tasks.
>
> **Real-world example.** A classifier labels support tickets into eight categories. At a high level the model writes
> two paragraphs per ticket, takes four seconds and gets the same accuracy as with no thinking.

What the research says:

| Finding | Source | Read it as |
|---|---|---|
| Spending test-time compute well per prompt was over 4× more efficient than best-of-N, and could beat a 14× larger model at matched compute | Snell et al., 2024 | Extra thinking can substitute for a bigger model on some problems |
| Chain-of-thought helped mainly on math and logic. On a broad knowledge benchmark, it helped almost only on questions containing an equals sign | Sprague et al., ICLR 2025 | Don't pay for thinking on recall |
| Reasoning models spend a lot on trivial problems ("2 + 3") with little benefit | Chen et al., 2024 (overthinking) | Easy inputs need a low level or adaptive thinking |
| Switching between lines of thought too often goes with wrong answers | Wang et al., 2025 (underthinking) | Longer is not the same as more careful |
| On some tasks, longer reasoning made accuracy worse: models got distracted by irrelevant details or over-fitted to the framing | Gema et al., 2025 (inverse scaling in test-time compute) | Test high levels; don't assume they're safe |
| Chain-of-thought dropped accuracy by up to 36.3 points on tasks where thinking also hurts people | Liu et al., 2024 ("Mind your step") | Some pattern-matching tasks prefer fast answers |

Two cautions. These studies used 2024–2025 models, and the size of each effect on current models with adaptive
thinking is not known. And Apple's "Illusion of Thinking" paper (2025), which reported reasoning collapse on hard
puzzles, was disputed: a reply argued that some results came from output token limits and from puzzle instances
that had no solution. Use the papers to decide *what to test*, not what to conclude.

---

## 4. Choosing a level per route

> **In plain words.** Each route in your product gets its own level, chosen by measuring, not by feel.
>
> **Real-world example.** One product has four routes: ticket labelling, FAQ answers, report drafting and a coding
> agent. One effort level for all four overpays on two of them and underperforms on another.

**A starting map, before you measure.**

| Route | Start at | Why |
|---|---|---|
| Classification, extraction, routing, short chat | The lowest level, or no thinking where allowed | Little to gain, latency matters |
| RAG answers over retrieved passages | Low or medium | Most of the work is reading, not reasoning |
| Multi-step analysis, planning, math | The model's default or higher | Here thinking pays |
| Agentic coding and long tool loops | High, then try one level up where evals show a gain | Fewer missed checks; cost is per task, not per call |
| Checking the model's ceiling | The top level | For measurement, not production |

Anthropic's own guidance follows the same pattern: start at a model's recommended level, step down where evals show
quality holds, and keep the top level for measuring capability, because there gains are uneven and cost rises fast.

**The sweep.** For each route, run the eval set at every level the model supports, with the same prompt and model:

| Measure per level | Why |
|---|---|
| Quality on your eval set, with confidence intervals ([`08`](08-evaluation-methodology.md)) | Small gains need enough examples to be real |
| Thinking tokens and total output tokens, mean and p95 | The cost and its tail |
| Time to first visible token, and total time | What the user feels |
| Truncation rate (`max_tokens` reached) | Hidden failures (§5) |
| For agents: tool calls, success over repeated runs, cost per completed task ([`14`](14-agent-evaluation.md)) | Effort changes how much an agent checks |

Pick the cheapest level whose quality is within your tolerance of the best one. Store the level in the route's
config, next to the model id, and log it on every request. It belongs in the replay record that
[`07`](07-generation-and-structured-output.md) describes, because changing it changes the answer as much as
changing sampling does.

**Within a request.** Most of the time the provider's adaptive mode is the right router inside one route: Anthropic's
docs give an example where a factual question gets no thinking at all and a multi-step pricing problem gets more.
Your job is to set the ceiling and the default. The model decides within it.

---

## 5. Limits: max tokens, long requests, task budgets

> **In plain words.** Thinking counts toward the output limit. If the limit is too low, the model thinks until it runs
> out and never writes the answer.
>
> **Real-world example.** A route sets `max_tokens = 1024` because answers are short. With thinking on, one request
> in thirty returns nothing, with a stop reason saying the limit was reached.

| Provider | What happens at the limit | Guidance in the docs |
|---|---|---|
| Anthropic | `max_tokens` is a hard limit on thinking plus text; the answer can be cut off or missing | At `xhigh` or `max`, start around 64,000 tokens; for agentic coding, the model maximum. Stream large requests |
| OpenAI | Status `incomplete` with reason `max_output_tokens`, possibly before any visible output | Reserve at least 25,000 tokens for reasoning and output when you start |
| Gemini | Thinking tokens count in the response; budgets on older models could be overshot or undershot | Check the thought-token count per response |

**Design rules.**

- **Treat "limit reached" as an error**, not as an answer. Retry with a higher limit or a lower level, and count it.
- **Old token budgets were targets, not caps.** Anthropic's docs say `budget_tokens` could stop well short, and only
  `max_tokens` was hard. Gemini's docs say budgets could be overflowed or underflowed.
- **Long thinking needs a different transport.** Anthropic's docs say requests with more than about 32,000 thinking
  tokens can hit timeouts and connection limits, and recommend batch processing for them. Its SDKs refuse
  non-streaming requests above a `max_tokens` of 21,333. OpenAI offers a background mode whose streams can be resumed.
  The streaming side is in [`32`](32-streaming-transports-and-realtime-connections.md).
- **For agent loops, budget the task, not the call.** Anthropic's task budgets (beta) give the model a running
  countdown of tokens for the whole loop. Like old budgets, it is a target. Keep a hard limit in your own envelope
  ([appendix L](appendix-l-control-plane-guardrails-budgets-and-gateways.md) §2).

---

## 6. Multi-turn and tool loops: send reasoning back, keep the cache

> **In plain words.** In a tool loop, the model's reasoning has to come back to it unchanged, or it loses its train
> of thought or the API rejects the request. And changing the thinking settings mid-conversation can throw away your
> prompt cache.
>
> **Real-world example.** A team's middleware keeps only `text` and `tool_use` blocks when it stores the assistant
> message. The next request in the tool loop either fails or continues without the reasoning that chose the tool.

**Send it back as you got it.**

| Provider | What to send back |
|---|---|
| Anthropic | The whole assistant message, with every thinking and redacted-thinking block, in order. Editing, reordering or dropping some returns a 400 error. Dropping all of them loses the reasoning without an error |
| OpenAI | The reasoning items returned with the function calls, together with the tool outputs. In stateless mode they carry encrypted content |
| Gemini | Thought signatures or thought blocks exactly as received. A missing signature on a function call can return a 400 error |
| DeepSeek | The reasoning content during tool calls, or the API returns a 400 error |

The simplest way to get this right is to keep the provider's message objects as they are, and convert only at the
edge of your system. A gateway that normalises messages across providers ([`23`](23-multi-llm-model-gateway.md))
must carry these blocks through, not strip them as "metadata".

**Earlier turns.** On current Claude models, thinking from all earlier turns stays in the context and is billed as
input at its full length, even when you never saw its text. Older models stripped it. This changes long-conversation
cost: the hidden part grows each turn. Prompt caching bills those earlier turns at the cache-read rate, so caching
matters more for reasoning models, not less.

**Keep the cache.** Anthropic's caching reference says to plan as if any change to the thinking type, the budget or
the top-level effort invalidates the whole cache. So:

- Keep the effort level fixed for the life of a cached conversation.
- To change depth for one turn, use per-message effort where offered (Anthropic, on some models), or a sentence in the user
  message such as "Answer directly without deliberating", which doesn't change the cached prefix.
- Long-thinking turns can outlast a five-minute cache. Use a longer cache lifetime where offered
  ([`06`](06-context-engineering.md) §12, [appendix L](appendix-l-control-plane-guardrails-budgets-and-gateways.md) §5).

---

## 7. Latency and what the user sees

> **In plain words.** The user waits while the model thinks. Show them something useful, and don't confuse hiding the
> thinking with saving money.
>
> **Real-world example.** A team switches thinking display from summarised to omitted to cut cost. The bill is
> unchanged. The answer starts a little sooner, because no summary text streams first.

| Choice | Effect on cost | Effect on latency and UX |
|---|---|---|
| Show a summary of the thinking | None: the summary is free, the thinking is billed either way (Anthropic) | Users see progress, but on some models the summary of a block arrives only after that block ends |
| Omit the thinking text | None | The visible answer starts sooner; show your own progress indicator |
| Progress titles or updates (Anthropic, beta) | Updates count as output tokens | Short status lines during long thinking |
| Lower effort | Lower | Faster first word and total time |

Measure **time to first visible token**, not time to first token. With hidden thinking the first token may be a
thinking token the user never sees. Set timeouts on total time and on gaps between events, and plan the UI states
for "still thinking" ([`33`](33-agent-user-interfaces-and-generative-ui.md)).

---

## 8. Routing by difficulty

> **In plain words.** Two levels of routing exist: which *model* gets the request, and how much the chosen model
> *thinks*. Providers now do the second inside the model. The first is still yours.
>
> **Real-world example.** When GPT-5 launched in August 2025, ChatGPT used a real-time router to pick between a fast
> model and a reasoning model. In the API, `gpt-5` was the reasoning model itself, and choosing effort was your job.

| Approach | How it works | Watch out for |
|---|---|---|
| Fixed level per route (§4) | Config, chosen by evals | The simplest and most predictable. Start here |
| Adaptive thinking inside the model | The model decides per request, under your ceiling | Variance in cost and latency per request |
| A learned router between models | A small classifier picks a strong or weak model. RouteLLM reported cost cut by over 2× in some settings without losing quality | The router needs its own eval and drifts as traffic changes |
| Cascade | Try a cheap setting, escalate if a check fails | Only works when "failed" can be detected cheaply ([`07`](07-generation-and-structured-output.md) validation) |

The gateway is where model routing and fallback live ([`23`](23-multi-llm-model-gateway.md) §4–§5). Effort should
travel with the request through the gateway, because a fallback model with a different default can change behaviour
in the middle of an incident.

---

## 9. Don't treat the reasoning as an explanation

> **In plain words.** The reasoning you see is not a faithful record of why the model answered. Use it to debug. Don't
> show it as justification, and don't train against it.
>
> **Real-world example.** An auditor asks why a loan pre-screen said no. The team shows the model's reasoning summary.
> Research shows models often use information without mentioning it in their reasoning.

- Anthropic's 2025 study gave models hints and checked whether the chain of thought mentioned using them. Models
  revealed the hint in at least 1% of the cases where they used it, but the rate was often below 20%.
- OpenAI reported that penalising "bad thoughts" during training made models hide their intent rather than stop the
  behaviour, and recommends against strong optimisation pressure on the reasoning.
- Several labs have written that the ability to monitor reasoning is useful for safety but fragile.

For audit, record what the system *did*: inputs, retrieved sources, tool calls, the output, and the settings. Give
users citations and facts ([`07`](07-generation-and-structured-output.md)), not the model's reasoning. Summaries are
written by a separate model on some providers, which is one more reason not to quote them as the model's own words.

---

## 10. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Relying on the model's default level | A model upgrade silently changes cost and behaviour | Set the level explicitly per route (§2) |
| One level for the whole product | Overpaying on easy routes, underperforming on hard ones | A sweep per route (§4) |
| `max_tokens` sized for the visible answer | Empty or cut-off answers | Leave room for thinking; treat "limit reached" as an error (§5) |
| Stripping reasoning blocks in middleware | 400 errors or lost reasoning in tool loops | Keep provider messages intact (§6) |
| Changing effort mid-conversation | Cache misses on every turn | Fixed level; per-message or prompt-level steering (§6) |
| Hiding thinking to save money | Same bill | Lower the level (§7) |
| Showing the reasoning as the reason | Misleading explanations | Citations and an action log (§9) |
| Using `budget_tokens` on current Claude models | 400 errors | Adaptive thinking with effort (§2) |

---

## 11. Interview questions

**1. Your LLM bill rose 50% after a model upgrade with no prompt changes. What do you check?** Thinking tokens per
route (the new model may think by default or use a different default level), the effort setting the requests send
(or don't), cache-read share (thinking settings may have changed), and earlier-turn thinking now kept as input.

**2. How do you choose the effort level for a feature?** Sweep every level on the route's eval set. Measure quality with
intervals, thinking tokens at mean and p95, time to first visible token, truncation rate, and for agents success
over repeated runs and cost per task. Take the cheapest level within tolerance of the best. Pin it and log it.

**3. A tool-using agent works without thinking and breaks with it on. Why?** Usually the code doesn't send the reasoning
blocks back unchanged with the tool results, or it drops or reorders some. Keep provider message objects intact.

**4. Can you explain a decision to a user with the model's chain of thought?** No. Studies show it often omits what drove
the answer. Explain with sources and recorded actions.

**5. Router between models, or effort levels within one model?** Start with a fixed level per route. Add adaptive
thinking for variation within a route. Add a model router only when the traffic mix is wide and you can evaluate the
router itself.

---

## Sources

Read on 2026-12-30:

- Anthropic docs: effort https://platform.claude.com/docs/en/build-with-claude/effort ; adaptive thinking
  https://platform.claude.com/docs/en/build-with-claude/thinking/adaptive ; extended thinking (deprecated)
  https://platform.claude.com/docs/en/build-with-claude/extended-thinking ; thinking configuration
  https://platform.claude.com/docs/en/build-with-claude/thinking/reference/configuration ; context and caching
  https://platform.claude.com/docs/en/build-with-claude/thinking/reference/context-and-caching ; tool use with thinking
  https://platform.claude.com/docs/en/build-with-claude/thinking/reference/tool-use ; thinking pricing
  https://platform.claude.com/docs/en/build-with-claude/thinking/pricing ; task budgets
  https://platform.claude.com/docs/en/build-with-claude/task-budgets
- OpenAI: reasoning guide https://developers.openai.com/api/docs/guides/reasoning ; background mode
  https://developers.openai.com/api/docs/guides/background ; GPT-5 for developers (2025-08-07)
  https://openai.com/index/introducing-gpt-5-for-developers/ ; chain-of-thought monitoring (2025-03-10)
  https://openai.com/index/chain-of-thought-monitoring/
- Google: Gemini thinking https://ai.google.dev/gemini-api/docs/thinking ; thought signatures
  https://ai.google.dev/gemini-api/docs/generate-content/thought-signatures
- DeepSeek thinking mode https://api-docs.deepseek.com/guides/thinking_mode ; Qwen3 model cards
  https://huggingface.co/Qwen/Qwen3-8B and https://huggingface.co/Qwen/Qwen3-235B-A22B-Instruct-2507
- Papers: Snell et al. https://arxiv.org/abs/2408.03314 ; Sprague et al. https://arxiv.org/abs/2409.12183 ; Chen et al.
  (overthinking) https://arxiv.org/abs/2412.21187 ; Wang et al. (underthinking) https://arxiv.org/abs/2501.18585 ; Gema
  et al. (inverse scaling) https://arxiv.org/abs/2507.14417 ; Liu et al. https://arxiv.org/abs/2410.21333 ; Shojaee et
  al. https://arxiv.org/abs/2506.06941 and the reply https://arxiv.org/abs/2506.09250 ; Chen et al. (faithfulness)
  https://arxiv.org/abs/2505.05410 ; Korbak et al. (monitorability) https://arxiv.org/abs/2507.11473 ; RouteLLM
  https://arxiv.org/abs/2406.18665 ; GPT-5 system card https://arxiv.org/abs/2601.03267

Anthropic pages were read in full. OpenAI, Google, DeepSeek and Qwen pages were read through a summarising fetch
tool, some from copies cached a few days earlier, so check field names on the live page before copying them. The
papers were read as abstracts.
