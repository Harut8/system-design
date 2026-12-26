# 13 — Money: Banks, Payments and Crypto

> **Prerequisites:** [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md), [`09-identity-and-saas-chains.md`](09-identity-and-saas-chains.md)
> **Feeds into:** [`16-concurrency-configuration-and-change.md`](16-concurrency-configuration-and-change.md), [`solutions/payment-system-design.md`](../solutions/payment-system-design.md)
> **THESIS:** systems that move money rarely lose it through broken cryptography. They lose it because the last component before the money accepts an instruction **without asking
> whether the business ever decided on it**: a payout API that trusts a server's address, a webhook that trusts whoever calls it, a verifier that trusts one source, a signer who can't read what they sign.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [The question every money system must answer](#1-the-question-every-money-system-must-answer)
2. [Case study: C&M Software and Pix, June 2025](#2-case-study-cm-software-and-pix-june-2025)
3. [Case study: payout APIs called from your own server, 2026](#3-case-study-payout-apis-called-from-your-own-server-2026)
4. [Webhooks: when anyone can say "paid"](#4-webhooks-when-anyone-can-say-paid)
5. [Wrong sums: Revolut, Bithumb, Balancer](#5-wrong-sums-revolut-bithumb-balancer)
6. [Wrong approvals: KelpDAO, Drift, Binance](#6-wrong-approvals-kelpdao-drift-binance)
7. [Breaking the chain](#7-breaking-the-chain)
8. [Detecting it](#8-detecting-it)
9. [Check your own app](#9-check-your-own-app)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A company's cashier pays out envelopes. The rule is: *pay anyone who comes through the staff door with a filled-in form.*

A thief doesn't need to break the safe. They need to get through the staff door once. After that, their forms look like all the others, because the cashier never
checks the form against the list of payments the company decided to make.

There are other ways to lose:

- Someone phones and says "the customer has paid, send the goods", and nobody checks who is calling.
- The cashier rounds each payment up by a cent, and somebody comes back a million times.
- The director signs a paper in a language they can't read.

All four are in this chapter, with real amounts. The best single defense is dull: **the cashier keeps their own list of decided payments, and has a limit per hour.**

---

## 1. The question every money system must answer

Before money moves, some component should be able to answer: **which business decision does this transfer belong to, and has it been used already?**

| What the last component usually checks | What that proves | What it doesn't prove |
|---|---|---|
| The API key is valid | Someone holds the key | That it's you |
| The call comes from an allowed IP address | It came from your server | That your server is still yours |
| The signature is valid | The message wasn't changed | That the amount is right for this order |
| Three people approved | Three people pressed a button | That they saw what they approved |
| The transfer balances | Debits equal credits | That the money existed |

Each row on the right is an incident below. None of these checks is useless. Each one answers a smaller question than people assume.

---

## 2. Case study: C&M Software and Pix, June 2025

> **30 June 2025, early morning.** Money was drained from the reserve accounts of six financial institutions at Brazil's central bank within hours. Reported losses run from about $100 million to
> R$800 million (about $140 million). According to C&M and the police, no software flaw was used.

Pix is Brazil's instant payment system. Smaller institutions connect to it through approved technology providers. C&M Software was one.

| Link | Detail |
|---|---|
| 1 | An employee of the provider was approached and **sold their credentials**, reportedly for around R$15,000 (about $2,700; figures vary). They then ran commands on request |
| 2 | Those credentials reached the systems that send payment orders **on behalf of the client banks** |
| 3 | Fraudulent Pix orders went out in the banks' names. To the central bank they came from the usual provider in the usual form |
| 4 | It happened in the early hours, over about three hours |
| 5 | Part of the money was moved into crypto quickly |

The ratio is what to remember: a few thousand dollars for access to over a hundred million. When one person's access is worth that much, **background checks and training aren't a control**. The design has to assume that one person is bought.

| Link | Control |
|---|---|
| 1 | No single person can send payments: two people from different teams, with the approval enforced by the system |
| 2 | The provider can't sign **as** the bank: each bank holds its own signing key, and the provider only transports |
| 3 | Each bank compares outgoing orders with its own ledger, in near real time |
| 4 | Limits per hour and per time of day, on the receiving side |

If you are the bank here, note where you stood: your own systems weren't touched. Your provider was the link, as in [chapter 09](09-identity-and-saas-chains.md).

---

## 3. Case study: payout APIs called from your own server, 2026

> **9 October 2026.** India's CERT-In published advisory CIAD-2026-0046, rated critical, on attackers misusing payout APIs at lenders and other financial companies. Later that month, a Hyderabad lender was reported to have lost over
> Rs 3.3 crore (roughly $400,000) in **183 transfers to 52 accounts in 87 minutes**.

The pattern in the advisory:

| Link | Detail | What was "secure" about it |
|---|---|---|
| 1 | An internet-facing application is compromised, by any route | – |
| 2 | The attacker finds the **payment gateway or bank API credentials** in its configuration | The key was never in the source code |
| 3 | They call the payout API **from the compromised server itself** | IP allowlisting passes |
| 4 | The calls skip the application: no loan, no identity check, no beneficiary check | All the checks existed, in the application |
| 5 | Transfers leave quickly, to many accounts | Each was under the limit |

Link 4 is the lesson. The loan checks were in the *front* of the system and the money was at the *back*, connected by a key. Whoever has the key doesn't need the front.

**The fix is structural.** Take the payout key out of the web application:

```
web app ──writes──▶ payout_requests (pending)
                          │
                          ▼
                 payout service  ── holds the only key, no inbound internet
                 1. finds the approved loan/refund this request belongs to
                 2. checks: beneficiary verified, not paid before, amount equal
                 3. checks: hourly and daily totals
                          │
                          ▼
                      bank API  ── with its own limits, set at the bank
```

The web application can now *ask*. A stolen web server can also ask, but only for payouts that match an approval that already exists. That is worth nothing if the same web application can also create approvals, so **the approval must be written by something else**: another service, or a person logged in to another system.

Set the limits at the bank as well. A limit in your own code disappears with your server.

---

## 4. Webhooks: when anyone can say "paid"

Your payment provider tells you about a payment by calling a URL. That URL is public. If your handler believes the message, anyone can order goods and announce their own payment.

These are all WooCommerce payment plugins, from 2026 advisories. The same mistakes occur in hand-written handlers:

| Plugin | The mistake | In one line |
|---|---|---|
| iPaymu, CVE-2026-0656 | No verification of the caller at all | The check was never written |
| Paidy (Japanized for WooCommerce), CVE-2026-1305 | The permission check returned **true when the signature header was missing** | "No signature" is treated as "fine" |
| Payment Plugins for Stripe, CVE-2026-12654 | An **empty webhook secret** still allowed order changes | Not configured means open |
| Paymob, CVE-2026-87978 | One branch of the handler skipped the check | Three doors, two locks |
| Redsys, CVE-2026-5050 | The signature was computed and **never compared** | It looks right in review |

[Chapter 22](22-api-keys-internal-secrets-and-webhooks.md) covers webhooks in general, for receivers and senders. All fail in the same direction: **when something is missing, the answer is yes.** Even a perfect signature check leaves three questions open. This handler from [`payment_webhook.py`](https://github.com/Harut8/system-design/blob/main/security/labs/payment_webhook.py) answers them:

```python
def verify(secret, header, body, now):
    if not secret:  # HMAC with an empty key is something anyone can compute
        raise RuntimeError("webhook secret is not configured")
    if not header:
        raise Rejected("no signature")
    ...
```

```python
# The unique key makes a repeated delivery a no-op, also when two arrive together.
if db.execute("INSERT OR IGNORE INTO events VALUES (?)", (event["id"],)).rowcount == 0:
    ...
# A valid signature says who sent it, not that this order was paid in full.
paid = db.execute(
    "UPDATE orders SET state='paid' WHERE id=? AND state='pending' AND amount=? AND currency=?",
    (event["order"], event["amount"], event["currency"]),
).rowcount
```

```
no signature          refused: no signature
secret not configured refused: webhook secret is not configured
paid 1 cent           needs review
correct               paid
delivered again       duplicate
```

- **Was this delivered before?** Providers retry, so duplicates are normal, and two can arrive at the same moment. A unique key in the same transaction handles both.
- **Is it the right amount and currency?** A genuine, signed event for one cent is still a genuine event.
- **Which body did you verify?** Verify the raw bytes, then parse those bytes. Frameworks that parse first and serialize again break signatures, and the usual "fix" is to switch the check off.

The safest pattern for large amounts: treat the webhook as a *hint*, and ask the provider's API for the payment's state before you ship.

---

## 5. Wrong sums: Revolut, Bithumb, Balancer

No access was stolen in these three. The system did what it was told.

**Revolut, 2022 (reported July 2023).** The Financial Times, citing unnamed sources, described a mismatch between Revolut's US and European systems: some **declined** transactions were **refunded**, with Revolut's own money. Groups made large purchases
meant to be declined, then withdrew the refund. About $23 million went out and roughly $20 million wasn't recovered. A partner bank noticed first, because it held less cash than expected. Revolut declined to comment.

*The bug class:* two systems with a different idea of the same state. In one, "declined" means nothing was taken. In the other, it triggers returning what was taken.

**Bithumb, February 2026.** In a promotion worth about 2,000 won per winner, the payout unit was entered as **BTC instead of won**. Accounts were credited with 620,000 BTC in total, while the exchange held about 46,000. Bithumb reported recovering 99.7%, though some had already been sold.

*The bug class:* a ledger that lets you credit what doesn't exist, and an input where the unit is a dropdown. Nothing compared the total with the campaign budget or with the reserves.

**Balancer V2, 3 November 2025.** Between $94.8 million and $128 million (sources differ) was taken from pools of a well-known, **repeatedly audited** protocol. One scaling function rounded in the wrong direction. For a normal trade the error is a fraction of nothing. The attacker first
pushed balances down to a few units, where rounding is a large *percentage*, and then combined many operations in one transaction.

You can reproduce the principle in [`mixups.py`](https://github.com/Harut8/system-design/blob/main/security/labs/mixups.py). One unit of B is worth 150 of A, and we convert one A at a time:

```
round up: paid 15000 A, received 15000 B, fair value 100 B
round down: paid 15000 A, received 0 B, fair value 100 B
```

Three rules cover most of this:

1. **Integers in the smallest unit**, with the currency stored next to the amount. No floating point.
2. **Say who gets the remainder**, and make it the house, in *every* direction of the conversion. Rounding down everywhere is wrong too: it depends on whether you are paying or charging.
3. **State the invariant and test it with random sequences:** no series of operations leaves a customer with more than one equivalent operation would have. Property-based testing finds this; example-based tests don't, because nobody writes the example with a balance of 8.

---

## 6. Wrong approvals: KelpDAO, Drift, Binance

[Chapter 11](11-cloud-control-plane-and-names.md) covers Bybit, where signers saw a false screen. Attackers have continued along that line.

**KelpDAO, 18 April 2026: about $292 million.** The bridge released tokens when an outside *verifier* confirmed that matching tokens had been locked on the other side. By LayerZero's account:

| Link | Detail |
|---|---|
| 1 | A LayerZero developer was tricked into cloning a malicious repository, about six weeks earlier |
| 2 | The attackers reached two internal nodes the verifier read from, and made them **lie only about chosen data** |
| 3 | They then overloaded the healthy external node, so the verifier **failed over** to the compromised ones |
| 4 | The configuration needed **one verifier of one**, so a single false confirmation released the money |

The two companies disagree about who approved the one-of-one setup. For you, link 3 matters most. Failover was built for reliability, and it let the attacker *choose* the data source by breaking the others. When sources disagree or disappear, a component that approves money should **stop**, not pick what's left.

**Drift Protocol, 1 April 2026: about $285 million.** By one published analysis, attackers spent about six months building trust with the team, including in person. Signers approved transactions in advance whose contents they couldn't read, in a form that **stays valid
until used**. On the day, a worthless token with an artificial price became accepted as collateral. Then 31 withdrawals took about 12 minutes.

*Two lessons:* an approval needs an expiry and readable contents. And a new collateral type with no trading history, a full-size limit and no delay is a decision nobody should be able to make in one step.

**Binance, 29 October 2026: about $6.3 billion by the company's figure.** Everything here comes from **preliminary** findings and may change. The company describes a DevOps engineer's laptop compromised through fake recruitment interviews, access through internal AI tooling to a service container, and
then *valid signing requests* that abused a delegation feature. No key is reported to have leaked. The key was split among several parties, as is considered best practice, and the parties signed what the authorized service asked for. The FBI attributes it to North Korea, which denies it.

If this holds up, it's this chapter's thesis at the largest scale so far: **protecting the key isn't the same as protecting the use of the key.** A key that can't be stolen still signs for whoever controls the service that's allowed to ask.

---

## 7. Breaking the chain

| Control | Would have affected |
|---|---|
| **The paying component checks each payment against an approved record it didn't write itself** | C&M, payout APIs, Binance (on preliminary facts) |
| **Limits by amount, count and time, enforced beyond your own server** | C&M, payout APIs, Drift |
| **Fail closed: missing signature, secret, source or quorum means no** | Webhooks, KelpDAO |
| **Idempotency key plus amount and currency checked** | Webhooks, Revolut |
| **Money can't be created: credits need a funded source account** | Bithumb, Revolut |
| **Delay for unusual requests** (new beneficiary, new asset, large sum) with a notice to people | Payout APIs, Drift, Bithumb |
| **Approvals that are readable, independent and expire** | Drift, Bybit |
| **More than one independent verifier** | KelpDAO |
| **A stop button someone can press at 4 a.m.**, rehearsed | All of them |

The last row is cheap and often missing. C&M took hours, the Hyderabad lender 87 minutes, Drift 12. Only an **automatic** limit is fast enough for the last one.

---

## 8. Detecting it

| Signal | Why it works |
|---|---|
| **Payout at the bank without a matching record in your system** | Catches everything that bypasses the application, whatever the route |
| Payouts per minute, new beneficiaries per hour | 183 transfers to 52 accounts is obvious on a chart |
| Total credited by a campaign against its budget | Bithumb, within one row |
| Refunds without a matching capture | Revolut |
| Orders marked paid that the provider doesn't know | Forged webhooks |
| Money movement outside working hours | C&M |

The first is **reconciliation**. Accountants do it daily or monthly. As a security control it should run every few minutes, use the bank's data rather than your own log, and be able to stop payouts.

---

## 9. Check your own app

**Where this appears if you aren't a bank:** order and subscription webhooks, refunds, gift cards and loyalty points, marketplace payouts, credits for API usage, referral bonuses, and any "send money" key in an environment variable.

**1. Who can move money?** Find the keys:

```bash
grep -rnE 'sk_live_|rk_live_|PAYOUT|PAYMENT_SECRET|RAZORPAY|ADYEN|WISE_|BANK_API' --include='*.env*' --include='*.y*ml' --include='*.tf' --include='*.py' --include='*.ts' .
```

For each: which processes have it, and can it *send* money, or only receive? Many providers offer restricted keys. A web server should have one that can't create payouts.

**2. Attack your own webhook**, on staging:

```bash
curl -i -X POST https://staging.example.com/webhooks/payments -H 'content-type: application/json' -d '{"id":"test","type":"payment.succeeded"}'
```

It must be refused. Then unset the secret in a test environment and repeat: the app should **fail to start**, or answer with a server error. A `200` there is the Stripe plugin bug.

**3. Replay a genuine event twice**, and once more with 20 copies in parallel. One credit.

**4. Run the sums backwards.** Convert, refund in parts, convert back. Buy with a coupon and refund at full price. Try a quantity of `-1`, `0`, `0.001`. If a customer can end with more than they started, a script will do it a million times.

**5. Checklist**

- [ ] The payout key isn't on any server that answers the internet
- [ ] The payout component checks an approval that the web application can't create
- [ ] Limits are set at the bank or provider too, not only in code
- [ ] The app won't start without a webhook secret
- [ ] Webhooks check signature on raw bytes, age, repeat, amount and currency
- [ ] Amounts are integers with a currency
- [ ] Credits come from a funded account in the ledger, so a promotion has a budget
- [ ] Bank data is reconciled automatically within minutes, and a mismatch pages someone
- [ ] Two people can stop all payouts, and have tried it

**Fix in this order:** webhook verification (hours) → limits at the provider (a form) → reconciliation alert (days) → separate payout service (weeks).

---

## 10. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| "Only our IP can call the payout API" | The attacker is on that IP | Check the business record |
| Skipping verification when the secret is empty | Production is one missing variable from open | Refuse to start |
| Trusting the amount in the browser's redirect | The customer controls it | Webhook, then ask the API |
| Fraud checks in the web layer only | The key goes around them | Check next to the money |
| `if amount > limit: require_approval` only | 183 transfers under the limit | Limits on totals over time |
| Failover for a component that approves money | Attackers choose the source by breaking the rest | Stop and page |
| Treating an audit as proof | Balancer was audited several times | Invariants, limits, monitoring ([chapter 15](15-kernel-runtimes-and-libraries.md) §7) |

---

## 11. Interview questions

**Q1. Your payout API is protected by a secret key and an IP allowlist. The web server is compromised. What stops the attacker?**
Nothing: both checks prove only that the call came from your server. Move the key to a service that isn't reachable from outside and that matches each payout to an approved record created elsewhere, and set limits at the bank.

**Q2. A webhook signature is valid. What else must you check?**
That it's recent, not already processed, refers to a pending order, and matches the amount and currency. And verify the raw bytes you later parse.

**Q3. How can rounding cost millions?**
If the remainder goes to the customer, every operation gives away less than one unit. At normal sizes that's invisible. With tiny balances the error is a large percentage, and a script can repeat it. Round for the house on both sides and test the invariant on random sequences.

**Q4. A company used multi-party signing, no key leaked, and the money is gone. How?**
The signers sign what an authorized service requests. If that service is compromised, the requests are valid. The signers, or a policy engine in front of them, must evaluate the transaction independently: destination, amount, rate.

**Q5. Why can failover be a vulnerability?**
It lets an outsider influence which source is used. If a lower-trust or compromised source becomes active when others are down, a denial-of-service attack is a way to select it. Decisions about money need agreement between sources and should stop without it.

---

## Sources

- C&M/Pix: [The Record](https://therecord.media/brazil-police-arrest-worker-theft), [Insurance Journal/Reuters](https://www.insurancejournal.com/news/international/2025/07/03/830242.htm), [LACNIC analysis (PDF)](https://blog.lacnic.net/wp-content/uploads/2025/08/multi-million-dollar-attack-on-the-brazilian-financial-system.pdf)
- Payout APIs: [CERT-In CIAD-2026-0046](https://www.cert-in.org.in/s2cMainServlet?pageid=PUBVLNOTES02&VLCODE=CIAD-2026-0046), [the Hyderabad case (Siasat)](https://www.siasat.com/hyderabad-nbfc-loses-rs-3-3-crore-in-87-minute-cyberattack-3562826/), [other lenders](https://rmaindia.org/hackers-target-nbfc-payout-apis-304-fraudulent-transactions-reported-across-three-financial-institutions/)
- Webhooks: [CVE-2026-0656](https://nvd.nist.gov/vuln/detail/CVE-2026-0656), [CVE-2026-1305](https://www.sentinelone.com/vulnerability-database/cve-2026-1305/), [CVE-2026-12654 (Wordfence)](https://www.wordfence.com/threat-intel/vulnerabilities/wordpress-plugins/woo-stripe-payment/payment-plugins-for-stripe-woocommerce-407-missing-authorization-to-unauthenticated-arbitrary-order-status-modification-via-empty-webhook-secret), [CVE-2026-87978](https://nvd.nist.gov/vuln/detail/CVE-2026-87978), [CVE-2026-5050](https://nvd.nist.gov/vuln/detail/CVE-2026-5050)
- Revolut: [Irish Times/FT](https://www.irishtimes.com/business/2023/07/10/revoluts-us-payment-flaws-allowed-thieves-to-steal-182m)
- Bithumb: [Cointelegraph](https://cointelegraph.com/features/how-a-bitcoin-promotion-error-triggered-a-regulatory-reckoning-in-south-korea)
- Balancer: [Balancer post-mortem](https://medium.com/balancer-protocol/nov-3-exploit-post-mortem-51dcbeb6b020), [Trail of Bits](https://blog.trailofbits.com/2025/11/07/balancer-hack-analysis-and-guidance-for-the-defi-ecosystem/), [OpenZeppelin](https://www.openzeppelin.com/news/understanding-the-balancer-v2-exploit)
- KelpDAO: [LayerZero incident report (PDF)](https://layerzero.network/publications/kelpdao-incident-report.pdf), [Kelp's position, CoinDesk](https://www.coindesk.com/web3/2026/05/05/kelp-claims-that-layerzero-approved-the-setup-it-blamed-for-usd292-million-bridge-hack)
- Drift Protocol: [Nexus Mutual report](https://nexusmutual.io/blog/drift-protocol-incident-report)
- Binance (preliminary): [first update](https://www.binance.com/en/square/post/384328127385979), [findings](https://www.binance.com/en/square/post/384336744180903)
