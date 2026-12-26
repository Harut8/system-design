# 03 — When two servers read one request differently

> **Prerequisites:** [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md); how a CDN and reverse proxy sit in
> front of an app ([caching strategies](../distributed-systems/08-caching-strategies-and-patterns.md)).
> **Feeds into:** [`02-browser-chains-to-account-takeover.md`](02-browser-chains-to-account-takeover.md) (what stolen sessions become).
>
> **THESIS:** a request passes through a CDN, a load balancer, a framework and your handler, and **each parses it again**.
> Wherever two of them disagree about where a request ends, what its path is, or what makes it unique, an attacker can make one
> component approve something another one then does. Your framework can't fix this, because the bug isn't in any one component. It
> lives in the gap between them.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Three questions every hop answers](#1-three-questions-every-hop-answers)
2. [Where does the request end? Smuggling](#2-where-does-the-request-end-smuggling)
3. [Why the modern stack still has it](#3-why-the-modern-stack-still-has-it)
4. [What is the path? Rules enforced in the wrong place](#4-what-is-the-path-rules-enforced-in-the-wrong-place)
5. [Case study: the Next.js middleware bypass](#5-case-study-the-nextjs-middleware-bypass)
6. [Is this the same request? Cache poisoning](#6-is-this-the-same-request-cache-poisoning)
7. [Is this static? Cache deception](#7-is-this-static-cache-deception)
8. [Breaking the chains](#8-breaking-the-chains)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Two people share one letter. The first reads page one and says "this is harmless, pass it on". The second notices there's a
page two and follows the instructions on it. Neither did their job badly. They disagreed about where the letter ended.

Web requests travel through several programs in a row, each with its own reading rules. If they disagree:

- about **where a request ends**, leftovers of the attacker's request get glued to the next person's;
- about **what the path is**, the guard checks one address and the app serves another;
- about **which requests are the same**, a cache gives one person's answer to everyone.

---

## 1. Three questions every hop answers

| Question | Answered using | If two hops disagree |
|---|---|---|
| Where does this request end? | `Content-Length`, `Transfer-Encoding`, HTTP/2 frames | Request smuggling (desync) |
| What resource is it for? | Path decoding, `..`, `;`, `%2f`, case, `Host` | Access rules bypassed |
| Have I answered this before? | The cache key: usually method, host, path, query | Cache poisoning or deception |

The chain is always the same shape: `parser disagreement → a check is applied to the wrong thing → somebody else's data or session`.

---

## 2. Where does the request end? Smuggling

HTTP/1.1 sends requests back to back on one connection. Their boundary is computed from headers, and there are two ways to
state a body's length. The specification covers the conflict: `Transfer-Encoding` overrides `Content-Length`, and such a message
"ought to be handled as an error" ([RFC 9112 §6.3](https://httpwg.org/specs/rfc9112.html#message.body.length)). Trouble starts when one hop
doesn't recognize the conflict.

[`labs/framing.py`](https://github.com/Harut8/system-design/blob/main/security/labs/framing.py) shows it in memory, with no
network. One request, two simple parsers:

```
POST /search HTTP/1.1
Host: shop.example
Content-Length: 34
Transfer-Encoding: chunked

0

GET /leftover HTTP/1.1
X: 
```

```
front end sees leftover: b''
back end sees leftover:  b'GET /leftover HTTP/1.1\r\nX: '
strict parser:           both Content-Length and Transfer-Encoding
```

The front end counted 34 bytes and forwarded one request. The back end saw a chunked body that ended immediately and kept the rest as
**the beginning of the next request on that connection**. Front ends reuse back-end connections across users, so the next request is
probably a stranger's.

What that capability opens:

| Link | Result |
|---|---|
| Leftover is prefixed to a victim's request | Their headers, including cookies, become part of a request the attacker shaped |
| Attacker's prefix targets a store-and-show feature (a comment, a profile field) | The victim's request text is saved where the attacker can read it: **session theft with no click** |
| Leftover targets a path the edge blocks | The edge never saw that request, so edge-only rules don't apply |
| Responses fall out of step | Users receive each other's responses |
| Combined with a shared cache | One smuggled response is stored for everybody |

---

## 3. Why the modern stack still has it

"We use HTTP/2" usually describes browser-to-CDN. HTTP/2 has explicit frame lengths, so it has no such ambiguity. But many CDNs and load
balancers **translate it to HTTP/1.1** for the origin, and the translation reintroduces the problem. This is known as *HTTP/2 downgrading*.

James Kettle's 2025 research at PortSwigger, *HTTP/1.1 Must Die*, argues that patching individual parser quirks has failed as a
strategy. It presents working variants against major CDNs, including ones where the *front end* ignores the body length (called 0.CL), long thought
unexploitable, and ones driven by the obscure `Expect` header. The conclusion is architectural: **use HTTP/2 or later on the
upstream leg too.** A regex on headers doesn't solve a protocol whose message boundaries are open to interpretation.

---

## 4. What is the path? Rules enforced in the wrong place

> **In plain words.** The guard at the gate checks the address on the envelope. The mailroom reads the address differently.

A proxy has a rule, "block `/admin`". The app behind it normalizes paths its own way:

| Sent | A proxy may see | Some back ends serve |
|---|---|---|
| `/%61dmin` | An unknown path | `/admin` |
| `/public/..%2fadmin` | Something under `/public/` | `/admin` |
| `/admin;x=1` | Not exactly `/admin` | `/admin` (`;` starts parameters in Java servlet stacks) |
| `/ADMIN` | Not `/admin` | `/admin` on case-insensitive routers |
| `//admin` | Not `/admin` | `/admin` after merging slashes |

The headers have the same problem. Edges pass facts inward as headers such as `X-Forwarded-For`, `X-User-Id` and `X-Internal`. If the
edge doesn't **delete** the client's copy first, the client sets them. `X-User-Id` is a login system with no password.

---

## 5. Case study: the Next.js middleware bypass

> **CVE-2025-29927, March 2025, CVSS 9.1.** Many apps did their login check in Next.js middleware. A single request header made the
> middleware not run.

Middleware can itself trigger requests, so Next.js used an internal header, `x-middleware-subrequest`, to detect recursion and
stop. The header was accepted from **outside** as well. A client who sent a suitable value was treated as a recursive internal call, and
the request went to the page with the authorization check skipped.

| | |
|---|---|
| Affected | Self-hosted apps using `next start` with `output: 'standalone'` (per Vercel's postmortem) |
| Fixed in | 15.2.3, 14.2.25, 13.5.9, 12.3.5 |
| Reported / CVE issued | 27 February 2025 / 18 March 2025 |

The chain was one link long, because the apps had one check. Three general lessons:

1. **Internal signals carried in band can be forged.** If a header means "trust me", strip it at the edge or sign it.
2. **Middleware is routing, not authorization.** Use it to redirect people to the login page. Do the actual check where the data is
   read ([chapter 04](04-access-control-logic-and-races.md) §3).
3. **Test the negative.** A test that calls the data layer *without* a session, bypassing middleware, would have shown that nothing
   else was checking.

---

## 6. Is this the same request? Cache poisoning

A cache stores a response under a **key**. Anything that changes the response but isn't in the key is an *unkeyed input*.

```
attacker: GET /  with X-Forwarded-Host: attacker.example
app:      builds <script src="https://attacker.example/app.js"> from that header
cache:    stores the page under key "GET / shop.example"
everyone: receives it until the TTL expires
```

A reflected header, which can't normally be exploited because a victim's browser won't send it, becomes **stored script for every visitor**.
The cache is the link that turned "only affects my own request" into "affects everyone", the same pattern as in chapter 02 §6.

Modern frameworks widen the surface: they serve both HTML and data payloads from one URL, selected by headers. If the cache ignores
those headers, a user can be served raw data instead of the page, which is a denial of service, or worse.

---

## 7. Is this static? Cache deception

The reverse attack. Instead of putting bad content in the cache, the attacker gets the cache to store **the victim's private page**, then
requests it themselves.

It needs a path that the cache considers static and the app considers dynamic. Suppose the CDN caches anything ending in `.css`, and the app
ignores extra path segments. A victim who opens `/account/x.css` gets their account page, and the CDN stores it as a stylesheet.
The attacker then opens the same URL.

The 2024 PortSwigger paper *Gotta Cache 'Em All* extended this well beyond file extensions. Differences in **delimiters** (`;`, `%23`,
`%00`) and in **normalization order** give more ways to make the two sides disagree. If the cached page holds a CSRF token or API key,
the chain continues into account takeover.

---

## 8. Breaking the chains

**1. HTTP/2 or HTTP/3 to the origin**, wherever your CDN and load balancer support it. This removes the ambiguity instead of filtering it. By PortSwigger's 2025 survey,
HAProxy, F5, Google Cloud, Imperva and Cloudflare could do it, while nginx, Akamai, CloudFront and Fastly couldn't at that time, so check the current state. HTTP/2 only at the edge, translated down behind it, is *worse* than HTTP/1.1 all the way.

**2. Reject ambiguity; don't repair it.** Enable strict or normalized parsing on the front end (for AWS ALB, `routing.http.desync_mitigation_mode`
set to `strictest`; for HAProxy and nginx, stay current). The checks in the lab's `strict()` are the ones to look for:

```python
if lengths and encodings:
    raise ValueError("both Content-Length and Transfer-Encoding")
if len(lengths) > 1 or len(encodings) > 1:
    raise ValueError("repeated framing header")
if lengths and not (lengths[0].isascii() and lengths[0].isdigit()):
    raise ValueError("bad Content-Length")
```

**3. Authorize in the application, on the resolved resource.** An edge rule is useful as a *second* layer. Then a path the edge misreads
still meets a check that knows what is being served.

**4. Make private responses uncacheable at the source**, and make the CDN obey:

```
Cache-Control: private, no-store
```

Set it by default in the framework and opt *in* to caching for public routes. Turn off CDN rules that cache by file extension regardless of
origin headers. Where the CDN offers it, enable the check that `Content-Type` matches the extension (Cloudflare calls this Cache Deception Armor).

**5. Own the forwarded headers.** The edge deletes client copies of every header the app trusts, then sets its own. The app accepts
them only from the edge (mTLS or a private network). Build absolute URLs from configuration.

**6. Return 404 for unknown path suffixes.** `/account/x.css` shouldn't render `/account`.

| Control | Smuggling | Path bypass | Poisoning | Deception |
|---|---|---|---|---|
| HTTP/2 upstream | ✔ | – | – | – |
| Authorize in the app | limits | ✔ | – | – |
| `no-store` by default | limits | – | – | ✔ |
| Strip and set forwarded headers | – | ✔ | ✔ | – |
| Strict routing | – | ✔ | – | ✔ |

---

## 9. Detecting it

- **Edge and origin request counts that don't match.** Give each request an ID at the edge. Origin requests without one were never seen by the edge.
- **Origin 400s and unknown methods** (such as `XGET` or a method beginning with body text): the fingerprints of glued requests.
- **Private pages with a cache HIT.** Alert when a response that sets a cookie or belongs to an authenticated route has a cache status of HIT.
- **Synthetic checks:** log in as a test user, request `/account/x.css`, then fetch it logged out. It must not return the page. Run
  this in CI against staging, where the CDN configuration is real.

---

## 10. Check your own app

**Where it appears.** Anywhere with a CDN or load balancer in front of an app, so nearly everywhere.

**Know the chain.** Write down each hop, its version, and whether it speaks HTTP/1.1 or HTTP/2 to the next. Many teams find a proxy they had forgotten.

**Test it:**

- [ ] Call the origin directly, by IP address or its internal name, skipping the CDN. It should refuse.
- [ ] From outside, send headers that only your proxy should set (`X-User-Id`, `X-Forwarded-For`, `X-Middleware-Subrequest`). Does the app see your value?
- [ ] Call a protected page with authentication middleware disabled in a test. Does the **handler** still refuse?
- [ ] Try variants of a protected path: `/admin/`, `/Admin`, `/admin;x`, `//admin`, `/%61dmin`. Each must give the same answer.
- [ ] While logged in, open `/account/x.css`. Look at `Age` and `X-Cache`, then open it in a private window.
- [ ] Send an unusual header with a cache-busting query string. Is its value reflected in a cacheable response?

Don't send smuggling probes to a shared or production front end: a successful one can hit another user's request. Use a separate copy of the stack.

**Fix in this order:** `Cache-Control: private, no-store` as the default for authenticated responses; strip inbound identity headers at the edge; authorization in the handler; origin locked to the CDN; HTTP/2 to the origin.

---

## 11. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| Authorization only in middleware, proxy or WAF | One bypass exposes everything | Check at the data access layer |
| Trusting `X-User-Id` or `X-Forwarded-*` from anywhere | Client impersonates the proxy | Strip at the edge, authenticate the edge |
| "We're on HTTP/2" (at the edge only) | Downgraded upstream is still ambiguous | HTTP/2 end to end |
| CDN "cache everything" plus exclusions | Forgotten route leaks private data | Default no-store, allowlist public routes |
| Blocking paths with a denylist | Encodings and variants slip past | Route allowlist; authorize in the app |
| Testing against the app, never through the CDN | The gap is never exercised | Test the deployed path |

---

## 12. Interview questions

**Q1. Why can't a WAF rule fix request smuggling?**
The WAF is another parser with its own opinion about where the request ends. It adds a third reading. Remove the ambiguity (HTTP/2 upstream)
or reject ambiguous messages outright.

**Q2. Cache poisoning versus cache deception?**
Poisoning puts the attacker's content into other users' responses. Deception puts the victim's content where the attacker can
read it. One is prevented by keying or ignoring inputs, the other by never caching private responses.

**Q3. Where should authorization live in a Next.js, Django or Spring app behind a CDN?**
As close to the data as practical: in the query or the service function, using the authenticated principal. Middleware can redirect for
user experience, and an edge rule adds defense in depth. Neither is the only check.

**Q4. A pentester says "header reflected in the response, not exploitable". What do you ask?**
Whether any cache sits in front, and whether that header is part of the key.

---

## Sources

- RFC 9112, HTTP/1.1 (§6.3 message body length, §11.2 request smuggling): https://httpwg.org/specs/rfc9112.html
- James Kettle, *HTTP/1.1 Must Die: The Desync Endgame* (2025): https://portswigger.net/research/http1-must-die
- Martin Doyhenard, *Gotta Cache 'Em All* (2024): https://portswigger.net/research/gotta-cache-em-all
- James Kettle, *Practical Web Cache Poisoning* (2018): https://portswigger.net/research/practical-web-cache-poisoning
- Mirheidari et al., *Cached and Confused: Web Cache Deception in the Wild* (USENIX Security 2020): https://arxiv.org/abs/1912.10190
- Vercel, *Postmortem on Next.js Middleware bypass*: https://vercel.com/blog/postmortem-on-next-js-middleware-bypass
- NVD, CVE-2025-29927: https://nvd.nist.gov/vuln/detail/CVE-2025-29927
