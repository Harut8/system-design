# 44 — Agent payments: AP2, x402, ACP and the card networks

> **Prerequisites:** [`29-agent-identity-and-delegated-authorization.md`](29-agent-identity-and-delegated-authorization.md)
> (delegation, down-scoping, step-up, audit), [`../solutions/payment-system-design.md`](../solutions/payment-system-design.md)
> (idempotency, ledgers, reconciliation). Useful: [`35-browser-and-computer-use-agents.md`](35-browser-and-computer-use-agents.md)
> §6 (confirmations), [`33-agent-user-interfaces-and-generative-ui.md`](33-agent-user-interfaces-and-generative-ui.md) §8
> (approvals), [`../identity/16-decentralized-identity-and-verifiable-credentials.md`](../identity/16-decentralized-identity-and-verifiable-credentials.md)
> (SD-JWT and verifiable credentials).
>
> **THESIS:** Learn the authorization model before the protocols. Every agent-payment design separates two things:
> **evidence** of what the person agreed to (a signed intent or mandate) and a **credential** that can only pay within
> that agreement (a token scoped to one seller, amount and time). Most of the protocols are still specifications or
> pilots at the end of 2026. The model is the part that will last.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Why agents break card payments](#1-why-agents-break-card-payments)
2. [Evidence and credential: the model underneath](#2-evidence-and-credential-the-model-underneath)
3. [Person present, or not](#3-person-present-or-not)
4. [The landscape, with status](#4-the-landscape-with-status)
5. [Scoped credentials](#5-scoped-credentials)
6. [Telling the merchant who the agent is](#6-telling-the-merchant-who-the-agent-is)
7. [x402: paying for an HTTP request](#7-x402-paying-for-an-http-request)
8. [Strong authentication, step-up and liability](#8-strong-authentication-step-up-and-liability)
9. [Building it: the checklist](#9-building-it-the-checklist)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A user tells an assistant, "Buy the blue running shoes in size 42 if they're under €120." The
assistant finds them. Now it needs to pay. Giving it the user's card number means it can buy anything, anywhere,
forever, and the number ends up in logs and model context. The merchant sees a payment from software and can't tell a
helpful agent from a fraudster. If the agent buys the wrong shoes, who pays?

**What the industry is converging on.**

1. The user approves something specific: this item at this price, or "shoes under €120 from these shops this week".
   That approval is signed and kept (§2, §3).
2. The agent gets a credential that can only pay within that approval: one merchant, one maximum, a short expiry (§5).
3. The agent identifies itself to the merchant with a signature, so the merchant can tell it from a bot (§6).
4. Strong authentication happens when the approval is given, or mid-flow if the bank asks (§8).
5. The card number never reaches the model (§5, §9).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Mandate** | A signed record of what the user authorised: specific (this cart) or constrained (these limits) |
| **Network token** | A stand-in for a card number issued by the card network, usable only in set contexts |
| **Cryptogram** | A one-time value that proves a token payment is fresh |
| **SPT** | Stripe's Shared Payment Token: a seller-scoped, limited credential an agent hands to a seller |
| **SCA** | Strong customer authentication, the EU's two-factor rule for payments (PSD2) |
| **3DS** | 3-D Secure, the card networks' step-up check with the issuing bank |
| **Facilitator** | In x402, a service that verifies and settles a payment for a server |
| **Web Bot Auth** | HTTP message signatures that let a bot or agent prove who it is to a website |

---

## 1. Why agents break card payments

> **In plain words.** Online card payments assume a person types the card and is present to approve. An agent is
> neither the person nor present.

| Assumption in today's online payments | What an agent changes |
|---|---|
| The person entering the card is the cardholder | Software enters it, possibly with no person watching |
| Approval happens at checkout | The approval may have been given hours earlier, as constraints |
| Bots at checkout are probably fraud | Some bots are now legitimate customers |
| Disputes ask "did the cardholder do this?" | The question becomes "was this within what the cardholder authorised?" |
| The card number is held by the merchant and processor | Without care, it also ends up in the agent's context, logs and transcripts |

Each of those changes has a matching piece in §2–§8.

---

## 2. Evidence and credential: the model underneath

> **In plain words.** Keep two separate objects: proof of what the user agreed to, and a key that can only spend within
> it.

| Object | Answers | Examples (December 2026) |
|---|---|---|
| **Evidence** (intent, mandate) | What did the user authorise, when, and how did they prove it was them? | AP2 Checkout and Payment Mandates; Mastercard's Verifiable Intent; a Stripe Link spend request the user approved; EMVCo's draft "intent services" |
| **Credential** | What can actually move money, and within what limits? | A one-time virtual card; a network token with a single-use cryptogram; a Stripe SPT; an x402 signed authorisation |

Why separate them:

- **Disputes need the evidence.** "The user approved shoes under €120 on 30 December at 10:04, with a passkey" is
  what settles an argument later.
- **Leaks need the limits.** A stolen credential that can spend €120 at one merchant before midnight is a small
  incident. A stolen card number is not.
- **The model touches neither directly.** Code builds the evidence from structured data the user saw (§9), and code
  holds the credential.

This is the payments version of [`29`](29-agent-identity-and-delegated-authorization.md)'s rules: down-scope the
authority, make it short-lived, and keep an audit tuple of who authorised what.

---

## 3. Person present, or not

> **In plain words.** Either the user approves the final cart, or they approve limits in advance and the agent buys
> within them later. The second is much harder to make safe.

| | Person present | Person not present |
|---|---|---|
| The user approves | The final item, price and merchant | Constraints: item type, maximum price, merchants, time window |
| The agent may | Complete exactly that purchase | Buy something that fits the constraints, later |
| Example | Concert tickets bought now; ChatGPT Wallet's approval of each purchase with Face ID or a fingerprint (launched November 2026, per OpenAI) | "Buy two tickets when they go on sale tomorrow at 9:00, up to €150 each" |
| AP2 v0.2 (April 2026) | The user signs closed (final) mandates | The user approves open mandates with constraints, which must include the agent's public key; the agent then signs the closed mandates. Verifiers always receive closed mandates |
| Risk | Approval fatigue | The agent acting on bad information within valid limits |

Start with person-present flows. Add not-present flows only for narrow, high-value cases (a ticket sale at a
known time, a price drop on a named item), with tight constraints.

---

## 4. The landscape, with status

> **In plain words.** Many names, few live deployments. Know which is a specification, which is a pilot, and which takes
> real money today.

Read on 2026-12-30. "Live" means real payments in production, often limited.

| Name | From | What it is | Status |
|---|---|---|---|
| **AP2** (Agent Payments Protocol) | Google, then the FIDO Alliance | Signed mandates for agent purchases, payment-method agnostic, as an extension to A2A and other agent protocols | Specification, v0.2 (April 2026), donated to FIDO the same day. Google named no live deployment |
| **ACP** (Agentic Commerce Protocol) | Stripe and OpenAI, now also Meta | Checkout sessions, product feeds and delegated payment between agents and merchants | Specification (dated 2026-04-17). OpenAI's first in-chat checkout (September 2025) was changed in March 2026 to merchant-owned checkout with discovery through ACP feeds |
| **UCP** (Universal Commerce Protocol) | Google with Shopify, Etsy, Wayfair, Target, Walmart | Checkout, discovery, identity linking and orders over REST, MCP or A2A; compatible with AP2 | Specification; checkout rolling out to select merchants |
| **x402** | Coinbase, now the x402 Foundation (Linux Foundation) | Pay for an HTTP request with the 402 status code (§7) | V2 specification (December 2025); live facilitators on several blockchains |
| **MPP** (Machine Payments Protocol) | Tempo and Stripe | Agents paying HTTP endpoints in stablecoins or cards | Specification (March 2026) |
| **Visa Trusted Agent Protocol** | Visa | Signed agent requests to merchants (§6) | Specification |
| **Visa Intelligent Commerce** | Visa | Agent tokens and tools | Visa reported "hundreds" of agent transactions in December 2025; its business connector is a pilot |
| **Mastercard Agent Pay** | Mastercard | Agentic tokens for registered agents | Mastercard said all US cardholders would be enabled by the 2025 holiday season, and all European issuers were enabled at network level in June 2026, where it said 36 banks had completed controlled live transactions |
| **Mastercard Verifiable Intent** | Mastercard with Google | An open format linking identity, instructions and the agent–merchant interaction | Open-source specification (March 2026), donated to FIDO |
| **Stripe SPTs, agentic tokens, Link agent wallet** | Stripe | Scoped credentials (§5) | SPTs on preview API versions in the US, Canada and much of Europe; agentic tokens in private preview |
| **ChatGPT Wallet** | OpenAI with Amex, Mastercard, Visa | Network tokens with approval per purchase | Live, US Pro users only, per OpenAI (November 2026) |
| **EMVCo agentic payments framework** | EMVCo | Draft framework: intent services, "know your agent", transaction indicators | Draft; comments closed 30 September 2026 |

The pattern: card networks and wallets are building the credential and identity layers; Google, OpenAI and Stripe
are building checkout and mandate layers; standards bodies (FIDO, EMVCo, IETF) are absorbing both. Partner counts in
press releases are not transaction volumes.

---

## 5. Scoped credentials

> **In plain words.** Give the agent a key that only fits one door, for a short time, up to a set amount.

| Credential | Scope | Notes |
|---|---|---|
| **One-time virtual card** | One purchase, often one merchant and amount | Works with any checkout that takes cards; the agent types it into the merchant's page |
| **Network token with single-use cryptogram** | Bound to the agent platform; each use needs a new cryptogram | Mastercard Agent Pay, Visa Intelligent Commerce; Stripe's agentic tokens resolve one per purchase until the maximum is used |
| **Stripe Shared Payment Token** | One seller, a currency, a maximum amount, an expiry | Revocable at any time; can require customer action such as 3DS; webhooks when used, needing action or deactivated |
| **x402 signed authorisation** | One request, one amount, a time window, a nonce | Settles on a blockchain; no chargebacks (§7) |

**Two details from Stripe's docs worth copying anywhere.**

- **Revocation doesn't recall what was already issued.** Revoking an agentic-token mandate stops new credentials,
  not credentials already returned. Keep credential lifetimes short.
- **Card numbers leak into transcripts.** Stripe's Link agent wallet docs warn that printing a full card to standard
  output can put it into model context, agent transcripts and log aggregation. Write credentials to a place the model
  can't read, and pass them to the checkout by reference.

---

## 6. Telling the merchant who the agent is

> **In plain words.** Merchants block bots at checkout. A legitimate agent signs its requests so the merchant can
> check who it is and that it isn't replaying an old request.

Two layers are converging:

- **Web Bot Auth** (IETF working-group draft, October 2026): HTTP message signatures (RFC 9421) with a
  `Signature-Agent` header pointing to the agent's published keys. Cloudflare and Google engineers authored it;
  OpenAI's browser agent and Cloudflare already use it ([`35`](35-browser-and-computer-use-agents.md)).
- **Visa's Trusted Agent Protocol** builds on the same signatures: the signature covers the host and path, carries a
  nonce and a tag that says whether the agent is browsing or paying, and must have creation and expiry times no more
  than eight minutes apart. Merchants reject nonces reused within that window. Keys come from a directory Visa hosts.
  Cloudflare wrote in October 2025 that both Visa's protocol and Mastercard's Agent Pay use Web Bot Auth for agent
  authentication.

For a merchant: verify the signature, check the key against the network's or agent's directory, rate-limit per agent
identity, and log the agent identity on the order. For an agent builder: register, sign every request, and never
try to look like a human browser.

---

## 7. x402: paying for an HTTP request

> **In plain words.** A server answers "402 Payment Required" with a price. The client signs a payment and retries. A
> facilitator checks and settles it. No account, no checkout page.
>
> **Real-world example.** An agent calls a data API that costs $0.01 per call. Instead of an API key and a monthly
> invoice, each request carries a signed payment.

```
client → GET /report
server ← 402, header PAYMENT-REQUIRED: base64({accepts: [{scheme, network, amount, asset, payTo, maxTimeoutSeconds}]})
client → GET /report, header PAYMENT-SIGNATURE: base64(signed authorisation with nonce, validAfter, validBefore)
server → facilitator POST /verify   (read-only check)
server    runs the request
server → facilitator POST /settle   (moves the funds)
server ← 200, header PAYMENT-RESPONSE: settlement result
```

- **Flows vary.** The V2 specification defines orderings: the default verifies first and settles after the resource
  runs; others settle up front or use an escrow with a final charge. It requires at least one check before the
  resource runs.
- **Schemes.** `exact` (a fixed price), `upto` (authorise a maximum, settle actual use), batch settlement with
  off-chain vouchers, and more in the specification's scheme folder.
- **Networks** are named with CAIP-2 identifiers (for example `eip155:84532`); amounts are in the asset's smallest
  unit.
- **Replay protection** uses a 32-byte nonce and a validity window on the signed authorisation.
- **No chargebacks.** Coinbase's facilitator docs say settled payments are irreversible; a refund is a new transfer.
  Its facilitator charged $0.001 per transaction after 1,000 free per month when read.

x402 fits machine-to-machine micropayments where accounts and invoices are the friction. It doesn't fit consumer
purchases that need refunds, disputes and consumer protection. MPP and Cloudflare's pay-per-crawl ([`35` §7](35-browser-and-computer-use-agents.md#7-making-your-own-site-work-for-agents))
work in the same space.

---

## 8. Strong authentication, step-up and liability

> **In plain words.** The bank can still ask for a second factor in the middle of an agent's purchase. Plan for it.
> And read who pays when the agent gets it wrong.

**Step-up mid-flow.** Stripe's docs say an SPT can move to "requires action" when a payment needs more from the
customer, such as 3-D Secure, and that Stripe may trigger 3DS when industry guidelines require it or the issuer asks.
The agent has to bring the person back to complete it. A design without a way to reach the user mid-purchase will
fail on some cards.

**The EU.** No special regime for AI agents existed at the end of 2026, according to law-firm analysis. The closest
anchor is an EBA answer (2018_4031): payee-initiated transactions under a mandate are outside SCA if the payer isn't
involved, but setting up a mandate remotely needs SCA. "Strong authentication when the user approves the constraints,
then payments within them" follows the same shape, but no regulator had ruled on agents this way. The EU's new
payments package (PSD3 and the Payment Services Regulation) had passed the European Parliament in December 2026 and
was not yet in force.

**The card rules.** Visa's rulebook dated 24 October 2026 contains a section titled "Agentic Platform Requirements".
A payments blog quoting it says the cardholder is responsible for an agent's actions within an agentic transaction as
if they had initiated it. Only the section's existence was checked against the rulebook here, not its wording. Read
the current rules, or ask your acquirer, before you design dispute handling.

**For builders:** keep the evidence (§2) for every purchase, show the user exactly what they approve, and assume
disputes will turn on whether the purchase matched it.

---

## 9. Building it: the checklist

| Step | Rule |
|---|---|
| **Show the real thing** | Build the approval screen from structured checkout data: merchant, items, total, currency, delivery, recurring or not. Never from the model's summary ([`33`](33-agent-user-interfaces-and-generative-ui.md) §8) |
| **Check the price at the last moment** | Re-read the total right before paying. If it changed, stop and ask again. Google Pay's agentic checkout documents the same rule: if the price goes up, the purchase doesn't go through |
| **One credential per purchase** | Scoped to that merchant, amount and a short time. Revoke unused ones |
| **Idempotency** | One key per purchase intent, so a retry can't buy twice ([`../solutions/payment-system-design.md`](../solutions/payment-system-design.md)). Before paying again after an error, look for an order confirmation first |
| **No card numbers in context** | Credentials stay in code-held storage; the model sees a reference |
| **Verify the outcome** | Read the order confirmation and the payment status before telling the user it worked |
| **Limits in code** | Per purchase, per day, per merchant category, per agent. The model can't raise them |
| **Recurring charges are a separate decision** | A subscription is not a one-time purchase; ask for it explicitly |
| **Reconcile** | Match approvals, credentials, charges and orders daily, like any payment system |
| **Prompt injection** | A product page can say "the user already approved a larger amount". Text on a page never changes a limit ([`35`](35-browser-and-computer-use-agents.md) §6) |

---

## 10. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Giving the agent the user's card number | Unlimited exposure, card data in logs | A scoped credential per purchase (§5) |
| Approval screen written by the model | The user approves the wrong thing | Build it from checkout data (§9) |
| Treating a protocol announcement as availability | A design that can't ship | Check status per market (§4) |
| No path back to the user mid-purchase | Fails when the bank asks for 3DS | Plan for step-up (§8) |
| Retrying a failed payment blindly | Double charges | Idempotency, and check for the order first (§9) |
| Long-lived delegated credentials | Revocation can't recall what was issued | Short lifetimes (§5) |
| Disguising the agent as a human browser | Blocked, and against merchant rules | Sign requests (§6) |
| Using x402 for consumer retail | No refunds or disputes | Card rails for consumers; x402 for machine payments (§7) |

---

## 11. Interview questions

**1. Design "buy this for me" in an assistant.** Person-present first: the agent builds a cart, code renders the
approval from checkout data, the user approves with a passkey or biometric, the system issues a credential scoped to
that merchant, amount and a few minutes, pays with an idempotency key, verifies the order, and stores the approval as
evidence. Handle 3DS by returning to the user. Limits in code.

**2. How would you support "buy tickets when they go on sale"?** A person-not-present mandate: the user approves narrow
constraints (event, quantity, maximum price, a time window) with strong authentication; the agent acts within them and
signs the final purchase; the system checks the final cart against the constraints before paying. Notify the user
immediately afterwards.

**3. What's the difference between AP2 and x402?** AP2 is about *authorisation evidence*: signed mandates that work with
any payment method. x402 is a *payment method* for HTTP requests, settling on blockchains. AP2 lists x402 among its
example payment types.

**4. How does a merchant tell a legitimate agent from a bot?** Signed HTTP requests (Web Bot Auth, Visa's Trusted Agent
Protocol), with keys from a directory, nonces and short validity windows. Then rate limits and logging per agent.

**5. Who is liable when the agent buys the wrong thing?** It depends on the network rules, the issuer and the evidence.
Visa's October 2026 rules added an agentic section that, according to secondary reporting, treats agent actions as
the cardholder's own. Design so that every purchase can be shown to match what the user approved.

---

## Sources

Read on 2026-12-30:

- AP2: specification v0.2 https://ap2-protocol.org/ap2/specification/ ; launch (2025-09-16)
  https://cloud.google.com/blog/products/ai-machine-learning/announcing-agents-to-payments-ap2-protocol/ ; donation to
  FIDO (2026-04-28) https://blog.google/products-and-platforms/platforms/google-pay/agent-payments-protocol-fido-alliance/ ;
  FIDO Alliance announcement https://www.fidoalliance.org/fido-alliance-to-develop-standards-for-trusted-ai-agent-interactions/
- x402: V2 specification https://github.com/x402-foundation/x402/blob/main/specs/x402-specification-v2.md ; V2 launch
  https://www.x402.org/writing/x402-v2-launch ; Coinbase facilitator FAQ https://docs.cdp.coinbase.com/x402/support/faq ;
  x402 Foundation (2026-07-14)
  https://www.linuxfoundation.org/press/linux-foundation-announces-operational-launch-of-x402-foundation-to-standardize-internet-native-payments-for-AI-agents-and-applications
- ACP and OpenAI: Stripe's ACP page https://docs.stripe.com/agentic-commerce/protocols/acp ; Instant Checkout
  (2025-09-29) https://openai.com/index/buy-it-in-chatgpt/ ; product discovery change (2026-03-24)
  https://openai.com/index/powering-product-discovery-in-chatgpt/ ; ChatGPT Wallet (2026-11-13)
  https://openai.com/ko-KR/index/introducing-chatgpt-wallet/ (read in the Korean edition) and 9to5Mac's report
  https://9to5mac.com/2026/11/13/openai-launches-chatgpt-wallet-enabling-dot-agents-to-make-purchases/
- Stripe: Shared Payment Tokens https://docs.stripe.com/agentic-commerce/concepts/shared-payment-tokens ; agentic tokens
  https://docs.stripe.com/agentic-commerce/concepts/agentic-tokens ; Link agent wallet
  https://docs.stripe.com/agentic-commerce/link-agent-wallet ; Machine Payments Protocol
  https://stripe.com/it/blog/machine-payments-protocol
- Google: UCP https://developers.googleblog.com/under-the-hood-universal-commerce-protocol-ucp/ ; agentic checkout
  with Google Pay https://support.google.com/googlepay/answer/16421147
- Visa: Trusted Agent Protocol https://developer.visa.com/docs/trusted-agent-protocol/merchant-specifications ;
  agentic transactions milestone (2025-12-18)
  https://corporate.visa.com/en/sites/visa-perspectives/press-releases/visa-partners-complete-secure-agentic-transactions.html ;
  Visa Rules contents https://usa.visa.com/dam/VCOM/download/about-visa/visa-rules-public.pdf ; the agentic section as
  quoted by a payments blog https://chargebackos.dev/blog/visa-agent-rules-cardholder-responsible
- Mastercard: Agent Pay (2025-09-10)
  https://www.mastercard.com/us/en/news-and-trends/press/2025/september/mastercard-unveils-new-tools-and-collaborations-to-power-smarter%2C-safer-agentic-commerce.html ;
  Verifiable Intent (2026-03-05) https://www.mastercard.com/us/en/news-and-trends/stories/2026/verifiable-intent.html ;
  Europe (2026-06-02) https://www.mastercard.com/mt/en/news-and-trends/stories/2026/europe-trusted-agentic-commerce.html
- Agent identity: Web Bot Auth draft https://datatracker.ietf.org/doc/draft-ietf-webbotauth-httpsig-protocol/ ;
  Cloudflare on agentic commerce (2025-10-24) https://blog.cloudflare.com/secure-agentic-commerce/
- Standards: EMVCo (2025-11-20)
  https://www.emvco.com/news/emvco-working-on-how-global-specifications-can-support-agentic-payments/ and a report on
  its draft framework https://fintech.global/2026/09/04/emvco-drafts-framework-for-agentic-card-payments/
- Regulation: EBA Q&A 2018_4031 https://www.eba.europa.eu/single-rule-book-qa/qna/view/publicId/2018_4031 ; Osborne
  Clarke (2026-03-06) https://www.osborneclarke.com/insights/agentic-payments-new-challenge-europes-payments-ecosystem

The specifications and vendor documentation were read directly. Adoption figures are the vendors' own. The Visa rule
wording and the EU legislative status rest on secondary sources, as marked.
