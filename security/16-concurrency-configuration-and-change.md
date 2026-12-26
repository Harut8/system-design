# 16 — Concurrency, Configuration and Change

> **Prerequisites:** [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md), [`11-cloud-control-plane-and-names.md`](11-cloud-control-plane-and-names.md)
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md)
> **THESIS:** some of the largest data leaks and outages of recent years had **no attacker**. A request read another request's memory, a cleanup job deleted what a slower job had just written, a setting was open since the first day,
> or a data file reached every server at once. These are the same weaknesses an attacker would use, found by accident first.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [When customers see each other: Lloyds and ChatGPT](#1-when-customers-see-each-other-lloyds-and-chatgpt)
2. [A race between two robots: DynamoDB, October 2025](#2-a-race-between-two-robots-dynamodb-october-2025)
3. [Data is code: CrowdStrike, Google Cloud, Cloudflare](#3-data-is-code-crowdstrike-google-cloud-cloudflare)
4. [Open since the first day](#4-open-since-the-first-day)
5. [Fail open or fail closed?](#5-fail-open-or-fail-closed)
6. [Breaking the chain](#6-breaking-the-chain)
7. [Detecting it](#7-detecting-it)
8. [Check your own app](#8-check-your-own-app)
9. [Anti-patterns](#9-anti-patterns)
10. [Interview questions](#10-interview-questions)
11. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**Concurrency.** A bank clerk serves two customers at one desk and keeps both files open. With one customer at a time, nothing goes wrong. At eight in the morning, someone gets the other person's statement.

**Change.** A kitchen prints new recipe cards and hands them to all 500 restaurants in the same minute. One card has a line too many. All 500 kitchens stop.

**Configuration.** A shop has an excellent lock. The builders left the back door open "until we finish", and nobody wrote down that it was open.

In all three, everyone did their job. What was missing was a *test with two customers*, *one restaurant first*, and *someone who tries the back door*.

---

## 1. When customers see each other: Lloyds and ChatGPT

**Lloyds Banking Group, 12 March 2026.** After an overnight software update, customers who opened their app's transaction list **at nearly the same moment** could see each other's transactions. It lasted from 03:28 to 08:08. The bank told a parliamentary committee that up to 447,936 customers were affected and that 114,182 opened details of transactions that weren't theirs.
It paid £139,000 in goodwill to more than 3,600 customers and reported itself to two regulators.

**ChatGPT, 20 March 2023.** Users saw titles of strangers' conversations. For about 1.2% of paying subscribers active in a nine-hour window, another user may have seen name, email, address and the last four digits of a card.

OpenAI's cause is a lesson in **shared connections**:

| Step | What happens on one Redis connection from the pool |
|---|---|
| 1 | Request A sends "give me A's data" and is **cancelled** before reading the answer |
| 2 | The connection goes back to the pool with A's answer still waiting in it |
| 3 | Request B takes the connection, asks for B's data, and reads the next answer: **A's** |
| 4 | From now on, every reader of this connection is one answer behind |

The bug was in the `redis-py` library and had been reported three days earlier ([issue 2624](https://github.com/redis/redis-py/issues/2624)). It had always been rare. A server change on that day caused many more cancellations, and the rare case became common.

**The general form is request data kept somewhere that outlives or is shared between requests.** From [`mixups.py`](https://github.com/Harut8/system-design/blob/main/security/labs/mixups.py), with two users at the same time:

```python
async def statement_shared(user):
    global current_user
    current_user = user
    await asyncio.sleep(0)  # any await: another request runs here
    return f"statement of {current_user}"
```

```
shared variable:  {'alice': 'statement of bob', 'bob': 'statement of bob'}
context variable: {'alice': 'statement of alice', 'bob': 'statement of bob'}
```

Where to look in your own code:

| Place | How it leaks |
|---|---|
| Module variables and singletons with a `current_user` or `tenant` field | As above |
| Thread-local storage in an async application | Many requests share one thread |
| Connection pools | Session settings (`SET app.tenant = …`) or unread answers stay for the next user |
| Caches | The key lacks the user, tenant or permissions ([chapter 15](15-kernel-runtimes-and-libraries.md) §6) |
| CDN | A personal page is stored as public ([chapter 03](03-http-parsers-and-caches.md)) |
| Reused objects and buffers | The old content isn't cleared |

**The control that works even when the bug exists:** the response carries the owner of the data, and a last step compares it with the logged-in user. OpenAI added such a check. It costs one comparison and turns a data leak into an error message.

---

## 2. A race between two robots: DynamoDB, October 2025

> **19–20 October 2025.** The address of DynamoDB in AWS's largest region disappeared from DNS. Much of the internet had problems for around 15 hours.

By AWS's account, one component writes *plans* (which addresses belong to the name) and several identical *enactors* apply them, for reliability:

| Time | Enactor 1 (unusually slow) | Enactor 2 |
|---|---|---|
| 1 | Checks: "my plan is newer than the current one" ✓ | |
| 2 | *is delayed* | Applies a much **newer** plan |
| 3 | Applies its **old** plan. The check from step 1 is long outdated | |
| 4 | | Cleanup: deletes plans that are far too old, **including the one now active** |
| 5 | The name has no addresses, and the automation can't repair that state | |

This is *time of check to time of use*, the same as the coupon in [chapter 04](04-access-control-logic-and-races.md). A check is worth something only if it happens **in the same step as the write**:

```sql
UPDATE dns_active SET plan = 118 WHERE name = 'dynamodb' AND plan < 118;
```

and the cleanup needs its own guard: *never delete what is currently in use*, checked at the moment of deletion.

**Then came the second act.** When the name returned, thousands of servers reconnected at the same time and overloaded the system that manages them. Recovery took much longer than the fault. For security this matters twice. Teams under that pressure switch off checks "temporarily". And an attacker who can cause a *short* failure may get a long one free.

---

## 3. Data is code: CrowdStrike, Google Cloud, Cloudflare

Three outages in 16 months. In each, the *program* had gone through careful rollout. The *data* it read hadn't.

| | CrowdStrike, 19 July 2024 | Google Cloud, 12 June 2025 | Cloudflare, 18 November 2025 |
|---|---|---|---|
| **What was pushed** | A detection content file | A quota policy with **empty fields** | A bot-detection feature file, regenerated every few minutes |
| **Why it was wrong** | The template defined **21** input fields, the code supplied **20** | New code had never met an empty field | A permission change made a query return **duplicate rows**; the file doubled in size |
| **What the reader did** | Read past the end of an array, in the kernel | Null pointer, crash, restart, crash | Exceeded a fixed limit and stopped with an error nobody handled |
| **How it spread** | To all Windows machines online, within minutes | Replicated to all regions within **seconds** | To the whole network |
| **Extra** | Machines needed repair by hand | No feature flag; restarts all at once overloaded a database | Files were good and bad by turns, so it looked like an attack |

The shared lessons:

1. **A configuration file that changes behavior is a release.** One machine, one region, wait, then the rest. "It's only data" is the sentence before each of these.
2. **The reader must survive bad input.** Keep the last good version, load the new one, check it, and return to the old if it fails.
3. **Validate with the code that will read it**, not a separate checker with its own bugs. CrowdStrike's validator approved the file.
4. **Untested paths need a switch.** Google's code had been in production for two weeks without ever running. The first run was everywhere.
5. **Restart with random delay and backoff.**

**Seen as an attacker:** whoever can change this data can stop everything, or, for a security product, *switch protection off*. Detection rules, feature flags, WAF rules and policy files need the same access control, review and audit log as production code. Is that so for your feature-flag service? Often every employee can log in.

---

## 4. Open since the first day

No race and no change here. The door was never closed.

| Case | What was open | How it was used |
|---|---|---|
| **Moltbook**, February 2026 | Database reachable with the public key in the page; **row-level security never enabled** | Researchers from Wiz found about 1.5 million API tokens and private messages, readable *and writable* |
| **ServiceNow**, June 2026 | One API endpoint shipped with `requires_authentication = false` | Queries to customer instances without login. ServiceNow changed the setting on hosted systems; self-hosted customers had to check themselves |
| **McGraw Hill** and others, 2026 | A Salesforce public site whose **guest user** could read too much | Data on about 13.5 million accounts leaked. The company describes it as limited and non-sensitive; the attackers claimed more. Salesforce says the platform wasn't breached |
| **Tea**, July 2025 | A storage bucket from an **old version** of the app, not moved or deleted | About 72,000 images, including 13,000 selfies and ID photos collected to verify users |
| **Microsoft AI research**, 2020–2023 | A sharing link (SAS token) in a public repository, for the **whole storage account**, with write access and an expiry decades away | Found by Wiz: 38 TB including backups of two workstations |

What they have in common:

- **The platform worked as documented.** So no vendor patch arrives, and scanners looking for known flaws say nothing.
- **The setting is far from the code.** It lives in a console, it isn't in review, and nobody sees it change.
- **"Guest" and "anonymous" are users with permissions.** If nobody owns that user, nobody checks what it can read.
- **Old systems keep new promises.** Tea's privacy policy said verification selfies are deleted right after the check. A retention rule that isn't a running job is a wish. *Data you deleted can't leak.*

A related case: at Zeabur, an entire hosting platform fell because admin credentials were in a private repository ([chapter 14](14-password-managers-and-secret-stores.md) §7).

**The test that finds all five in minutes:** request your own data *without logging in*, from outside, as a scheduled job. Section 8 has it.

---

## 5. Fail open or fail closed?

After its outage, Google announced that the affected check would **fail open**: if it can't decide, let the request through. Chapter 13 says a payment component must **fail closed**. Both are right, and the difference should be a decision and not an accident:

| Check | When it can't decide | Because |
|---|---|---|
| Quota, rate limit for normal traffic | Open, with an alarm | Stopping everyone is worse than a few extra requests |
| **Rate limit on OTP or password guesses** | **Closed** | Otherwise breaking the counter store is step one of the attack |
| Login, permissions, tenant | Closed | A wrong yes can't be taken back |
| Payment approval, webhook signature | Closed | Same |
| Bot score, recommendations | Open, with a default value | The product works without it |
| Virus scan of an upload | Neither: *quarantine* | Accept, don't deliver yet |

Write this table for your system before an incident. In the middle of one, somebody will propose "let's switch off the check for now", and then it's good to know which ones may be.

---

## 6. Breaking the chain

| Control | Breaks |
|---|---|
| **Owner check on the way out**: data's owner equals the session's user | Lloyds, ChatGPT |
| Request state only in request scope (parameters, `contextvars`) | Lloyds-type bugs |
| Connections with unknown state are closed, never returned to the pool | ChatGPT |
| **Check and write in one atomic step** (condition in the `UPDATE`, version number) | DynamoDB |
| Cleanup jobs with a guard and a limit: "refuse to delete the active one, or more than 5%" | DynamoDB |
| **Staged rollout for data and configuration too**, with automatic return | CrowdStrike, Google, Cloudflare |
| Default deny: new tables, endpoints and buckets are closed until someone opens them | Moltbook, ServiceNow, Salesforce |
| **Configuration in code**, with review, and an alarm on changes by hand | All of section 4 |
| Sharing links with short life, narrow path, read-only | Microsoft |
| Retention as a job that proves it ran | Tea |

---

## 7. Detecting it

| Signal | Note |
|---|---|
| **Owner of the data ≠ user of the session** | Count it. The correct value is zero, forever. Page on one |
| Outside probe reads a private resource without login | Run it every hour |
| New public bucket, table without row security, endpoint without authentication | Compare with yesterday's list |
| A generated file changes size or row count by more than 20% | Cloudflare, before it's sent |
| Error rate of the *first* stage after a push | Only works if there is a first stage |
| Support tickets with "I can see someone else's…" | Route directly to security. Lloyds' and ChatGPT's customers noticed quickly |

---

## 8. Check your own app

**1. Two users at once.** Most test suites use one. This finds the Lloyds class:

```python
async def test_no_crosstalk(client_for):
    alice, bob = await client_for("alice"), await client_for("bob")
    for _ in range(200):
        a, b = await asyncio.gather(alice.get("/me/transactions"), bob.get("/me/transactions"))
        assert {t["owner"] for t in a.json()} <= {"alice"}
        assert {t["owner"] for t in b.json()} <= {"bob"}
```

Then again while **cancelling** some requests (client timeouts of 1 ms), which finds the ChatGPT class.

**2. Search for shared state:**

```bash
grep -rnE '^\s*global |threading\.local\(|current_(user|tenant)\s*=' --include='*.py' .
```

**3. Knock on your own doors without logging in.** Take the list of routes from your framework or OpenAPI file, and call every one as nobody:

```bash
jq -r '.paths | to_entries[] | select(.value.get) | .key' openapi.json | grep -v '{' |
while read -r p; do printf '%s %s\n' "$(curl -s -o /dev/null -w '%{http_code}' "https://staging.example.com$p")" "$p"; done | grep '^200'
```

Everything it prints is public. Compare with the list you *intend* to be public, and keep that list in the repository, so that a new entry fails the build.

**4. Tables without row-level security**, if browsers talk to your database directly (Supabase and similar):

```sql
SELECT schemaname, tablename FROM pg_tables WHERE schemaname = 'public' AND NOT rowsecurity;
```

It should return nothing. Enabled isn't sufficient either: read the policies, since `USING (true)` admits everyone.

**5. Break your configuration on purpose.** In staging, give each service an empty file, a file ten times the size, and one with an unknown field. Does it keep the old version, or crash in a loop?

**6. Checklist**

- [ ] A test with two simultaneous users for each personal page
- [ ] Owner check in the response layer, with an alarm
- [ ] Data, flags and rules go out in stages, and return automatically
- [ ] Services keep the last good configuration
- [ ] Cleanup jobs can't delete what's active
- [ ] The list of public endpoints is in the repository and tested
- [ ] Anonymous and guest users have a named owner
- [ ] Buckets of old versions are deleted
- [ ] The fail-open/closed table exists
- [ ] The feature-flag service has roles and an audit log

**Fix in this order:** knock without login (an hour) → row security and guests → two-user test → owner check → staged configuration.

---

## 9. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| "It works on my machine", with one user | The bug needs two | Parallel tests |
| `if newer: … apply()` with time between | The world changes between | Condition inside the write |
| "It's only a config change" | See section 3 | Staged like code |
| "We'll lock it down before launch" | Nobody remembers what was open | Closed first |
| An ID photo kept "in case" | It leaks in three years | Delete after the check, prove it |
| Returning a connection after an error | It may hold another user's answer | Close it |
| `except: allow` | Break the check, get through | Section 5 |
| Clearing the cache to fix "wrong user" reports | Removes the evidence, not the bug | Turn the page off, keep logs, find the key |

---

## 10. Interview questions

**Q1. A customer reports seeing another person's data, once. Support can't reproduce it. What do you do?**
Treat it as a data breach. Suspect shared state: cache key, pool, globals, CDN. Check what was deployed recently. If you can't rule it out quickly, disable the page. Measure owner against session user in the logs to find the number of affected people, because reporting deadlines may have started.

**Q2. Why does a cancelled request endanger a different user?**
Cancellation can leave a pooled connection with an unread answer. The next user reads it. After cancellation or timeout, a connection must be closed or fully drained.

**Q3. Three identical workers for reliability caused an outage. How?**
A slow worker acted on an old check and overwrote newer state, and another worker's cleanup removed the result. Redundant workers need an ordering: version numbers compared atomically at the write, or leases with fencing tokens.

**Q4. How would you release a rule file that all servers read within seconds?**
In stages like code: validate with the real reader, one server, one region, watch, widen. The reader keeps the last good version. An emergency path may be faster, but never everywhere in one step.

**Q5. When is failing open correct?**
When a wrong "yes" is cheap and reversible, and a wrong "no" stops the business: quotas, scoring, recommendations. Never for identity, permissions, money, or limits that protect against guessing.

---

## Sources

- Lloyds: [letter to the Treasury Committee](https://committees.parliament.uk/publications/52415/documents/290917/default/), [CSO](https://www.csoonline.com/article/4151343/lloyds-bank-reveals-how-it-bug-exposed-transaction-data.html)
- ChatGPT: [OpenAI's report](https://openai.com/index/march-20-chatgpt-outage), [redis-py issue 2624](https://github.com/redis/redis-py/issues/2624)
- DynamoDB: [AWS summary](https://aws.amazon.com/message/101925/), [InfoQ](https://www.infoq.com/news/2025/11/aws-dynamodb-outage-postmortem)
- CrowdStrike: [root cause analysis (PDF)](https://crowdstrike.com/wp-content/uploads/2024/08/Channel-File-291-Incident-Root-Cause-Analysis-08.06.2024.pdf)
- Google Cloud: [incident report](https://status.cloud.google.com/incidents/ow5i3PPK96RduMcb1SsW)
- Cloudflare: [post-mortem](https://blog.cloudflare.com/18-november-2025-outage/)
- Moltbook: [Wiz](https://www.wiz.io/blog/exposed-moltbook-database-reveals-millions-of-api-keys)
- ServiceNow: [BleepingComputer](https://www.bleepingcomputer.com/news/security/servicenow-discloses-security-incident-exposing-customer-data/)
- McGraw Hill: [BleepingComputer](https://www.bleepingcomputer.com/news/security/data-breach-at-edtech-giant-mcgraw-hill-affects-135-million-accounts/), [The Record](https://therecord.media/mcgraw-hill-data-leak-tied-to-salesforce-misconfiguration)
- Tea: [company statement, via Simon Willison](https://simonwillison.net/2025/Jul/26/official-statement-from-tea/), [The Record](https://therecord.media/tea-app-data-breach-stolen-ids-leaked)
- Microsoft: [Wiz](https://wiz.io/blog/38-terabytes-of-private-data-accidentally-exposed-by-microsoft-ai-researchers)
