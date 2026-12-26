# 27 — Abuse and Exhaustion: Correct Requests, Too Many or Too Clever

> **Prerequisites:** [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md), [`13-money-banks-payments-and-crypto.md`](13-money-banks-payments-and-crypto.md)
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md)
> **THESIS:** some attacks contain no invalid request. Each one is permitted, but they cost you more than the sender, or lead to a combination nobody thought of. The protection is arithmetic: **what does one request cost, who pays, and what stops the thousandth?** Every limit you don't choose is chosen by your machine, your budget, or an attacker.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [One line of text: Cloudflare and Stack Overflow](#1-one-line-of-text-cloudflare-and-stack-overflow)
2. [Small input, large work](#2-small-input-large-work)
3. [Holding instead of flooding](#3-holding-instead-of-flooding)
4. [When the bill is the damage](#4-when-the-bill-is-the-damage)
5. [Business logic: every step valid, the result wrong](#5-business-logic-every-step-valid-the-result-wrong)
6. [Numbers and time](#6-numbers-and-time)
7. [Bots](#7-bots)
8. [Limits that work](#8-limits-that-work)
9. [Breaking the chain](#9-breaking-the-chain)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A restaurant offers: "Eat as much as you like, €20." Nearly everyone behaves. Then one guest comes with ten boxes and fills them. *Nothing they did was forbidden.*

Another reserves every table under different names and doesn't come. Another orders the dish that keeps the kitchen busy for an hour, a hundred times. Another discovers that the birthday discount can be used daily.

No lock helps here, since the door is open for guests. What helps is **deciding in advance**: how much per guest, how long may a reservation wait, which dish is only made with a deposit, how often is a birthday.

Software has more of these offers than people think. "Forgot password" sends an SMS that costs money. "Search" keeps the database busy. "Upload" starts a conversion. *Each button is an order to the kitchen.*

---

## 1. One line of text: Cloudflare and Stack Overflow

**Stack Overflow, 20 July 2016.** A post contained about 20,000 spaces in a comment line. It appeared on the home page. A pattern meant to remove spaces at the *end* of a line tried again at every space, counted to the end, failed, and started at the next one. The site was down for 34 minutes. Nobody had attacked it.

You can measure this in ten lines ([`limits.py`](https://github.com/Harut8/system-design/blob/main/security/labs/limits.py)). The pattern is `\s+$`, the text is spaces followed by an `x`:

```
5   5000 spaces: pattern    56.0 ms, rstrip 0.0011 ms
5  10000 spaces: pattern   222.3 ms, rstrip 0.0008 ms
5  20000 spaces: pattern   899.0 ms, rstrip 0.0011 ms
```

**Twice the text, four times the work.** Other patterns *double with each character*: nested repetition such as `(a+)+$`. This is called ReDoS.

**Cloudflare, 2 July 2019.** A new rule in the web application firewall contained such a pattern. It was deployed worldwide at once. All processors that handled web traffic were at 100%, and much of the internet showed error 502 for 27 minutes. *The protection became the attack.* Later, Cloudflare moved to engines that guarantee a time proportional to the text.

What to do:

1. **Limit the length before the pattern.** An email address has at most 254 characters.
2. **An engine without backtracking** (RE2, Rust `regex`, Go) for patterns applied to foreign text, and always when *customers* write the pattern.
3. **A function instead of a pattern**: `rstrip`, `split`, a real parser.
4. **A time limit** where the engine has one (.NET, Ruby 3.2+, Java with help).

---

## 2. Small input, large work

| Place | Small | Large |
|---|---|---|
| **Pages** | `?limit=1000000` or `?page=99999` | Whole table; an offset is counted row by row |
| **Search** | `*a*`, 50 filters, sort by a field without an index | Full scan |
| **JSON, XML** | 100,000 nested brackets; entities that refer to each other | Stack or memory |
| **GraphQL** | Friends of friends | [chapter 24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| **Archive, picture, PDF** | Kilobytes | [chapter 25 §3](25-files-and-documents.md#3-archives-names-that-climb-files-that-grow) |
| **Password hash** | A password of 1 MB, or 1,000 logins at once | [chapter 20](20-checking-passwords.md) |
| **Lists of actions** | One request, 10,000 items | 10,000 emails |
| **Jobs** | One click "export everything" | Queue blocked for all |
| **Things that trigger things** | A webhook whose receiver changes the object, which triggers a webhook | A loop, running forever |

Rules, by effect: a **maximum for everything** (body, depth, page size, items, characters), enforced by the framework *before* parsing. **Cursor instead of offset.** A **time limit that reaches the database** (`statement_timeout`). Without it, the user gives up, and the query goes on. **Cost before execution** for expensive things, and a separate small pool for them, so that exports don't block logins. For each tenant, a **share of the queue**.

---

## 3. Holding instead of flooding

A connection costs memory, even if nothing happens on it. *Slow* attacks send one byte every few seconds, and occupy all places with a single computer. Live connections (WebSocket, SSE) are the same by design.

**Rapid Reset, CVE-2023-44487.** HTTP/2 permits many requests over one connection, but only 100 open at once. The attackers *cancelled* each immediately. It no longer counted, but the server had already started working. Google measured **398 million requests per second**, more than five times the previous record. In 2025, **MadeYouReset** (CVE-2025-8671) turned it around: the client provokes an error, so that the *server* cancels. The counter had only looked at cancellations by the client.

> **Count work begun, not work open.** That applies to your own job limits too: whoever can start and cancel endlessly has no limit.

For applications: put a proxy or CDN with current versions in front, set time limits for header, body and idle, limit connections *per user*. And make sure the origin server can't be reached past the CDN ([chapter 28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it)).

**You can do it to yourself.** After its outage in June 2025, Google wrote that restarted instances of Service Control had hit the database simultaneously, *without a randomized delay*. That prolonged the recovery. Each client you write should wait longer after each failure, with chance, and with a maximum number of attempts.

---

## 4. When the bill is the damage

Your cloud grows with the load. *So does the invoice.*

**SMS.** Fraudsters earn a share when text messages go to certain expensive numbers. They only need a form that sends a code to *any* number. At the end of 2022, Twitter's owner put the loss at about **$60 million a year**. ("SMS pumping", see also [chapter 08](08-passkeys-otp-and-login-flows.md).)

**AI.** In February 2026, a small team was billed **$82,314 for two days**, having normally paid $180 a *month*. The key had been stolen ([chapter 22 §3](22-api-keys-internal-secrets-and-webhooks.md#3-api-keys-you-received-beyondtrust-sourcegraph-google)). It works without theft too: *your own public chat* is a free AI for anyone who asks it other questions.

**The rest:** maps, address checks, email, translation, serverless functions, outgoing traffic, storage nobody deletes, logs billed by volume.

1. **Know the price** per call of each paid function reachable from outside. The most expensive one without login is your risk number one.
2. **A hard stop**, not only an email. *Budget alerts at cloud providers often don't stop anything.* Your own counter in front of the provider does: per user, per day, total.
3. **SMS:** list of countries you serve, few per number and per device, a check for real people before sending, pause for a prefix when many codes are requested and few entered. Better: passkeys or an app.
4. **AI:** maximum length in and out, budget per user, login before use, cheap model first.
5. **Spend before you work.** Otherwise 100 parallel requests each see "still €1 left":

```python
class Budget:
    def spend(self, cost=1):
        if cost < 0 or cost > self.left:
            raise Refused("budget")
        self.left -= cost
```

In production this has to be *one atomic step* in the database or Redis ([chapter 04 §5](04-access-control-logic-and-races.md#5-races-the-check-was-true-a-millisecond-ago)).

---

## 5. Business logic: every step valid, the result wrong

No scanner finds these, because technically nothing is wrong. From the archive:

| Report | What was forgotten |
|---|---|
| **Semrush** [771694](https://hackerone.com/reports/771694) | A *negative quantity* makes the shopping basket cheaper |
| **Stripe** [1328278](https://hackerone.com/reports/1328278) | Paying with an *archived* price |
| **Stripe** [1849626](https://hackerone.com/reports/1849626) | One fee discount, redeemed many times. $5,000 |
| **Reverb** [759247](https://hackerone.com/reports/759247) | One gift card, redeemed several times at the same moment |
| **Zomato** [511044](https://hackerone.com/reports/511044) | Changed plan number, free membership |
| **InnoGames** [509629](https://hackerone.com/reports/509629) | Reward for confirming an email, collected endlessly. $2,000 |

**Seven questions** for each process with value in it:

1. **Whose number is it?** Price, discount, total, currency, tax: the server calculates it. The client sends *product and quantity*.
2. **Is it a sensible number?** Whole, from 1 to a maximum. Not negative, not 0.5, not `1e9`.
3. **Which step follows which?** Write down the permitted transitions, *forbid all others*. "Refund" only from "paid", and only up to the paid amount *minus* earlier refunds.
4. **Twice? At the same time?** One line in the database with a unique constraint, or an idempotency key ([chapter 13](13-money-banks-payments-and-crypto.md)).
5. **Backwards?** Buy, receive points, return: are the points gone? Free trial, cancel, new account?
6. **What's held, and for how long?** Seats, stock, appointments: reservation costs nothing, so it's used against you. Short time limit, number per person, deposit where scarce.
7. **What if someone is on both sides?** Referring yourself, reviewing yourself, approving your own request. Check the *person*, payment method and device, not only the account.

```python
ALLOWED = {
    "created": {"paid", "cancelled"},
    "paid": {"shipped", "refunded"},
    "shipped": {"returned"},
    "returned": {"refunded"},
}
```

```sql
UPDATE orders SET status = 'refunded' WHERE id = $1 AND tenant_id = $2 AND status IN ('paid', 'returned');
-- 1 row: done. 0 rows: someone was faster, or it wasn't permitted
```

Check and change are *one* statement. A second click finds 0 rows.

**Idempotency keys** make repeating safe: the client sends a random key with the order, and the same key again returns the *first answer* instead of a second payment. Three details are often missing. From the lab:

```
6 acme, key k1, 50: payment 1
6 acme, key k1, 50: payment 1
6 globex, key k1, 50: payment 2
6 acme, key k1, 9000: refused: key was used for another request
```

- **The key belongs to a tenant.** Otherwise one customer receives another's answer by using the same key.
- **It belongs to one request.** Store a hash of the content. A different amount with the same key is an error, not a repetition.
- **Key and effect are saved in one transaction.** If the key is stored first and the payment fails, the customer can never pay. If it's stored afterwards, two simultaneous requests both pay. When the effect lies with *another* company, pass your key on to them.

---

## 6. Numbers and time

- **Money is a whole number of cents** plus a currency, or a decimal type. `0.1 + 0.2` isn't `0.3` in floating point. Currencies have 0, 2 or 3 decimals. **Rounding has a direction**: whoever rounds in the customer's favour loses the difference per transaction, times a million. Balancer lost over $100 million to a rounding error ([chapter 13](13-money-banks-payments-and-crypto.md#5-wrong-sums-revolut-bithumb-balancer)).
- **Large numbers.** JavaScript is exact only up to 2^53. An ID from another system arrives changed, perhaps as *somebody else's* ID. Send large IDs as text. `quantity × price` may exceed a 32-bit field.
- **`NaN` and infinity** pass careless checks: `nan > 100` is false, and so is `nan < 0`. Python's `json` accepts `NaN` by default.
- **Reading numbers.** `1.234` is one thousand in Germany and just over one in the US. Accept one format at the interface.
- **Time:** store in UTC, use the *server's* time, and for "today" say in which zone. "One per day" with the *client's* zone lets them choose among zones up to 26 hours apart. Days with 23 and 25 hours exist. For durations use a monotonic clock.
- **`>` or `>=`:** is a code valid for 10 minutes still valid at 10:00? Test the limit value itself.

---

## 7. Bots

Bots aren't an attack class, but the *engine* of many: trying known passwords, collecting data ([chapter 24 §1](24-apis-graphql-and-live-connections.md#1-case-studies-dell-t-mobile-trello)), buying up tickets, false sign-ups, testing stolen cards with small amounts.

| Measure | Stops | Doesn't stop |
|---|---|---|
| Limit per IP address | Beginners | Thousands of home connections for rent |
| CAPTCHA | Some | Solving services, today AI. *Costs you real customers* |
| Device and behaviour signals | Many | Well-made browsers |
| **Price** (login, confirmed phone, deposit, waiting time) | Whatever becomes uneconomical | Whoever earns more |
| **Less value** (coarser data, fewer results, points later) | The motive | — |

The last two are the most durable. **Ask what the bot earns, and take that away**, instead of recognizing the bot. For scarce goods: a draw instead of a race. For card testing: no payment without a basket and an account, and few failures per device.

---

## 8. Limits that work

**Along which axis?** One limit alone always has a way around it. So combine: per account (stops the one), per target (*login attempts on Ann's account*, wherever from), per IP or network, and **global for the expensive action** (stops all together).

**What does it count?** Attempts, objects, cost. Not only requests.

**What happens then?** `429` with `Retry-After`. For login no permanent block, because then *anyone can lock Ann out*: delay, or a second factor.

**Where?** At the edge roughly, against volume. In the application precisely, because only there is it known what an action costs. And if the counter fails? Decide per function ([chapter 16 §5](16-concurrency-configuration-and-change.md#5-fail-open-or-fail-closed)): reading may continue, sending SMS stops.

**A limit on concurrency** is often more useful than one on speed: "3 exports at a time" needs no estimate of how long they take.

---

## 9. Breaking the chain

| Control | Would have cut |
|---|---|
| Maximum length and page size before processing | Stack Overflow, §2 |
| Engine with guaranteed time | Cloudflare |
| Step-by-step deployment | Cloudflare, Google |
| Count begun work | Rapid Reset |
| Atomic budget with a hard stop | SMS, AI bill |
| Transitions as a list, check and change in one statement | §5 |
| Server calculates prices | Semrush, Zomato, Stripe |
| Waiting time with chance | Recovery after outages |

---

## 10. Detecting it

| Signal | Points to |
|---|---|
| Processor at the limit, *number of requests normal* | One expensive input |
| The slowest 1% become slower, the median doesn't | The same, early |
| Codes sent versus codes entered falls, above all for one country | SMS fraud |
| Costs per hour against the same hour last week | §4. *Daily is too late:* $82,000 took two days |
| Refunds per customer, discounts per order, orders of 0 | §5 |
| **Books that don't balance**: payments ≠ orders ≠ deliveries | The best detector for logic errors. Nightly |
| Many new accounts, one device or payment method | Trial and referral abuse |
| Many small failed payments | Card testing |

---

## 11. Check your own app

**Patterns with nested repetition:**

```bash
grep -rnE '\([^()]*[+*][^()]*\)[+*]' --include='*.py' --include='*.ts' --include='*.js' --include='*.rb' --exclude-dir=node_modules . | grep -iE 're\.|regex|RegExp|\.match|\.test|\.replace'
```

**Outgoing calls without a time limit** (Python's `requests` waits forever by default):

```bash
grep -rnE 'requests\.(get|post|put|patch|delete)\(' --include='*.py' . | grep -v timeout
```

**Does the database stop?** `0` means never:

```sql
SHOW statement_timeout;
```

On **staging**:

- [ ] `limit=1000000`, `limit=-1`, a body of 50 MB, 100,000 opening brackets
- [ ] Each text field with 100,000 spaces. Response time?
- [ ] Quantity `-1`, `0`, `0.5`, `1e9`, `"NaN"`, and a changed price in the body
- [ ] Every step of the order out of order, and each twice at the same moment
- [ ] Discount: twice, after cancellation, in two baskets, by a second account
- [ ] 50 codes to 50 numbers from one device. What did it cost?
- [ ] A list of all paid services with price, limit and *who gets woken up*
- [ ] Block the counter service. What's still possible?

**Fix in this order:** hard stop for paid functions → prices and quantities on the server → maximum sizes → time limits up to the database → transitions and uniqueness → patterns → bots.

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| "The cloud scales" | The bill does too | Budget with a stop |
| Budget alert by email | Arrives on Monday | Your own counter |
| Limit only per IP address | Rented addresses | Several axes |
| Blocking an account after 5 attempts | Attackers block customers | Delay |
| Total from the client | They choose it | Calculate |
| Read status, check, write | Two at once | One statement |
| Retry immediately, forever | You attack yourself | Longer waits, chance, an end |
| Floats for money | Cents vanish | Whole numbers |
| CAPTCHA as the solution | Bots pass, people leave | Remove the profit |

---

## 13. Interview questions

**Q1. Design a rate limit for login.**
Per account *and* per source *and* overall. Delay instead of blocking. Counts attempts, including those in batches. Known passwords refused, second factor for unusual ones. Decision in advance if the counter fails.

**Q2. The service is at 100% processor, traffic is normal. What do you suspect?**
Few expensive requests: a pattern, a sort without an index, a large page, a bomb. Profile a process, find the common input. At once: limit length, time limit. Then the cause.

**Q3. How do you protect "send me a code" from cost abuse?**
Countries served, price per country, limits per number, device and total, success rate per prefix with an automatic pause, proof of a person before sending, alternatives without SMS.

**Q4. How do you find business logic errors if scanners don't?**
Draw the process as states. For each transition: twice, simultaneously, out of order, backwards, with negative numbers, with two roles in one person. Then rules that must always hold (sums) as tests with random sequences, and a nightly reconciliation.

**Q5. Why did Rapid Reset get past the limit of 100 streams?**
It limited *open* streams. Cancelled ones no longer counted, but had caused work. Count begun work, and close connections that cancel a lot.

---

## Sources

**What this rests on:** companies' reports and press, mostly read as search summaries. Cloudflare's two reports we read directly. The $60 million is a statement by Twitter's owner, not audited. Measurements are ours, on one machine: ratios matter, not milliseconds.

- Cloudflare: [report](https://blog.cloudflare.com/details-of-the-cloudflare-outage-on-july-2-2019). Stack Overflow: [ADTmag](https://adtmag.com/Blogs/Dev-Watch/2016/07/stack-overflow-crash.aspx)
- Rapid Reset: [Google](https://cloud.google.com/blog/products/identity-security/google-cloud-mitigated-largest-ddos-attack-peaking-above-398-million-rps). MadeYouReset: [Cloudflare](https://blog.cloudflare.com/madeyoureset-an-http-2-vulnerability-thwarted-by-rapid-reset-mitigations)
- Google, June 2025: [incident report](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW)
- SMS fraud: [Group-IB](https://www.group-ib.com/blog/sms-pumping/), [Twilio](https://www.twilio.com/en-us/blog/sms-pumping-fraud-solutions)
- AI bill: [The Register](https://www.theregister.com/2026/03/03/gemini_api_key_82314_dollar_charge/)
- OWASP: [Denial of Service](https://cheatsheetseries.owasp.org/cheatsheets/Denial_of_Service_Cheat_Sheet.html), [API4 Unrestricted Resource Consumption](https://owasp.org/API-Security/editions/2023/en/0xa4-unrestricted-resource-consumption/), [API6 Sensitive Business Flows](https://owasp.org/API-Security/editions/2023/en/0xa6-unrestricted-access-to-sensitive-business-flows/)
- Report titles: https://github.com/reddelexc/hackerone-reports
