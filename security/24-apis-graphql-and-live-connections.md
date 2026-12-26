# 24 — APIs, GraphQL and Live Connections

> **Prerequisites:** [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md) (object-level authorization)
> **Feeds into:** [`26-tenants-search-and-quiet-leaks.md`](26-tenants-search-and-quiet-leaks.md), [`27-abuse-and-exhaustion.md`](27-abuse-and-exhaustion.md)
> **THESIS:** the check that protects a page is usually right. The breach comes through **another entrance to the same data**: the partner portal, the old version, the GraphQL field, the socket that stays open, the export. Put authorization at the *data*, not at the door, because you'll always have one door more than you think.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Case studies: Dell, T-Mobile, Trello](#1-case-studies-dell-t-mobile-trello)
2. [One object, eleven entrances](#2-one-object-eleven-entrances)
3. [Old versions, forgotten endpoints and strange requests](#3-old-versions-forgotten-endpoints-and-strange-requests)
4. [GraphQL: authorization on every field](#4-graphql-authorization-on-every-field)
5. [GraphQL: one request isn't one attempt](#5-graphql-one-request-isnt-one-attempt)
6. [WebSockets and event streams](#6-websockets-and-event-streams)
7. [Which website may talk to your API?](#7-which-website-may-talk-to-your-api)
8. [Data from other APIs](#8-data-from-other-apis)
9. [Breaking the chain](#9-breaking-the-chain)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A bank has a guard at the main door. Over the years it got a side door for partners, a delivery entrance, a window for the old cash machine, and a pneumatic tube. The guard is excellent. *Nobody comes through the main door any more.*

Your data has such entrances too: the website, the mobile API, version 1 "for a few old customers", GraphQL, the export, the search, the live connection for notifications. New rules are added at the main door.

Two ideas help. First: **put the lock on the safe, not on the doors.** The code that loads an invoice asks "may this person see it?", whoever calls. Second: **keep a list of doors.** You can't guard one you've forgotten.

And live connections add a third: a guard who checks *on entering* doesn't notice when someone's permission ends while they sit inside.

---

## 1. Case studies: Dell, T-Mobile, Trello

**Dell, May 2024.** By their own account, the attacker registered as a *partner* on a portal, and was approved within a day or two. The portal let partners look up orders by service tag, seven characters. **It didn't check whether the order had anything to do with this partner**, and set no limit. About 5,000 requests a minute for around three weeks, allegedly 49 million records with names and addresses. Dell confirmed a portal incident, not that number.

**T-Mobile US, January 2023.** One API gave out customer data without proper authorization. It started around 25 November 2022, and was noticed on 5 January. **37 million accounts, 41 days.**

**Trello, January 2024.** An API let anyone look up a public profile **by email address**, without login. Someone fed it 500 million addresses, and connected 15 million of them to names and accounts. Every single answer was "public". *The connection wasn't.*

| | Entrance | Missing |
|---|---|---|
| Dell | Partner portal | Check of the *relation*, limit per account |
| T-Mobile | One API of many | Authorization, alarm on volume |
| Trello | Convenience function | The question "what does this say in bulk?" |

None of them needed a trick. *These are ordinary requests, a million times.* So a rule for each endpoint you design: imagine the answer to **every possible input**, in one file. Would you publish it?

---

## 2. One object, eleven entrances

Take one invoice in a typical product. It can be reached through:

1. The page, 2. the JSON API, 3. the mobile API, 4. version 1, 5. GraphQL, 6. search and autocomplete, 7. the export and the PDF, 8. the attachment link, 9. live updates, 10. webhooks and email previews, 11. the admin and support tool.

The archives show each of them failing alone. At HackerOne itself: internal attachments in the *"Export as .zip"* ([186230](https://hackerone.com/reports/186230), $12,500), and confidential data through GraphQL ([489146](https://hackerone.com/reports/489146)). At GitLab: private code in the *group search* ([692252](https://hackerone.com/reports/692252)).

**The patterns behind it:**

- **Nested addresses.** `/projects/7/files/99` checks access to project 7, then loads file 99, *which belongs to project 8*. Always load through the parent: `project.files.get(99)`.
- **Lists of IDs.** The single call checks, the bulk call checks the *first*, or none.
- **Other methods.** `GET` is protected, `PUT` or `PATCH` isn't. Or the framework accepts `X-HTTP-Method-Override: DELETE` in a `POST`.
- **Function level.** The button is hidden for normal users, the endpoint works.
- **Later.** The export was permitted at 9:00. The user was removed at 9:05. The job runs at 9:10, *with the job's rights*. Check again when it runs, and when the file is downloaded.
- **After a transfer.** The document has a new owner. Share links, API keys and cached permissions of the old one live on.

The answer to all of them is one place that loads data and *can't* do so without the user ([chapter 04 §3](04-access-control-logic-and-races.md#3-object-level-checks-that-cant-be-forgotten)), or rules in the database. **Then a new entrance is safe by default**, and an extra decision is needed to make it unsafe.

---

## 3. Old versions, forgotten endpoints and strange requests

**Old versions.** Version 2 brought tenant checks, limits and a second factor. Version 1 still runs, "for two customers". Attackers try `/v1/` whenever they see `/v2/`. Give versions an end date, and until then run both through the *same* code below the surface.

**Forgotten ones.** Optus ([chapter 04](04-access-control-logic-and-races.md)) lost data through one. You can't get an inventory by asking. You get it by comparing three lists: *the routes in the code*, *the documentation*, *what the gateway saw this month*. Each difference is a finding, in either direction.

**The gateway checks, the service believes.** If the service is reachable another way, or reads the request differently, the check doesn't count. The differences in detail (paths, duplicate headers, body length) are the subject of [chapter 03](03-http-parsers-and-caches.md). Two that belong to APIs:

```json
{"role": "user", "role": "admin"}
```

JSON doesn't say what a repeated key means. Many parsers take the last, some the first. If the *validating* service takes the first and the *executing* one the last, validation is decoration. The same happens with `?id=1&id=2`. **Validate, then pass on the parsed and re-written value, never the original bytes.** (For signatures it's the other way round: check the original bytes, [chapter 19](19-code-that-looks-secure.md).)

**Content type.** An endpoint made for JSON also accepts `text/plain` or form data. Then a foreign website can call it without the browser asking first (CSRF), and rules in the firewall that look at JSON don't apply. Accept exactly one type, otherwise 415.

**Error messages** that say which field is missing are helpful for developers. Those containing SQL, paths, versions or a stack trace are helpful for others. HackerOne's archive has a *404 page* that displayed all headers, secrets included ([792998](https://hackerone.com/reports/792998)).

---

## 4. GraphQL: authorization on every field

With REST, an endpoint returns a fixed answer. With GraphQL, the *caller* writes the question and moves along relations:

```graphql
query { invoice(id: 7) { number customer { email orders { invoice { bankAccount } } } } }
```

Access to the invoice was checked. And the customer? Their orders? The *other* invoice at the end? **If the check sits at the entrance, every relation is a way around it.** We found no large confirmed breach through GraphQL, but the archive has 79 reports on it, among them:

| Report | What happened |
|---|---|
| **HackerOne** [792927](https://hackerone.com/reports/792927) | Email address of any user through an *invitation* type |
| **X** [885539](https://hackerone.com/reports/885539) | Members of private lists |
| **HackerOne** [2122671](https://hackerone.com/reports/2122671) | *Deleting* others' certificates with a mutation meant for creating |
| **TikTok** [984965](https://hackerone.com/reports/984965) | Changing advertising rules of other customers |
| **Shopify** 2886723 | Two queries that weren't in the documentation, but *visible in the schema* |

So:

1. **Check in the layer that loads objects** (loader, service, database rule), not in the resolver of the first level. Then it holds for each path.
2. **Sensitive fields get their own rule**: `email`, `bankAccount`, `internalNotes`.
3. **Mutations** check the object *and* each ID in the input.
4. **Data loaders** that collect requests must be created *per request*. One that lives longer answers user B from user A's memory.
5. **Subscriptions** are checked on subscribing *and for each event* (§6).
6. **Federation**: the services behind the router must check too, and must not be reachable directly.

**And introspection?** It lists the schema. Switching it off is reasonable for a private API, but it hides rather than protects. Error messages with suggestions ("did you mean…") and your own frontend code reveal the names. What does protect a private API is a **list of stored queries**: the server executes only those your own apps contain.

---

## 5. GraphQL: one request isn't one attempt

Aliases allow the same field many times in one request:

```graphql
mutation { a: checkCode(code: "0001") { ok } b: checkCode(code: "0002") { ok } c: checkCode(code: "0003") { ok } }
```

The limit is "5 requests a minute". This is *one*. From [`limits.py`](https://github.com/Harut8/system-design/blob/main/security/labs/limits.py), with a list of 10,000 codes:

```
4 one request, 10,000 codes: True
```

Checkmarx showed 10,000 login attempts per minute through a limiter set to 10. The same gap exists without GraphQL: lists of operations, "batch" endpoints, several codes in one JSON array. **Count the attempts where they happen:**

```python
def codes(requests, right, limit=5):
    budget = Budget(limit)
    for request in requests:
        for guess in request:
            budget.spend()
            if guess == right:
                return True
    return False
```

The second consequence is cost. Friends of friends of friends, 100 each, is a short text and a million rows. Directus had this as CVE-2024-39895, OpenShift as CVE-2024-50311. Set a maximum for **depth**, for **aliases and list size**, a **cost per field** that's added up *before* execution, and a **time limit** with real cancellation of the database query. With stored queries, most of it disappears.

---

## 6. WebSockets and event streams

A WebSocket starts as an HTTP request and then stays open. Three differences matter.

**1. The browser sends cookies along, and doesn't ask.** The rule that stops foreign websites from reading your API (CORS) *doesn't apply to WebSockets*. If your server accepts the cookie and ignores the `Origin` header, any page the user visits can open a connection in their name, and read it. This is *cross-site WebSocket hijacking*.

- **Gitpod, CVE-2023-0957 (9.6).** The origin wasn't checked. `SameSite` cookies didn't help, because users' workspaces ran on *subdomains of the same site*. Result: takeover of a workspace. Repaired within a day.
- **Grammarly** ([535436](https://hackerone.com/reports/535436)) and an internal chat at **Uber** ([201326](https://hackerone.com/reports/201326)): the same gap.
- **OpenClaw, January 2026** ("ClawJacked"). A website opened a connection to the AI agent on the user's *own computer*, guessed the password without a limit, and gave it orders. **Cline's** Kanban server had a similar one (CVE-2026-44211, 9.6). See [chapter 21](21-mcp-security.md) for localhost.

**2. The check happens once, the connection lasts hours.** The session ends, the user is removed from the project, the password changes, and messages keep coming. Close connections when a session is revoked, and give them a maximum age.

**3. Each message is a request.** After the handshake, `{"subscribe": "project-8"}` often goes through unexamined, because "they're logged in". That needs the same check as `GET /projects/8`.

```python
async def handle(socket, user, message):          # the shape, not a complete server
    request = Message.model_validate_json(message)       # type, size, unknown fields
    await rate_limit(user)
    if not await may_read(user, request.channel):        # for each subscription
        return await socket.close(4403)
    await subscribe(socket, user, request.channel)
```

**When sending**, check again: *may this recipient see this event now?* The most convenient way is to send only "invoice 7 changed", and let the browser fetch it by the normal, protected route. That also solves the problem of *too much data*: a ride app's sockets sent trip numbers that weren't meant for the reader ([2209750](https://hackerone.com/reports/2209750)).

**Server-sent events** are ordinary HTTP, so CORS and cookies behave as usual, but points 2 and 3 apply. When a client reconnects with `Last-Event-ID`, the replay must be filtered by *today's* rights.

---

## 7. Which website may talk to your API?

**CORS** is often seen as an obstacle and switched off. It isn't a protection you add. It's *a hole you make in one that exists*. The dangerous form:

```python
response.headers["Access-Control-Allow-Origin"] = request.headers["Origin"]   # "make it work"
response.headers["Access-Control-Allow-Credentials"] = "true"
```

Now every website may read your API with the visitor's cookies. The archive has 54 such reports, one of which lists what was readable at an insurer: password, token, names, social security numbers and bank data ([688567](https://hackerone.com/reports/688567)). Related mistakes: checking with `endswith("example.com")` (so `evilexample.com` works), accepting `null`, and trusting *all* subdomains, including the abandoned one ([chapter 02 §3](02-browser-chains-to-account-takeover.md)). **Compare whole origins with a list**, and set `Vary: Origin`, or a cache hands one site's permission to another ([591302](https://hackerone.com/reports/591302)).

Three smaller doors in the browser:

| Door | Mistake | Rule |
|---|---|---|
| `postMessage` | The receiver doesn't check `event.origin`; the sender uses `"*"`. Slack tokens leaked this way ([207170](https://hackerone.com/reports/207170)) | Exact origin on both sides, treat content as foreign |
| **Path from the address bar** | `fetch("/api/users/" + id)` with `id = "../settings/delete"`: *your own* page calls another endpoint, with all tokens ([1860380](https://hackerone.com/reports/1860380), Acronis) | `encodeURIComponent`, or check the pattern |
| **Service worker** | Script on one page installs a worker that answers *all* later requests, and stays after the repair ([380594](https://hackerone.com/reports/380594)) | No uploads on the main origin, narrow `Service-Worker-Allowed`, know how to unregister it |

---

## 8. Data from other APIs

We check our customers' input, and trust our partners' answers. The weather service, the address database, the AI model: **their answer is input too.** If the partner is taken over, or merely changes something, then:

- text from the answer goes into HTML, SQL, a command or a prompt,
- an address in the answer is fetched (SSRF through a friend),
- a redirect sends your token to someone else,
- a number is negative, or an answer has 2 GB.

So: a schema for *their* answers, time and size limits, no redirects with credentials attached, no permanent storage without a check. And **ask only for the rights you need**: an integration with write access to everything is a loss waiting to happen ([chapter 09](09-identity-and-saas-chains.md)).

---

## 9. Breaking the chain

| Control | Would have cut |
|---|---|
| Authorization where data is loaded | Dell, all of §2 and §4 |
| Limits per *account and object count*, not only per address | Dell, Trello, T-Mobile |
| Inventory from traffic, old versions with an end date | Optus, T-Mobile |
| Unknown fields and duplicate keys refused | §3 |
| Stored queries, cost limit, attempts counted | §5 |
| `Origin` check, plus permission per message and event | Gitpod, Grammarly, OpenClaw |
| Exact list for CORS and `postMessage` | §7 |

---

## 10. Detecting it

| Signal | Points to |
|---|---|
| One account reads far more *different* objects than others of its kind | Enumeration, Dell |
| Many "not found" and "forbidden" from one account | Trying IDs |
| Traffic on a version or route without an owner | A forgotten door |
| New partner account, high volume on the first day | Dell |
| GraphQL: queries never seen in your apps, high cost, many aliases | Exploration |
| WebSocket handshakes with a foreign `Origin` | Hijacking attempt |
| A socket older than its session | Missing end |

Log **the decision**: who, action, object, tenant, permitted or not, *which rule*. "200 OK" doesn't tell you afterwards what 49 million requests were allowed to see.

---

## 11. Check your own app

**The two-user test.** The most productive test there is. Create Ann in company A and Bob in company B. Record Ann's normal use, then repeat **every request with Bob's session**. Each answer containing Ann's data is a finding. Do it for all eleven entrances from §2.

**A foreign origin at your API.** Nothing should be printed:

```bash
curl -s -D - -o /dev/null -H 'Origin: https://evil.example' https://staging.example.com/api/me | grep -i '^access-control-allow'
```

**A foreign origin at your WebSocket.** Expect 403, not 101:

```bash
curl -s -o /dev/null -m 5 -w '%{http_code}\n' --http1.1 -H 'Connection: Upgrade' -H 'Upgrade: websocket' -H 'Sec-WebSocket-Version: 13' -H 'Sec-WebSocket-Key: dGhlIHNhbXBsZSBub25jZQ==' -H 'Origin: https://evil.example' https://staging.example.com/ws
```

**Old versions.** Which of them still answer?

```bash
for v in v0 v1 v2 v3 beta internal; do curl -s -o /dev/null -m 5 -w "$v %{http_code}\n" "https://staging.example.com/api/$v/users"; done
```

- [ ] A parent's ID with another tenant's child ID gives 404
- [ ] Bulk endpoints with *one* foreign ID in the middle refuse all or skip it, and say so
- [ ] Each route tested with all methods
- [ ] Background jobs check rights when they run
- [ ] GraphQL: the two-user test for each *type*, not each query
- [ ] GraphQL: 100 aliases on login or a code check are stopped by the limit
- [ ] WebSocket: end the session in another window. Does the connection close?
- [ ] WebSocket: subscribe to someone else's channel
- [ ] The three lists of routes are compared automatically each month

**Fix in this order:** missing authorization found by the two-user test → `Origin` and CORS → limits that count attempts → old versions → GraphQL costs.

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Authorization in the controller only | The eleventh entrance | In the data layer |
| "Nobody knows this endpoint" | It's in your app's code | Protect or remove |
| Random IDs *as* protection | They're in links, logs and answers | Good addition, not a check |
| Limit per IP address only | Thousands of addresses are cheap | Per account, object and total |
| Introspection off = GraphQL secure | Names leak elsewhere | Rights per object |
| Checking the socket only at the handshake | Removed users keep reading | Per message and event |
| Echoing the `Origin` | Every website may read | List |
| Partner accounts treated as internal | Dell | Same checks, own limits |

---

## 13. Interview questions

**Q1. A partner portal needs to look up customers' orders. Design it.**
Partners see only orders linked to them, checked in the query itself. Limits per partner on *different* objects per day, based on their size. Only necessary fields. Approval of new partners by a person, small limits at first. Alarm for enumeration.

**Q2. What's special about authorization in GraphQL?**
The caller chooses the path, so an object is reached in many ways. The check belongs to the object and its sensitive fields, not to the query. Plus: cost before execution, attempts instead of requests, loaders per request.

**Q3. Why doesn't CORS protect a WebSocket?**
Browsers don't apply it to the handshake, but do send cookies. The server must check `Origin` itself, or require a token in the first message that a foreign page can't know.

**Q4. When is an answer that's "public" still a data leak?**
When it links things that weren't linked, or when it can be collected completely. Trello: profile public, address known, the *connection* new. Judge the whole set, not one answer.

**Q5. How do you find unknown endpoints?**
Compare routes from code, documentation and gateway logs. Scan your own domains from outside. In addition, close by default: the gateway forwards only what's registered.

---

## Sources

**What this rests on:** press reports and advisories read as search summaries. Numbers for Dell are partly the attacker's claims. HackerOne reports are quoted by title from a public archive.

- Dell: [BleepingComputer](https://www.bleepingcomputer.com/news/security/dell-api-abused-to-steal-49-million-customer-records-in-data-breach), [TechCrunch](https://techcrunch.com/2024/05/10/dell)
- T-Mobile: [Malwarebytes](https://www.malwarebytes.com/blog/news/2023/01/t-mobile-reports-data-theft-of-37-million-customers-in-the-us), [TechRepublic](https://techrepublic.com/article/hackers-steal-t-mobile-customer-data)
- Trello: [BleepingComputer](https://www.bleepingcomputer.com/news/security/trello-api-abused-to-link-email-addresses-to-15-million-accounts/)
- Gitpod: [Snyk](https://labs.snyk.io/resources/gitpod-remote-code-execution-vulnerability-websockets/), [NVD](https://nvd.nist.gov/vuln/detail/CVE-2023-0957)
- OpenClaw: [SecurityWeek](https://www.securityweek.com/openclaw-vulnerability-allowed-malicious-websites-to-hijack-ai-agents/), [Cloud Security Alliance](https://labs.cloudsecurityalliance.org/research/csa-research-note-clawjacked-websocket-local-agent-hijack-20/). Cline: [CVE-2026-44211](https://advisories.gitlab.com/npm/cline/CVE-2026-44211/)
- GraphQL, overview with Shopify, Directus, OpenShift and Checkmarx cases: [Stingrai](https://www.stingrai.io/blog/graphql-api-vulnerabilities-and-common-attacks)
- OWASP: [API Security Top 10](https://owasp.org/API-Security/editions/2023/en/0x11-t10/), [GraphQL](https://cheatsheetseries.owasp.org/cheatsheets/GraphQL_Cheat_Sheet.html), [WebSocket](https://cheatsheetseries.owasp.org/cheatsheets/WebSocket_Security_Cheat_Sheet.html)
- Report titles: https://github.com/reddelexc/hackerone-reports
