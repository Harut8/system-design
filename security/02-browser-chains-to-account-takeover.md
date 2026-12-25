# 02 — Browser chains that end in account takeover

> **Prerequisites:** [`identity/02`](../identity/02-sessions-cookies-and-browser-security.md) (cookies, CSRF, XSS, CORS as
> individual topics), [`identity/04`](../identity/04-oauth2-foundations-and-flows.md) §10 (redirect URIs).
> **Feeds into:** [`03-http-parsers-and-caches.md`](03-http-parsers-and-caches.md),
> [`09-identity-and-saas-chains.md`](09-identity-and-saas-chains.md).
>
> **THESIS:** the browser grants trust by **origin** and **site**, and companies hand out membership in both far too easily: to a
> marketing page on a forgotten subdomain, to a tag manager, to a user-content host. Web chains use that borrowed trust to reach the one
> action that turns temporary access into permanent access: **changing how the account is recovered.** Protect that
> action and most of these chains stop being takeovers.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Origin, site, and the trust in between](#1-origin-site-and-the-trust-in-between)
2. [Chain A: script on the page to permanent takeover](#2-chain-a-script-on-the-page-to-permanent-takeover)
3. [Chain B: a forgotten subdomain](#3-chain-b-a-forgotten-subdomain)
4. [Chain C: open redirect plus loose OAuth](#4-chain-c-open-redirect-plus-loose-oauth)
5. [Chain D: password reset and the Host header](#5-chain-d-password-reset-and-the-host-header)
6. [Chain E: two harmless bugs, self-XSS and login CSRF](#6-chain-e-two-harmless-bugs-self-xss-and-login-csrf)
7. [Third-party scripts](#7-third-party-scripts)
8. [Breaking the chains](#8-breaking-the-chains)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

If an attacker's script runs inside your page, it can click your buttons as the logged-in user. It ends when the
tab closes, unless the script uses that minute to change the account's email address. Then the attacker asks for a password
reset, receives it, and owns the account for good.

So there are two questions. **How does someone get to act inside your site?** Through a script injection, an abandoned
subdomain, a third-party script, or a login redirect that goes to the wrong place. **And what can they make permanent once
there?** That second question has a short answer you can protect well: email, password, MFA devices, API keys and
connected apps.

---

## 1. Origin, site, and the trust in between

| Boundary | Defined by | What crosses it |
|---|---|---|
| **Origin** | scheme + host + port | Script inside an origin can do everything the page can |
| **Site** | scheme + registrable domain (`example.com`) | `SameSite` cookies flow between subdomains |
| **Parent domain** | `Domain=example.com` on a cookie | Every subdomain can read it (unless `HttpOnly`) and *set* it |

So `status.example.com` hosted by a vendor, `blog.example.com` on an old CMS, and `app.example.com` with your customers'
data are different origins and the **same site**. `SameSite` does nothing between them. Any subdomain is
therefore part of your application's attack surface, whoever runs it.

---

## 2. Chain A: script on the page to permanent takeover

```
XSS in a comment field
   └─▶ script runs in a victim's logged-in tab           (temporary: ends with the tab)
          └─▶ reads the CSRF token from the page, as any same-origin script can
                 └─▶ changes the account's email address  (no re-authentication asked)
                        └─▶ attacker requests a password reset
                               └─▶ permanent takeover, and the victim is locked out
```

**`HttpOnly` doesn't stop this.** It stops the script from copying the session cookie. The script never needs to: it
makes requests from inside the tab and the browser attaches the cookie. **CSRF tokens don't either**, because they prove that a
request came from your page, and it did.

The link that converts minutes into forever is the email change. If it demands the password or a passkey, the script
has nothing to supply, and the chain ends as "temporary actions in one tab". That's bad, but not a takeover.

**Escalation by audience.** Stored XSS runs for whoever views the page. Support staff and administrators view customer-written
text all day. A customer's "company name" field rendered in an internal admin panel is a path from a free account to
staff privileges, and internal tools usually get the least hardening. This is often called *blind XSS*, because
the attacker never sees the page it fires on.

---

## 3. Chain B: a forgotten subdomain

**How a subdomain is lost.** Marketing creates `promo.example.com` as a CNAME to a hosting provider. The campaign ends, someone
deletes the hosting project, and nobody deletes the DNS record. On providers that let customers claim a name without
proving they own the domain, whoever registers that name next now serves content on `promo.example.com`, with a valid
TLS certificate.

What control of a sibling subdomain opens:

| Trust you extended | What it becomes |
|---|---|
| Session cookie with `Domain=example.com` | Sent to the attacker's server on each visit, `HttpOnly` or not |
| `SameSite=Lax` as the only CSRF defense | Attacker's page is same-site, so cookies flow on POST |
| CORS allowlist `*.example.com` with credentials | Reads authenticated API responses |
| OAuth client allowing any subdomain as redirect URI | Receives authorization codes |
| CSP `script-src *.example.com` | An approved place to host script |
| Your brand | Convincing phishing; password managers that match on domain may offer to fill |

**Cookie tossing.** Even with a host-only session cookie, a subdomain can *set* a cookie for the parent domain. The browser
sends both, the server sees two with one name and can't tell which is which. An attacker can plant their own session (so the
victim adds a card to the attacker's account) or a CSRF token value they know, which defeats an unsigned double-submit check. The
`__Host-` prefix prevents this: browsers refuse a `__Host-` cookie that has a `Domain` attribute.

---

## 4. Chain C: open redirect plus loose OAuth

An open redirect, `app.example.com/go?to=<anywhere>`, is usually filed as low severity. An OAuth client registration that
allows any path under `https://app.example.com/` is usually filed as convenient.

```
authorization request with redirect_uri=https://app.example.com/go?to=https://attacker.example
   └─▶ the authorization server approves: the prefix matches
          └─▶ user is already logged in, so there's no prompt
                 └─▶ code or token arrives at /go, which forwards the browser onward
```

What leaks depends on the flow. With the implicit flow the token is in the URL fragment, and browsers carry fragments
across redirects, so the token itself goes. With the code flow, a code leaks only if the redirector passes query
parameters along or exposes them another way.

**PKCE limits this but doesn't excuse it.** A stolen code is useless without the verifier, *if the victim's own client started the
flow*. When the attacker crafts the authorization request, they pick the challenge and know the verifier. For a public
client that is enough to redeem the code; a confidential client still needs its secret. Exact redirect URI matching, required by
[RFC 9700](../identity/07-oauth-hardening-and-advanced-specs.md), ends the discussion.

---

## 5. Chain D: password reset and the Host header

An app builds its reset link from the incoming request:

```python
link = f"https://{request.headers['Host']}/reset?token={token}"   # wrong
```

Someone requests a reset for the victim's address with a forged `Host` (or `X-Forwarded-Host`, if a framework trusts it). The
victim gets a **genuine email from you**, with a genuine token, pointing at the wrong server. One click, or one mail
scanner following links, and the token is delivered.

The fix is one line: build absolute URLs from configuration. The same pattern affects email verification, invitations and SSO
callback URLs.

Two related token leaks: the reset page loading third-party analytics, which may see the full URL; and tokens that remain
valid after use, after a password change, or after a newer one is issued.

---

## 6. Chain E: two harmless bugs, self-XSS and login CSRF

*Self-XSS* is an injection only its own author can see, such as a private "notes" field. *Login CSRF* lets another site
log you into an account that isn't yours. Bug bounty programs commonly exclude both.

Together: the victim is silently logged into the **attacker's** account, where the attacker's stored script is waiting. It runs in
your origin. The victim's own session was replaced, but the script can still reach whatever the origin holds: data the
previous session left in `localStorage`, a second tab still showing the victim's data, or a login form the victim now fills in.

The general point: **"only affects yourself" is a claim about who is logged in**, and that is something attackers can sometimes
change. Protect the login endpoint from CSRF as you would any other, and clear client-side storage on login and logout.

---

## 7. Third-party scripts

Every `<script src="https://vendor.example/...">` runs in your origin with full authority. Chain A doesn't need an XSS
bug if a chat widget, analytics tag or tag manager is compromised, or if its domain changes hands.

- **2018, British Airways:** a script on the site was modified to copy payment details to a lookalike domain. The UK
  regulator fined the company £20 million.
- **2024, polyfill.io:** a CDN domain embedded by over 100,000 sites was sold, and the new owner served malicious code
  to selected visitors.

Defenses, strongest first: don't load third-party script on login, payment or account pages; self-host a reviewed copy;
put the vendor in a sandboxed iframe on a different origin; use Subresource Integrity (`integrity="sha384-…"`) for
files that are versioned and don't change. SRI doesn't work for tags whose vendor updates them in place, which is most of them.
PCI DSS 4.0 requires an inventory and integrity control for scripts on payment pages for this reason.

---

## 8. Breaking the chains

**1. Step-up on anything that makes access permanent.** This is the shared choke point of chains A to E. Require a fresh
password or passkey check for: email, password, MFA enrolment, recovery options, API key creation, new OAuth grants,
adding an administrator. Check it on the server, at the time of the action. Then notify the **old** email address with a
working "undo", and hold the change for high-value accounts.

**2. A CSP that blocks injected script.** Nonce-based, because host allowlists are routinely bypassable:

```
Content-Security-Policy:
  script-src 'nonce-{random per response}' 'strict-dynamic';
  object-src 'none'; base-uri 'none'; frame-ancestors 'none';
  form-action 'self';
  require-trusted-types-for 'script'
```

`base-uri 'none'` stops an injected `<base>` from redirecting your relative script URLs. `require-trusted-types-for` makes
dangerous DOM sinks reject plain strings, which turns DOM XSS from a review problem into an exception. Roll
out in `Content-Security-Policy-Report-Only` first. A nonce must be unpredictable and never cached.

**3. Shrink the site.** Put user content, marketing sites and vendor-hosted pages on a **separate registrable
domain**, as GitHub does with `githubusercontent.com`. Then losing one costs you nothing in the table in §3.

**4. DNS hygiene.** Delete the DNS record *before* the resource it points to. Keep DNS in code, and run a scheduled job that
compares each CNAME with resources you still own. Use providers that require domain verification.

**5. Cookies:** `__Host-` prefix, `Secure`, `HttpOnly`, `SameSite=Lax` or stricter, plus an `Origin`/Fetch Metadata check that treats
`same-site` as untrusted ([identity/02](../identity/02-sessions-cookies-and-browser-security.md) §4).

**6. Exact matches everywhere:** redirect URIs, CORS origins, `postMessage` origins. In a message handler, compare
`event.origin` for equality. `startsWith("https://app.example.com")` also matches `https://app.example.com.attacker.example`.

| Control | A: XSS | B: subdomain | C: OAuth | D: reset | E: login CSRF |
|---|---|---|---|---|---|
| Step-up on account changes | ✔ ends takeover | ✔ ends takeover | – | – | partial |
| Nonce CSP + Trusted Types | ✔ | – | – | – | ✔ |
| Separate domain for untrusted content | – | ✔ | partial | – | – |
| `__Host-` cookies | – | ✔ | – | – | – |
| Exact redirect URIs | – | ✔ (codes) | ✔ | – | – |
| URLs from config | – | – | – | ✔ | – |

---

## 9. Detecting it

- **CSP violation reports** from real browsers. Noisy because of extensions, so watch for a *new* source on many clients.
- **Email change followed quickly by a reset, from a new device.** This sequence is the takeover itself.
- **Many accounts changing to similar addresses or one domain** in a short window.
- **Certificate Transparency logs**: subscribe to certificates for your domains. An unexpected issuance for `promo.example.com`
  is an early sign of a takeover.
- **DNS records resolving to a provider's "no such app" page**: the state just before a takeover.

---

## 10. Check your own app

**Where it appears.** Any app with rich text, Markdown, file uploads, subdomains, social login or tag managers.

```bash
# Places where text becomes HTML
grep -rnE "dangerouslySetInnerHTML|v-html|innerHTML|\|\s*safe|bypassSecurityTrust|insertAdjacentHTML" src/
# Links built from the request's Host
grep -rnE "request\.(host|get_host|url_root|base_url)|req\.(headers\.host|hostname|get\(.host)|X-Forwarded-Host" src/
```

**Test it, with your own accounts:**

- [ ] Change the email address with only a session cookie. Were you asked to prove who you are? Did the *old* address get a message?
- [ ] Request a password reset with a changed `Host` and with `X-Forwarded-Host`. Read the link in the email.
- [ ] Resolve every DNS record you own. Which CNAMEs point to a service you no longer use?
- [ ] Change the OAuth `redirect_uri` by one path segment. It must be rejected.
- [ ] Upload an `.svg` and an `.html` file. From which domain are they served, and with which `Content-Type`?
- [ ] List the third-party scripts on the login and payment pages. Who can change each one?

**Fix in this order:** re-authentication for email, password and payout changes; dead DNS records; exact redirect matching; scripts off the sensitive pages; then a strict CSP in report-only mode.

---

## 11. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| "We're safe from XSS, cookies are `HttpOnly`" | Script acts from inside the tab | Prevent the script; step-up on key actions |
| Changing email with only a session | Temporary access becomes permanent | Re-authenticate, notify old address, allow undo |
| `Domain=.example.com` for convenience | Weakest subdomain holds everyone's session | Host-only, one origin per app |
| `*.example.com` in CORS, CSP or redirect URIs | Subdomain takeover becomes API access | Exact list |
| User uploads served from the app's origin | An uploaded HTML or SVG file is script in your origin | Separate domain, `Content-Disposition: attachment`, `nosniff` |
| `script-src` with a list of CDNs | CDNs host gadgets that bypass it | Nonce + `strict-dynamic` |
| Internal admin panel exempt from hardening | Customer text runs as staff | Same CSP and escaping, separate origin |

---

## 12. Interview questions

**Q1. Your site has XSS but all cookies are `HttpOnly`. What's the worst case?**
Anything the user can do. The script sends same-origin requests with the cookie attached and can read the responses,
including CSRF tokens. If account recovery details can change without re-authentication, it's a permanent takeover.

**Q2. Why does a subdomain takeover matter if session cookies are host-only?**
It's still same-site, so `SameSite` stops helping. It can set parent-domain cookies (tossing), it may be trusted by CORS,
CSP or OAuth redirect rules, and it is excellent for phishing.

**Q3. Which single control would you add first to reduce account takeover?**
Step-up authentication on changes to credentials and recovery options, with notification to the old address. It is
downstream of nearly every entry point, including ones we haven't thought of, such as a stolen session.

**Q4. Is an open redirect a vulnerability?**
On its own it aids phishing. Its weight comes from who trusts your host: OAuth redirect matching, SSRF allowlists, link
scanners. Check those before deciding.

---

## Sources

- W3C, Content Security Policy Level 3: https://www.w3.org/TR/CSP3/
- W3C, Trusted Types: https://www.w3.org/TR/trusted-types/
- Weichselbaum et al., *CSP Is Dead, Long Live CSP!* (CCS 2016): https://research.google/pubs/csp-is-dead-long-live-csp-on-the-insecurity-of-whitelists-and-the-future-of-content-security-policy/
- draft-ietf-httpbis-rfc6265bis (cookie prefixes, SameSite): https://datatracker.ietf.org/doc/draft-ietf-httpbis-rfc6265bis/
- RFC 9700, Best Current Practice for OAuth 2.0 Security: https://www.rfc-editor.org/rfc/rfc9700
- Squarcina et al., *Can I Take Your Subdomain?* (USENIX Security 2021): https://www.usenix.org/conference/usenixsecurity21/presentation/squarcina
- PortSwigger, password reset poisoning: https://portswigger.net/web-security/host-header/exploiting/password-reset-poisoning
- OWASP Cross Site Scripting Prevention Cheat Sheet: https://cheatsheetseries.owasp.org/cheatsheets/Cross_Site_Scripting_Prevention_Cheat_Sheet.html
