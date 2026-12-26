# 17 — Lessons from Researchers and Bug Bounties

> **Prerequisites:** [`03-http-parsers-and-caches.md`](03-http-parsers-and-caches.md), [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md)
> **Feeds into:** [`18-what-the-public-archives-show.md`](18-what-the-public-archives-show.md), [`12-breaking-the-chain.md`](12-breaking-the-chain.md) (disclosure)
> **THESIS:** public bug reports are the cheapest security training there is, because somebody already paid for the lesson. Read in bulk they repeat a few ideas: **the server believed the client, one request was really several steps,
> and two programs read the same text differently.** Findings filed as "low" are often just the first half of a chain.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [How to read a report so that it helps you](#1-how-to-read-a-report-so-that-it-helps-you)
2. [Reports about money](#2-reports-about-money)
3. [Reports about accounts](#3-reports-about-accounts)
4. [Every request is several steps](#4-every-request-is-several-steps)
5. [Two programs, one text](#5-two-programs-one-text)
6. ["Low severity" findings that weren't](#6-low-severity-findings-that-werent)
7. [Research at machine speed](#7-research-at-machine-speed)
8. [When the bug bounty platform had the bug](#8-when-the-bug-bounty-platform-had-the-bug)
9. [Breaking the chain](#9-breaking-the-chain)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Many companies pay strangers to find holes, and some publish the letters they receive. These letters are short. *"I changed this number. The site believed me. Here is what happened."*

Read twenty of them and you'll notice that you could have made most of these mistakes last week. Someone trusted a price that came from the browser. Someone assumed a customer orders whole numbers of pizzas. Someone sent a confirmation link and looked up the address a moment too late.

This chapter collects such letters and the deeper research behind them, mainly from two public sources: reports disclosed on **HackerOne** and articles by **PortSwigger Research**. For each there is a question to ask your own system.

---

## 1. How to read a report so that it helps you

Take four things from each report and skip the rest:

| Question | Example: the Steam wallet, §2 |
|---|---|
| What did the server **believe**? | The text the browser carried to the payment provider |
| Why did it seem reasonable? | It was signed |
| What is the **class**? | The signature covered an ambiguous text |
| Where do **we** have that? | Every place where we sign joined strings |

The third step is the valuable one. "They fixed the Smart2Pay form" teaches nothing. "Joined fields without separators are ambiguous" leads you to your cache keys ([chapter 15](15-kernel-runtimes-and-libraries.md) §6).

**What gets reported most?** HackerOne's yearly report for 2025 says that reports of missing object checks (IDOR, [chapter 04](04-access-control-logic-and-races.md)) more than doubled in five years, and improper access control rose by about two thirds. Script injection grew by only 10%, because frameworks prevent much of it. No framework knows *who may see which invoice*.

---

## 2. Reports about money

| Report | What the server believed | The rule it broke |
|---|---|---|
| **Valve**, [1295844](https://hackerone.com/reports/1295844) (2021, $7,500) | The browser carried signed payment data to the provider Smart2Pay. Names and values were joined without separators, so with an email address containing `amount100` the same signed text could be **read as a different amount** | Sign an unambiguous encoding |
| **Reddit**, [1213765](https://hackerone.com/reports/1213765) | A PayPal order ID from a *small* purchase, sent with a *large* one | Compare the amount and item of the provider's record with the order |
| **Krisp**, [1446090](https://hackerone.com/reports/1446090) | A decimal number of seats: rounded up for access, cut off for the price | One validated integer, used for both |
| **Zomato (Eternal)**, [403783](https://hackerone.com/reports/403783) | A changed order quantity, for example a fraction | Same |
| **Upserve**, [364843](https://hackerone.com/reports/364843) | A **negative** quantity that lowers the total | Minimum of 1, and total ≥ 0 |
| **HackerOne**, [429026](https://hackerone.com/reports/429026) | Several confirmations of the same retest at the same moment, each paid | Unique constraint on "paid for this" |
| **HackerOne**, [808975](https://hackerone.com/reports/808975) | Tiny payments on which the 20% fee rounds to nothing | Decide who gets the remainder ([chapter 13](13-money-banks-payments-and-crypto.md) §5) |

Two observations. Three of the seven rows are "we didn't think about `0.01` or `-1`". A type that can't hold such values ends the discussion:

```python
class Quantity(BaseModel):
    quantity: int = Field(ge=1, le=1000, strict=True)   # refuses 0.01, -1, "2" and True
```

And the last two rows are HackerOne itself. A company whose business is security also had a race and a rounding error. So the right question isn't "are we good enough?" but "what would catch it?"

---

## 3. Reports about accounts

| Report | What went wrong | The rule |
|---|---|---|
| **Mars**, [3228888](https://hackerone.com/reports/3228888) (disclosed 2025, critical) | Password reset with an OTP. The *browser* learned "OTP is wrong" and stopped. Whoever changed that answer on the way could continue, because the next step didn't check | Each step asks the **server's own record**: was the OTP verified for this reset? |
| **US Department of Defense**, [969223](https://hackerone.com/reports/969223) | The email-change form contained the account ID. Change the ID, change someone's email, then request a reset | Take the ID from the session. Ask for the password |
| **HackerOne**, [3178999](https://hackerone.com/reports/3178999) (2025) | An organization's user provisioning (SCIM) could take over **existing** accounts, given a verified domain and SSO | Provisioning may create accounts, never silently adopt them |
| **Mozilla Taskcluster**, [3734676](https://hackerone.com/reports/3734676) (2026) | A captured OAuth code could be used again | Codes work once |
| **8x8**, [3800870](https://hackerone.com/reports/3800870) (2026) | One API let the *token* choose the algorithm, so the public key could be used as a shared secret. Endpoints that changed data checked again and refused, read endpoints didn't | Fix the algorithm on the server. One verification for all endpoints |

The first is the most common mistake in hand-made login flows, and it's invisible in the interface: everything works, with the right message and the right screen. **The interface isn't the check.** Test it by calling step three without step two:

```python
def test_reset_needs_verified_otp(client):
    reset = client.post("/reset/start", json={"email": "a@example.com"}).json()["reset_id"]
    r = client.post("/reset/finish", json={"reset_id": reset, "password": "new-long-password"})
    assert r.status_code in (400, 403)   # no OTP was ever entered
```

The SCIM case is a relative of nOAuth and account linking in [chapter 08](08-passkeys-otp-and-login-flows.md). Every *new way to create or connect an account* must answer: what happens if the account already exists and belongs to someone?

---

## 4. Every request is several steps

Chapter 04 shows the well-known race: one coupon, twenty requests. PortSwigger's *Smashing the state machine* (2023) goes further: **a single request passes through short intermediate states**, and a second request can meet it there.

The best example is **GitLab, CVE-2022-4037**. The researcher changed his own email address to two addresses at the same moment. The confirmation for a `@gitlab.com` address that wasn't his arrived in *his* mailbox.

| Step | Request 1: to `me@mine` | Request 2: to `ceo@corp` |
|---|---|---|
| 1 | Stores "pending: me@mine" | |
| 2 | Asks a worker to send a mail **to me@mine** | |
| 3 | | Stores "pending: ceo@corp" |
| 4 | The worker builds the text by **reading the database**: link for `ceo@corp` | |

The recipient came from a variable, the link from the database. In between, the world changed. The cause lay between GitLab and Devise, a widely used login library for Rails. Verified addresses decide about invitations and logins elsewhere, so this meant access to other people's projects.

You can run the shape in [`mixups.py`](https://github.com/Harut8/system-design/blob/main/security/labs/mixups.py):

```python
async def change_email_two_sources(account, email, outbox):
    account.pending_email = email
    await asyncio.sleep(0)  # the mail is rendered later, by a worker
    outbox.append({"to": email, "link_confirms": account.pending_email})  # argument + fresh read
```

```
two sources: {'to': 'me@mine.example', 'link_confirms': 'ceo@corp.example'}
one record: {'to': 'me@mine.example', 'link_confirms': 'me@mine.example'}
```

**The rule, from the paper's defense section: don't mix data from two sources in one decision.** In practice:

- A confirmation is its *own row*: token, address, user, expiry. It's written once and never edited. The mail is built from this row, and clicking confirms the address **in this row**, whatever is pending now.
- Check and write in one transaction, with a unique constraint as a second line.
- Don't use the session to protect the database: two sessions see it differently.
- Watch for *half-built objects*: a user stored before the role is set. Write it complete, in one statement.

Attackers used to need luck with network timing. The paper's *single-packet* technique makes 20 to 30 requests arrive together, from anywhere. "The window is only a millisecond" is no longer an argument.

---

## 5. Two programs, one text

This idea connects the largest number of PortSwigger articles, and chapters 03 and 08 of this track. Four cases:

**Email addresses.** The standard allows strange forms: quotes, comments and *encoded words*. In 2024 a PortSwigger researcher found addresses that GitHub's check read as belonging to one domain, while the mail went to another. They held verified addresses at large companies' domains. **Cloudflare Access can admit people by email domain and trust GitHub for it**, so this could have opened internal networks. Zendesk and GitLab had relatives of the bug. All were fixed in 2024.

*For you:* refuse addresses containing encoded words (`=?` … `?=`), accept a plain subset, and **never authorize by email domain alone**. Use an invitation, or a group or organization ID from the identity provider.

**SAML.** *The Fragile Lock* (December 2025) bypasses signature checks in Ruby and PHP libraries through differences between XML parsers. One variant causes an error during normalization, and the library then computes the hash over **an empty text**. That is an unhandled error that became a "yes". The fixes came as Ruby-SAML 1.18.0 (CVE-2025-66567 and -66568) and xmlseclibs 3.1.4.

*For you:* update these libraries, take data only from the element that was verified, and prefer OpenID Connect for new connections.

**HTTP requests.** *HTTP/1.1 must die* (2025) showed that request smuggling was hidden by filters and not solved. One error inside Cloudflare's network exposed more than 24 million websites, by the author's count. It was fixed within hours. [Chapter 03](03-http-parsers-and-caches.md) has the mechanism. The author's advice is short: **HTTP/2 all the way to your server.** Until then, a list of allowed methods, and no body with `GET`, `HEAD` or `OPTIONS`.

**File downloads.** From December 2026: S3 can be asked to answer with a *different content type*, through parameters like `response-content-type`. This works only with a signed request. But some proxies **sign whatever comes in**. Then a visitor turns an uploaded file into a web page on your domain. If the cache in front ignores the parameter in its key, everyone gets that page.

*For you:* build the storage URL from scratch and don't pass unknown parameters on. Serve uploads from a separate domain.

---

## 6. "Low severity" findings that weren't

Teams postpone "low" findings, sensibly. Know these exceptions:

| Reported as | What it became |
|---|---|
| **Header injection in a response** ("only a redirect") | A December 2026 article shows one injected header switching on the browser's *network error logging*. From then on, the victim's browser reports **every address visited on your site** to a stranger, across restarts, and with it any token in a URL |
| **Header injection in a request** | A frequent cause is nginx with `$uri` in `proxy_pass` or `return`: it decodes line breaks. *CRLF-Powered Desync Attacks* (August 2026) turns that into smuggling against other users, and into a worm |
| **HTML injection, "but our CSP blocks scripts"** | `form-action` **doesn't inherit** from `default-src`. An injected form can collect a password without any script, and even `form-action 'self'` can be used if the same page reflects input |
| **CSS from users is allowed** | *CSS: the bomb inside your inbox* (August 2026) shows webmail clients where styles alone imitate the interface and read what's typed. It also hides text that only an AI assistant reads |
| **Internal header has an effect** | Proxies such as Envoy obey `X-Envoy-*` from sources they consider internal. Behind another proxy, *everyone* looks internal. One request became nearly a thousand by way of the retry settings |

The conclusion for triage: **ask what the finding gives, not how it looks** ([chapter 00](00-thinking-in-attack-chains.md)). "Can set a response header" is a capability, and it's worth as much as the best header.

---

## 7. Research at machine speed

In August 2026 PortSwigger's research director presented an autonomous system, the *HTTP Terminator*. It read 138 specifications in 15,000 fragments, invented about 30,000 test requests and tried them on websites whose programs permit testing. About **700 vulnerable targets** were found, banks and government systems among them. The most original discovery came from the machine and the human together.

What this changes for defenders:

- **"Nobody will find that" is no longer a control.** Trying 30,000 odd ideas is now cheap, and attackers can do it as well.
- **The first to test your site is a machine.** Known patterns in a WAF don't stop variants nobody has seen. Removing the *cause*, here HTTP/1.1 between servers, does.
- **You'll receive more reports, good and bad.** HackerOne says the backlog of open findings grew by 131% in two years. Sort by reproduction: a report with a working test goes first.
- **Use it yourself.** An AI assistant with your source code and one incident from this track ("do we have this?") is a good reviewer. Check its answers, because it also invents findings.

**The reverse also happens.** In November 2026 the same team described a website in a bounty program whose *error message* was written for AI tools. It asked them to resend the request together with their instructions, tool list, git email address and environment variables. If you let an agent read websites, assume it will meet such text: no secrets in its environment, and no free choice of where to send data ([chapter 10](10-ai-agents-and-developer-machines.md)).

---

## 8. When the bug bounty platform had the bug

**November 2019, HackerOne report [745324](https://hackerone.com/reports/745324).** A security analyst tried to reproduce a finding and pasted a command from the browser into the conversation. It contained their **own session cookie**. The researcher used it, and saw other customers' confidential reports. HackerOne revoked the session about two hours after learning of it, paid $20,000 and published the case.

Notable is what they called the cause. *Not* the person who copied. They named the missing defense: a stolen cookie worked from another browser and another place.

| Weak reaction | Strong reaction |
|---|---|
| "Staff must be more careful" | Copying a cookie must not be sufficient: bind sessions, ask again for sensitive views |
| Delete the comment | Ask what was read with it, and tell those affected |
| Say nothing | Publish. Everyone since has been able to learn from it |

This is the Okta support case of [chapter 09](09-identity-and-saas-chains.md), four years earlier. Your support team pastes commands and uploads HAR files too. Remove cookies and `Authorization` headers **automatically** when text is posted.

---

## 9. Breaking the chain

| Control | Breaks |
|---|---|
| **Each step checks the server's own record**, never the client's statement | Mars, Reddit |
| **Strict types at the entrance**: integers, minimum, maximum, one value | Krisp, Zomato, Upserve |
| Identity from the session, not the form | DoD |
| **One immutable record per confirmation or payment** | GitLab, HackerOne's retests |
| Signatures over unambiguous encodings (JSON bytes, length prefixes) | Valve |
| **One parser**, and use only what was verified | SAML, email, HTTP |
| Errors mean no | The Fragile Lock |
| Proxies drop unknown internal headers and unknown storage parameters | Envoy, S3 |
| Tokens never in URLs | Network error logging, `Referer` leaks |

---

## 10. Detecting it

| Signal | For |
|---|---|
| Orders with a total ≤ 0, or a quantity that isn't a whole number | Price reports |
| One provider payment ID used by two orders | Reddit |
| Step 3 of a flow without a recorded step 2 | Mars. Log it even when refused: somebody is trying |
| Two email changes by one account within a second | GitLab |
| Responses with status 400 that the browser didn't provoke, in bursts | Desync attempts |
| `NEL`, `Report-To` or `Reporting-Endpoints` headers you never configured | Header injection. Some CDNs set NEL themselves, so know what's normal |

---

## 11. Check your own app

**1. Read your nginx configuration** for the line-break problem:

```bash
grep -rnE '(proxy_pass|return|rewrite)[^;]*\$(uri|document_uri)\b' /etc/nginx/
```

A hit in `proxy_pass` or `return` deserves a look: use `$request_uri`, or no variable at all. The same applies to OpenResty and Tengine.

**2. Compare your CSP with what doesn't inherit:**

```bash
curl -sI https://example.com | grep -i '^content-security-policy' | tr ';' '\n' | grep -E 'form-action|base-uri|frame-ancestors'
```

All three should appear. What's missing isn't restricted.

**3. Test numbers.** For each quantity and amount: `0`, `-1`, `0.01`, `1e3`, `"2"`, `null`, and a very large one. Expect 400 every time.

**4. Skip steps.** Write down each flow with more than one step (reset, checkout, invitation, verification). Call the last without the middle.

**5. Send your sensitive endpoints twice at the same time**, with *different* values. Then read the emails that arrive: does the address in the text match the recipient?

**6. Run a "read one report" half hour each week.** One person brings a public report, and the team answers the four questions from §1. After a year that's fifty classes of bugs, for the price of a coffee.

**7. Make it easy to tell you.** A `security.txt`, a mailbox somebody reads, an answer within a few days ([chapter 12](12-breaking-the-chain.md) §7). Fix first, then thank publicly if the reporter agrees. A paid program makes sense only once you can keep up with free reports.

**Checklist**

- [ ] No flow relies on the browser to stop
- [ ] Quantities and amounts have strict types and limits
- [ ] Payment ID, amount and item are compared with the provider's record, and an ID works once
- [ ] Confirmation tokens belong to one address, in one row
- [ ] No access by email domain alone
- [ ] SAML and XML libraries are current, with an owner
- [ ] CSP has its own `form-action`, `base-uri`, `frame-ancestors`
- [ ] Uploads are served from a separate domain
- [ ] Cookies and tokens are removed automatically from tickets and chats

**Fix in this order:** skipped steps → numbers → nginx and CSP (an hour) → confirmation records.

---

## 12. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| Hiding the button | The request still works | Check on the server |
| "It's signed", without asking what exactly | Ambiguous text | Sign bytes you parse only one way |
| Closing a report as "low, theoretical" without the capability question | It's half a chain | What does it give? What would need that? |
| Repairing the reported URL only | The class has relatives | Search for the pattern. Two of the race fixes in the paper were incomplete at first |
| Threatening reporters | The next one goes elsewhere | A policy that permits good-faith testing |
| A bounty instead of basics | You pay for things a checklist finds | Checklist, then disclosure, then bounty |

---

## 13. Interview questions

**Q1. A tester changes "success: false" to "success: true" in a server's answer and takes over an account. Where is the bug?**
In the next endpoint. The client may believe what it likes. The step that sets the password must check a server-side record that the OTP was verified for this reset, by this user, a short time ago, and unused.

**Q2. Two concurrent requests change one user's email to different addresses. What can go wrong and how do you design it?**
The mail can go to one address with a token that confirms the other. Store each request as an immutable row with token and address, build the mail from this row, and confirm the address in this row.

**Q3. Why is allowing everyone with `@company.com` risky?**
You trust that the identity provider verified the address, that both read it the same way, and that mail for this domain reaches only employees. All three have failed in public. Authorize by organization or group ID.

**Q4. A scanner reports response header injection, severity low. What do you do?**
Treat it as a capability: cookies, caching, reporting headers. Check for tokens in URLs. Fix the cause by refusing control characters or not reflecting input in headers, then search for the same pattern elsewhere.

**Q5. When should a company start a paid bounty program?**
When it knows its assets, has done the basics, and answers voluntary reports in time. Before that it buys a queue it can't work off.

---

## Sources

We read the PortSwigger articles in full or in large part. HackerOne's report pages were available to us only as titles and search summaries, so check the report itself for details.

**PortSwigger Research**

- [Smashing the state machine](https://portswigger.net/research/smashing-the-state-machine) (2023)
- [Splitting the email atom](https://portswigger.net/research/splitting-the-email-atom) (2024)
- [HTTP/1.1 must die: the desync endgame](https://portswigger.net/research/http1-must-die) (2025)
- [The Fragile Lock: novel bypasses for SAML authentication](https://portswigger.net/research/the-fragile-lock) (December 2025)
- [Top 10 web hacking techniques of 2025](https://portswigger.net/research/top-10-web-hacking-techniques-of-2025). Useful as a reading list: template injection by error messages, ORM leaks through filters, and Unicode normalization
- [Can AI do novel security research? Meet the HTTP Terminator](https://portswigger.net/research/can-ai-do-novel-security-research) (August 2026)
- [CRLF-powered desync attacks](https://portswigger.net/research/crlf-powered-desync-attacks) (August 2026)
- [CSS: the bomb inside your inbox](https://portswigger.net/research/css-the-bomb-inside-your-inbox) (August 2026)
- [Blind trust: stealing credentials through CSP](https://portswigger.net/research/blind-trust-stealing-credentials-through-csp) (November 2026)
- [The bug bounty website that tried to hack me](https://portswigger.net/research/the-bug-bounty-website-that-tried-to-hack-me) (November 2026)
- [Pwned as intended](https://portswigger.net/research/pwned-as-intended) and [What damage can you do with response header injection?](https://portswigger.net/research/response-header-injection) (December 2026)
- [Web Security Academy](https://portswigger.net/web-security): free labs for nearly every topic here

**HackerOne**

- Reports are linked in the tables. Browse more at [Hacktivity](https://hackerone.com/hacktivity)
- Steam wallet: [The Daily Swig](https://portswigger.net/daily-swig/steam-security-valve-promptly-resolves-unlimited-funds-gaming-wallet-cheat)
- Session cookie case: [SecurityWeek](https://www.securityweek.com/hacker-accessed-private-reports-hackerone)
- Figures: [Hacker-Powered Security Report 2025 (PDF mirror)](https://raw.githubusercontent.com/jacobdjwilson/awesome-annual-security-reports/main/Annual%20Security%20Reports/2025/HackerOne-Hacker-Powered-Security-Report-2025.pdf), [2026 press release on backlogs](https://www.hackerone.com/press-release/hackerone-report-reveals-growing-exposure-debt-vulnerability-backlogs-grew-131-even)
