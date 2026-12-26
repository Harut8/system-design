# 28 — The Edges: Browser Platform, Frameworks, CDN and Defaults

> **Prerequisites:** [`02-browser-chains-to-account-takeover.md`](02-browser-chains-to-account-takeover.md), [`03-http-parsers-and-caches.md`](03-http-parsers-and-caches.md)
> **Feeds into:** [`06-ci-cd-and-package-supply-chain.md`](06-ci-cd-and-package-supply-chain.md), [`12-breaking-the-chain.md`](12-breaking-the-chain.md)
> **THESIS:** modern frameworks blur lines that used to be visible: what runs on the server and what in the browser, what's calculated at build time and what per user, what's internal and what's an address. **Security mistakes gather where a line is no longer visible.** This chapter draws them again.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Server or browser? The line in one file](#1-server-or-browser-the-line-in-one-file)
2. [For one or for all? Pages made in advance](#2-for-one-or-for-all-pages-made-in-advance)
3. [HTML that changes after cleaning](#3-html-that-changes-after-cleaning)
4. [The CDN, and the door behind it](#4-the-cdn-and-the-door-behind-it)
5. [Edge and serverless functions](#5-edge-and-serverless-functions)
6. [Extensions, frames, workers and other roommates](#6-extensions-frames-workers-and-other-roommates)
7. [Headers: a short list with reasons](#7-headers-a-short-list-with-reasons)
8. [Defaults, consoles and leftovers](#8-defaults-consoles-and-leftovers)
9. [Breaking the chain](#9-breaking-the-chain)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

In an old theatre, everyone knows what's stage and what's backstage: there's a curtain. In a modern open one, actors walk through the audience, scenery is built during the play, and part of the play was recorded yesterday. It's exciting, but someone regularly stands in the light who shouldn't, *holding the safe key*.

Web frameworks have become like that. One file contains code for the server and the browser. A page was produced yesterday for everybody, but shows a name. A function looks like an internal helper, and is in fact a public address.

So there are three questions in this chapter, for each piece of code: **Where does this run? For whom was it made? Who can call it?**

---

## 1. Server or browser? The line in one file

**Everything sent to the browser is public.** Not "hidden", not "minified": public. It gets there in unexpected ways:

- **Environment variables with a magic prefix.** `NEXT_PUBLIC_`, `VITE_`, `REACT_APP_` are *copied into the JavaScript* at build time. Someone gets "undefined", adds the prefix, it works, and the secret is on the internet.
- **Properties for client components.** `<Profile user={user} />` sends the whole object to the browser, including the hash, though only the name is displayed. Pass on three fields.
- **Server functions are addresses.** A function with `"use server"` looks like a local call. It's a public POST endpoint, *callable without your button*. So it needs login, authorization and schema at the *start of the function*. A check on the page that contains the button isn't enough.
- **CVE-2025-55183**, December 2025: in React Server Components, a crafted request made a server function return *its own source code*. Anyone with a key written in the code lost it. Secrets from the environment weren't in there.
- **Source maps** contain the original code with comments. Apple's App Store website was delivered with them in November 2025. Anthropic's command-line tool Claude Code shipped one in its npm package in March 2026: around 1,900 files. *Neither was a customer data leak*, but both show how an automatic build decides what's published. Upload maps to the error tool, don't publish them, and check the *finished package* rather than the setting.

```ts
import "server-only";                       // the build fails if a browser file imports this

export async function renameProject(input: unknown) {
  "use server";
  const user = await requireUser();
  const { id, name } = Schema.parse(input);
  await db.project.update({ where: { id, tenantId: user.tenantId }, data: { name } });
}
```

(The shape, not a tested example.)

---

## 2. For one or for all? Pages made in advance

Frameworks save work by producing pages in advance: at build time (static), or on first request with renewal (ISR), or in part. The mistake is always the same: **something personal gets into something shared.**

- A page reads a cookie or header, but is marked as static. The first visitor's version is shown to everyone.
- A call with `fetch` is cached by default or by setting, though it carried the user's token. *Which calls are cached has changed between major versions of Next.js*, so read it for yours.
- `Authorization` or the cookie isn't part of the key ([chapter 19 §4](19-code-that-looks-secure.md#4-caching)).
- Static data files (`/_next/data/...json`) contain more than the page displays, drafts for example.
- The build had access to the *production database*, and its output is public.

**CVE-2025-49826** (Next.js, July 2025) shows the other direction: under certain conditions, an *empty* answer (204) was cached for a static page. Everyone got a blank page. Nothing was stolen, but the page was gone. Errors and empty answers need their own, very short time (*negative caching*).

**The rule:** personal pages are marked dynamic and `private, no-store`. Whatever is shared is produced *without access to the request*. Test with two users and a cache that's switched on, since development mode usually has none.

---

## 3. HTML that changes after cleaning

Users may write formatted text. A cleaner removes scripts. Then comes the browser, which *repairs* HTML when reading it. Sometimes the repair produces something the cleaner never saw. That's **mutation XSS**, and it affects even the best library: DOMPurify had CVE-2024-47875 (deep nesting) and CVE-2025-26791 (a wrong pattern with a certain option).

**DOM clobbering** needs no script at all. An element with `id="config"` appears in old browser logic as `window.config`. If your script asks for `window.config` and finds the *stranger's element*, it uses its address. In 2024 this affected **webpack itself** (CVE-2024-43788): the code that determines where scripts are loaded from could be led astray by an `<img name="currentScript">`. Observed in the learning platform Canvas, with script execution as the result.

1. **Avoid HTML if possible.** Markdown to a small set of elements, or a structured editor format that you render yourself.
2. **Clean at the end**, in the browser, directly before insertion. *Don't change the text afterwards*: no replacement, no second parser.
3. **Keep the cleaner current**, like a security product. Forbid `id` and `name`, or add a prefix.
4. **Trusted Types** (`require-trusted-types-for 'script'`) make the browser refuse plain text at dangerous places. Then only your cleaner can produce HTML. With a strict CSP, this is the strongest net available.
5. **Template syntax**: `{{...}}` in user text on a page rendered by AngularJS or Vue *in the browser* is code. Never mount an app over HTML that contains foreign text.

---

## 4. The CDN, and the door behind it

A CDN with a firewall protects as long as everyone goes through it. The server behind has its own address. That's in old DNS entries, certificates, emails, error messages. **If it answers everyone, the firewall is optional.** Zafran examined this in December 2024, and reported over 120 large companies with reachable servers behind their protection.

*Permitting the CDN's address ranges is a beginning, but not enough*: the attacker can be a customer of the same CDN, and comes from the same addresses. Better, in this order: a **tunnel** from inside (no open port), mutual TLS with **your own** certificate, or a secret header from the CDN that the server checks.

Related:

- **"The client's address"** comes from `X-Forwarded-For`, which *anyone can write*. TrustedSec showed for Azure Front Door that a rule based on it could be satisfied with a header. Take the entry your own last proxy added, counted from the right.
- **Preview deployments** (`pr-123.example.app`) with production data, without a login.
- **Private files** at the CDN: the storage behind it must refuse direct access too.
- **After removal:** purge doesn't reach browsers' caches. Short times for everything that may have to disappear.
- **`Vary`** tells caches which headers change the answer. Missing: one gets another's language, compression or *CORS permission*.

---

## 5. Edge and serverless functions

- **Who may call it?** A function URL without authentication is a public endpoint. So are functions triggered by a queue or bucket to which others can write: **the event is input**, check it.
- **The warm process.** Global variables survive to the *next customer's* call. No user data there ([chapter 26 §3](26-tenants-search-and-quiet-leaks.md#3-the-shared-connection)). `/tmp` survives too.
- **After the answer.** Work continues after the response, or it's frozen and continues at the next call. Finish everything security-related *before* answering.
- **Rights:** one role per function, not one for all.
- **Middleware at the edge isn't authorization.** The Next.js case is in [chapter 03 §5](03-http-parsers-and-caches.md#5-case-study-the-nextjs-middleware-bypass). The route's name can be written in several ways, with language prefix, slash or encoding. Check in the handler.
- **Build is not runtime.** Build variables end up in images and files. Secrets belong to runtime.

---

## 6. Extensions, frames, workers and other roommates

Your page isn't alone in the browser.

**Extensions** read and change pages, *yours included*. **Cyberhaven, December 2024**: an employee was phished, and attackers published a changed version of the company's Chrome extension, which was live for about 31 hours. It took session cookies and tokens for selected services. The extension had about 400,000 users. Reports counted at least 36 extensions in the same campaign. *You can't prevent it as a website.* You can make a stolen session worth less: short, bound to the device, re-authentication before dangerous actions ([chapter 02](02-browser-chains-to-account-takeover.md)). In companies: a list of permitted extensions. If you *publish* one: few rights, check the sender of messages, releases by two people.

| Roommate | Risk | Measure |
|---|---|---|
| **Foreign iframe** | Redirects your page, asks for camera, imitates your login | `sandbox`, and for content from your own origin never `allow-same-origin` together with `allow-scripts`; `allow` empty |
| **You in a foreign frame** | Clickjacking | `frame-ancestors` |
| **Microfrontends** | Several teams, one origin: *one* weak part means all | Same rules and reviews for all, or separate origins |
| **Service worker** | Answers all requests, survives the repair. Caches personal pages past logout | [chapter 24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api); only cache public things; empty on logout |
| **WebAssembly** | Protects memory *outside*, not inside: a C library's errors remain. The code is readable | Treat results as foreign; no secrets in it |
| **WebRTC** | Signalling without rights: anyone joins the room. Peers learn each other's network addresses | Rights per room, short TURN credentials, relay when addresses are sensitive. A TURN server mustn't forward to internal addresses |
| **WebTransport** | Like WebSocket: origin and rights per message are your task | [chapter 24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| **Push** | Text on the locked screen; subscription stays with the old user of a shared device | "New message" without content; bind to session, delete on logout |

---

## 7. Headers: a short list with reasons

```
Strict-Transport-Security: max-age=31536000; includeSubDomains
Content-Security-Policy: default-src 'self'; script-src 'nonce-…' 'strict-dynamic'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'
X-Content-Type-Options: nosniff
Referrer-Policy: strict-origin-when-cross-origin
Permissions-Policy: camera=(), microphone=(), geolocation=()
Cross-Origin-Opener-Policy: same-origin
Set-Cookie: __Host-session=…; Secure; HttpOnly; SameSite=Lax; Path=/
```

- **HSTS** prevents the first request from going out unencrypted, where the network can redirect it. *Increase it slowly*: 5 minutes, a week, a year. `includeSubDomains` also affects the forgotten internal page without a certificate. `preload` is practically irreversible.
- **COOP** separates your window from the one that opened it. `same-origin` breaks login windows (popups) of some providers: there, `same-origin-allow-popups`.
- **Permissions-Policy** decides what frames and foreign scripts may ask for.
- **`__Host-`** makes the browser enforce the cookie's rules, so a subdomain can't plant one.

Headers are *the second line*. None of them repairs a missing check. They determine what a mistake becomes.

---

## 8. Defaults, consoles and leftovers

| Leftover | Found by | Measure |
|---|---|---|
| Default password on an admin interface | Scanners, within hours | Refuse to start with a default ([chapter 22 §4](22-api-keys-internal-secrets-and-webhooks.md#4-internal-keys-part-1-the-default-that-everyone-knows)) |
| Debug mode in production | One error page: at Mail.ru, AWS, SMTP and database data ([1083543](https://hackerone.com/reports/1083543)); at Uber, admin access ([1883806](https://hackerone.com/reports/1883806)) | Startup check: production + debug = stop |
| `.git/`, `.env`, `backup.zip`, `db.sql` | A list of names, in minutes | Deploy *only* the build output |
| API documentation with a "Try it" button | Search engines | Fine for public APIs. Internal: login |
| Comments, `robots.txt`, sitemaps with internal names | Reading | No secrets. Think of them as published |
| Test environment with real data | Certificate lists show its name | Made-up data, login |
| **Framework default** changed in an update | Nobody | Test that *asserts* your security settings |

The last line is the most useful: **write tests for settings.** "The session cookie is `HttpOnly`", "`/admin` without login gives 404", "the CSP contains no `unsafe-inline`". Ten small tests that would have noticed many of the incidents in this track.

---

## 9. Breaking the chain

| Control | Would have cut |
|---|---|
| Checks inside each server function | §1, Next.js middleware |
| Output types, `server-only` | Objects and secrets in the browser |
| Inspect the finished package | Source maps, `.env` |
| No request data in shared pages | §2 |
| Strict CSP + Trusted Types | Mutation XSS, clobbering |
| Tunnel or own certificate to the origin | Going around the firewall |
| Short, bound sessions | Cyberhaven |
| Tests for settings | §7, §8 |

---

## 10. Detecting it

| Signal | Points to |
|---|---|
| Requests at the origin that don't come from the CDN | §4 |
| CSP and Trusted Types reports from *many* users at once | A changed script |
| One user's name in a page from the cache | §2. Stop immediately |
| Server functions called without a previous page view | Direct calls |
| New files in the build output compared with the last one | Maps, `.env` |
| Known secrets' patterns in the delivered JavaScript | §1. Search on each deployment |

---

## 11. Check your own app

**Secrets and maps in the finished build:**

```bash
grep -rnoE 'sk_live_[A-Za-z0-9]{8}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|postgres(ql)?://[^"]{8}' dist .next/static build 2>/dev/null; find dist .next/static build -name '*.map' 2>/dev/null | head
```

**What would npm publish?**

```bash
npm pack --dry-run 2>&1 | grep -iE '\.map|\.env|test|secret'
```

**Public variables with suspicious names:**

```bash
grep -rnE '(NEXT_PUBLIC|VITE|REACT_APP)_[A-Z_]*(SECRET|PRIVATE|PASSWORD|TOKEN|SERVICE_ROLE)' --exclude-dir=node_modules --exclude-dir=.git .
```

**Server functions, one by one.** Does each begin with a check?

```bash
grep -rnA6 --include='*.ts' --include='*.tsx' --exclude-dir=node_modules '"use server"' .
```

**Does the origin answer directly?** Use your server's address. It should fail:

```bash
curl -sk -m 5 -o /dev/null -w '%{http_code}\n' --resolve www.example.com:443:203.0.113.10 https://www.example.com/
```

(`-k` is acceptable *only here*, since the question is whether anything answers at all.)

- [ ] Two users, cache switched on: does either see something of the other?
- [ ] `id="config"`, `name="currentScript"` in formatted text: does it remain?
- [ ] Preview deployments ask for a login
- [ ] Production refuses to start in debug mode
- [ ] Tests for headers, cookies and closed addresses exist
- [ ] Logout empties service worker caches and push subscription

**Fix in this order:** secrets in the build (rotate, then remove) → server functions without checks → debug mode and leftovers → origin → shared pages → headers → Trusted Types.

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Adding the public prefix "so that it works" | Published secret | Call through your server |
| "This function is only called by our button" | Public address | Check in the function |
| Whole object to the client component | Hash in the page source | Three fields |
| Changing cleaned HTML | Cleaning is void | Clean last |
| Firewall as the only protection | Direct access | Close the origin |
| `X-Forwarded-For`, first entry | Invented | From your own proxy |
| HSTS with a year on day one | Internal pages fail | Step by step |
| Security settings only in documentation | An update changes them | Tests |

---

## 13. Interview questions

**Q1. What do you check in a review of a Next.js app?**
Each server function and route handler: login, authorization, schema. Objects passed to client components. Public variables. What's cached, and whether it depends on the user. Middleware isn't the only check. Version and known flaws.

**Q2. We clean HTML on the server with a good library. Is that enough?**
Not entirely: the browser may parse it differently than the server's parser. Clean in the browser before insertion, don't change afterwards, update quickly, CSP and Trusted Types as a net. Better: no free HTML.

**Q3. Why isn't a list of the CDN's addresses sufficient at the origin?**
Other customers of the same CDN come from them too. It must be proven that the traffic goes through *your* configuration: own certificate, secret header or tunnel.

**Q4. A source map was published. How bad is it?**
The code is readable, which is unpleasant but not automatically a breach. Look for secrets, internal addresses and disabled checks in it. Secrets: rotate. Then a check of the finished package in the pipeline.

**Q5. How do you introduce HSTS without breaking things?**
List all subdomains, all with TLS. Short time, watch, increase, then `includeSubDomains`, `preload` last or never. Going back requires `max-age=0` over working HTTPS, and reaches only those who come again.

---

## Sources

**What this rests on:** advisories, companies' reports and press, mostly read as search summaries. React's announcement we read directly, and the Next.js version was checked in the OSV database. HackerOne reports are quoted by title. The shares claimed by security vendors (such as Zafran's) aren't independently checked.

- React: [CVE-2025-55183](https://nvd.nist.gov/vuln/detail/CVE-2025-55183), [React's announcement](https://react.dev/blog/2025/12/11/denial-of-service-and-source-code-exposure-in-react-server-components). Next.js: [CVE-2025-49826](https://vercel.com/changelog/cve-2025-49826)
- Source maps: [Escape, on Apple](https://escape.tech/blog/apple-app-store-source-map-leak/), [InfoQ, on Claude Code](https://infoq.com/news/2026/04/claude-code-source-leak)
- DOMPurify: [CVE-2024-47875](https://nvd.nist.gov/vuln/detail/CVE-2024-47875), [CVE-2025-26791](https://nvd.nist.gov/vuln/detail/CVE-2025-26791). webpack: [CVE-2024-43788](https://advisories.gitlab.com/npm/webpack/CVE-2024-43788/)
- CDN: [Zafran](https://www.zafran.io/resources/breaking-waf-technical-analysis), [Akamai's reply](https://www.akamai.com/blog/security-research/2024/dec/what-you-should-know-about-breakingwaf), [TrustedSec](https://trustedsec.com/blog/azures-front-door-waf-wtf-ip-restriction-bypass)
- Cyberhaven: [company](https://cyberhaven.com/blog/cyberhavens-chrome-extension-security-incident-and-what-were-doing-about-it), [TechCrunch](https://techcrunch.com/2024/12/27/cyberhaven-says-it-was-hacked-to-publish-a-malicious-update-to-its-chrome-extension)
- OWASP: [HTTP Headers](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Headers_Cheat_Sheet.html), [DOM Clobbering](https://cheatsheetseries.owasp.org/cheatsheets/DOM_Clobbering_Prevention_Cheat_Sheet.html), [HSTS](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Strict_Transport_Security_Cheat_Sheet.html)
- Report titles: https://github.com/reddelexc/hackerone-reports
