# 08 — Passkeys, OTP and the login flow around them

> **Prerequisites:** [`identity/01`](../identity/01-passwords-mfa-and-passkeys.md) (how TOTP and WebAuthn work),
> [`identity/05`](../identity/05-openid-connect.md) (ID token claims).
> **Feeds into:** [`09-identity-and-saas-chains.md`](09-identity-and-saas-chains.md) (attacks on workforce identity).
>
> **THESIS:** adding passkeys or OTP doesn't make login as strong as a passkey. It makes it **as strong as the weakest way in that still works**:
> the OTP fallback, the reset email, the "Sign in with…" button, the support agent. The cryptography in these methods has held up. What fails, in products from
> Microsoft to popular open-source libraries, is the ordinary code around it: a counter in the wrong place, an option requested but never checked, a
> session issued one step early.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Draw every door](#1-draw-every-door)
2. [OTP: the counter is the security](#2-otp-the-counter-is-the-security)
3. [The half-logged-in state](#3-the-half-logged-in-state)
4. [Passkeys: what breaks in practice](#4-passkeys-what-breaks-in-practice)
5. [Password reset](#5-password-reset)
6. [Social login and account linking](#6-social-login-and-account-linking)
7. [Enterprise SSO: signatures and parsers](#7-enterprise-sso-signatures-and-parsers)
8. [Case study: Retool, 2023, where "MFA" became one factor](#8-case-study-retool-2023-where-mfa-became-one-factor)
9. [Two strange ones worth knowing](#9-two-strange-ones-worth-knowing)
10. [Adding passkeys to an existing app](#10-adding-passkeys-to-an-existing-app)
11. [Code: a flow with the rules built in](#11-code-a-flow-with-the-rules-built-in)
12. [Check your own app](#12-check-your-own-app)
13. [Detecting it](#13-detecting-it)
14. [Anti-patterns](#14-anti-patterns)
15. [Interview questions](#15-interview-questions)
16. [Sources](#sources)

---

## Start here — the whole chapter in plain words

You install a steel front door: passkeys. It's excellent. The house also has a back door (codes by SMS), a window (forgot password), a neighbour with a spare key (Sign in with
Google), and a phone line where a polite voice can ask someone to open up (support).

Burglars don't attack the steel door. So the work isn't finished when passkeys ship. It's finished when every other way in is as strong, or is closed, or at least
rings a bell.

The second lesson is less obvious. Even at the steel door, someone has to check the key properly. Several real products asked for a fingerprint and then didn't look at whether it had been given.

---

## 1. Draw every door

List every path that ends in a session for an existing account. A typical consumer app has more than its team expects:

```
password + OTP ──────────┐
passkey ─────────────────┤
magic link ──────────────┤
social login (×3) ───────┤
reset password ──────────┼──▶ session ──▶ add passkey, change email, create API key
backup code ─────────────┤                          │
"trust this device" ─────┤                          └── now permanent
mobile app API (/v1) ────┤
support agent ───────────┘
```

Two questions decide the real strength:

1. **Which door is weakest?** That is your login strength.
2. **What can a session from the weakest door add?** If a session obtained by SMS code can enrol a new passkey, the attacker leaves with a phishing-resistant credential of their own, and your strongest method now protects *them*.

---

## 2. OTP: the counter is the security

A 6-digit code has a million values. That's tiny. **All of its strength comes from limiting guesses.**

> **Case: AuthQuake (Microsoft, disclosed December 2024).** Researchers at Oasis Security, who already had a password, could guess the TOTP code for Microsoft accounts. Attempts were limited per login session, but
> they could open many sessions in parallel. Codes were also accepted for about three minutes instead of 30 to 90 seconds. On average it took about an hour. The account owner got **no notification** about the failures. Microsoft fixed it by October 2024.

Two mistakes multiplied: the counter lived on the wrong object, and the window was too wide. The arithmetic, from [`labs/login_flow.py`](https://github.com/Harut8/system-design/blob/main/security/labs/login_flow.py):

```
no limit, 24 guesses/s for 70 min, 7 valid codes: 51%
5 guesses per 15 min, one day:  0.14%
5 guesses per 15 min, one year: 41%
```

The third line surprises people. A normal-looking rate limit still loses to patience, since the attacker can run it for a year against many accounts at once. So a limit needs an **end**: after a small number of consecutive failures *with a correct password*, lock the
code method, notify the owner, and require another factor or a password change. Reaching the code prompt at all means someone knows the password, which is an incident in itself.

Rules for any code, TOTP, SMS or email:

| Rule | Why |
|---|---|
| Count failures **per account**, atomically, before comparing | New sessions and parallel requests don't reset it (chapter 04 §5) |
| Accept at most one 30-second step either side | Each extra step adds another valid code |
| A code works once | Otherwise a phished or observed code can be replayed |
| Bind an emailed or texted code to the browser session that requested it | Otherwise someone can be talked into reading out a code for the attacker's login |
| Don't return the code, or whether the *password* was right, in the response | It happens: debug fields in JSON |
| Same response for unknown accounts | See Authy below |

**SMS costs money and leaks.** In *SMS pumping*, bots request codes to premium-rate numbers and share the revenue with a carrier. Elon Musk claimed Twitter was losing about $60 million a year to it (his figure, not audited). Rate-limit sends per number range and country, block countries you don't
serve, and require a CAPTCHA or proof of work before sending. Meanwhile, SIM swapping gives the attacker the number itself.

**Authy, July 2024:** an unauthenticated Twilio endpoint answered whether a phone number was registered. Attackers checked numbers in bulk and published a list they said held 33 million. No codes were stolen, but it's a perfect target list for smishing. This was CVE-2024-39891, a "low-impact" enumeration bug with a large effect.

---

## 3. The half-logged-in state

After a correct password and before the second factor, who is the user? If the answer is "logged in, but with a flag", every endpoint has to remember to check the flag.

> **Case: Better Auth, GHSA-xg6x-h9c9-2m83 (critical, published April 2026).** In this popular TypeScript library, with 2FA enabled and the `session.cookieCache` performance option on, the session created after the *first* step was cached as valid. Later requests read the cache and never
> asked about the second factor. Fixed in 1.4.9. The suggested workaround was to turn the cache off.

Two correct features combined into a bypass. No review of either one alone would have found it.

**Make it unrepresentable.** The first step returns a *pending-login token*: another type, another cookie, another store, accepted only by the second-factor endpoint, valid for five minutes. No session row exists until the last factor succeeds. Then there's nothing to cache by mistake and no flag to forget.

Related doors with the same flaw: a "remember this device" cookie not bound to the user, 2FA enforced in the web app but not on the mobile API, and an OAuth or SSO callback that issues a full session to a user who has 2FA enabled.

---

## 4. Passkeys: what breaks in practice

The core promise holds: the browser signs only for the right domain, so a phishing page gets nothing useful. Here is what has gone wrong around it, all public:

| Layer | Case | What failed |
|---|---|---|
| **Server check missing** | Better Auth passkey plugin, CVE-2026-150676 (December 2026) | `userVerification: "required"` was sent to the browser, and the server verified with "not required". Someone holding the authenticator could sign in without PIN or biometric |
| **Server check missing** | eBay, found by Unit 42 (August 2026) and fixed | Same class: accepted a login without the required verification |
| **Origin from the request** | Better Auth, CVE-2026-134320 | With no origin configured, the expected origin came from the incoming request, so a response made on a sibling subdomain could be accepted. Both plugin bugs are fixed in 1.7.16 |
| **Wrong account** | StrongKey FIDO Server, CVE-2025-26788, fixed in 4.15.1 | Mixed up the "user already named" and "user unknown" flows, so a valid passkey could authenticate a different account |
| **Browser** | CVE-2024-9956, mobile browsers | A page could trigger the cross-device flow by link. An attacker **within Bluetooth range** could then have the victim approve the attacker's login. Fixed in Chrome, Safari and Firefox; Firefox's first fix was bypassed (CVE-2025-10530) |
| **Page integrity** | "Passkeys Pwned", DEF CON 2025 | Script or a malicious extension in the page wraps the WebAuthn calls and registers the attacker's key. No existing key is stolen |
| **Synced storage** | "Pass-ta-key", Unit 42, August 2026 | Malware on a Windows PC could abuse passkeys synced by Google Password Manager; in the worst variant it recovers the key protecting all of them. No in-the-wild use reported at publication |
| **Downgrade** | Proofpoint, August 2025 | A phishing proxy pretends to be a browser without passkey support, so the site offers a weaker method. Demonstrated, not seen in the wild at the time |

Read it by layer. **The first four are server bugs, and they're yours to fix.** The fifth is patched by updating. The sixth is chapter 02's problem. The seventh means the user's machine is already compromised, where a stolen session would do as well. The eighth is §1 again.

What the server must check on each login, following [WebAuthn §7.2](https://www.w3.org/TR/webauthn-3/):

1. The challenge is one **you issued, for this login attempt, not used before**.
2. The origin equals a value from **your configuration**.
3. The RP ID hash matches.
4. The credential belongs to **this account**; if a `userHandle` is present, it matches too.
5. The user-verification flag is set, if you require it.
6. The signature verifies with the stored public key.

Libraries do 2, 3 and 6 well. **Numbers 1 and 4 need your database, so the library can't do them for you.** Number 5 is commonly *off by default*: in Python's `webauthn` package the parameter is `require_user_verification: bool = False`.

The options you send to the browser are a **request**. The attacker controls the client and can ignore them. Anything you require has to be verified in the response.

---

## 5. Password reset

Reset is a login method that needs no password and often skips the second factor.

> **Case: GitLab, CVE-2023-7028 (January 2024, CVSS 10.0).** The reset endpoint accepted a **list** of email addresses. It found the account by one and sent the same link to all. An attacker submitted the victim's address and their own. Exploitation was observed. Accounts with 2FA
> couldn't be fully taken over, though the password could still be reset.

Two habits prevent it. **Validate types at the boundary**: `email` is one string, and a list is an error. **Send to the address in the database**, never to the one in the request.

Reset checklist: random token of at least 128 bits, stored hashed, single use, valid for under an hour; earlier tokens invalidated; link built from configuration (chapter 02 §5); all sessions revoked afterwards; the second factor **still required** after a reset; notification to the owner.

Losing the second factor needs its own process. Backup codes first. Then a slow path with a waiting period and notifications to every known contact, so that the true owner has time to object.

---

## 6. Social login and account linking

"Sign in with Google/Microsoft" gives you claims about a user. The recurring mistake is using the **email** claim as the identity.

| Case | What happened |
|---|---|
| **nOAuth** (Descope, 2023) | In Microsoft Entra, an admin of *any* tenant could set a user's email attribute to anything. Apps that matched accounts by email let the attacker in as the victim. In 2025, Semperis still found 9 of 104 tested SaaS apps vulnerable |
| **Failed startups' domains** (Truffle Security, January 2025) | Buy the expired domain of a dead company, recreate `alice@`, "Sign in with Google", and enter its old Slack, Notion and HR accounts, because the apps trusted email and domain |
| **Pre-hijacking** (Microsoft-supported research, 2022) | The attacker registers with the victim's email *first*. Later the victim arrives by social login, the app merges both, and the attacker's password still works. At least 35 of 75 popular services had some variant |

Rules:

- **Key the account on `(iss, sub)`.** Email is a contact detail that changes hands. (Truffle reported seeing `sub` change in about 0.04% of Google logins at one company. Google disputes that and says to use `sub`. Handle a mismatch with a recovery process, not by falling back to email.)
- **For Entra, include the tenant** (`tid` with `oid`), and check it for single-tenant customers.
- **Link only after proof of both sides.** If a social login brings an email that matches an existing account, ask the person to sign in to that account first.
- **Unverified email means no account yet.** When an address is finally verified, drop every password, session and linked identity created before that moment.

---

## 7. Enterprise SSO: signatures and parsers

SAML signs XML, and XML can be read in more than one way.

> **Case: ruby-saml, CVE-2025-25291 and CVE-2025-25292 (March 2025).** The library used **two XML parsers** in one check: REXML and Nokogiri. A crafted document looked different to each, so the signature was verified on one part while the identity was read from another. Anyone holding a single validly signed document from the
> identity provider could sign in **as any user**. GitLab shipped emergency updates. Six months earlier, CVE-2024-45409 in the same library also allowed forged assertions.

It's chapter 03's theme in another protocol: the thing verified isn't the thing used.

For your app: never write SAML validation yourself; treat the library as critical and patch it within a day; use OIDC for new integrations when the customer allows it; and scope every connection, so that a customer's identity provider can assert **only users in that customer's organization**. Without the last one, the least
careful customer's IdP can log in as anyone in your product.

Newer signature bypasses in Ruby and PHP libraries (December 2025) are in [chapter 17](17-lessons-from-researchers-and-bug-bounties.md) §5, and the second-factor mistakes that get reported most in [chapter 18](18-what-the-public-archives-show.md) §4.

---

## 8. Case study: Retool, 2023, where "MFA" became one factor

> **27 August 2023.** Accounts of 27 cloud customers, all in cryptocurrency, were taken over. One reported downstream loss was about $15 million.

| Link | Detail |
|---|---|
| 1 | Employees received texts, apparently from IT, about a payroll issue, with a link to a fake portal. One logged in |
| 2 | The attacker **phoned**, reportedly with a deepfaked voice of a colleague and knowledge of the office, and got one additional OTP code |
| 3 | That code let them add their own device to the employee's Okta account |
| 4 | The device gave access to the employee's Google account, where Google Authenticator had **synced all TOTP secrets** to the cloud |
| 5 | With those codes: VPN, internal admin system, and changes to customer emails and passwords |

Retool's title for its write-up was *When MFA isn't actually MFA*. The codes had been "something you have" until syncing turned them into "something in your Google account". A policy decision was reversed by a consumer app's new default.

What would have broken it: passkeys or security keys, since a person can't read one out over the phone (links 1 and 2). Requiring an *existing* strong factor to add a device (link 3). Requiring a second person for admin actions on customer accounts (link 5). On-premises customers weren't affected: a different trust boundary held.

---

## 9. Two strange ones worth knowing

**Okta and the 52-character username (October 2024).** To cache logins for one directory feature, Okta made a key with `bcrypt(userId + username + password)`. Bcrypt **ignores input beyond 72 bytes**. With a long enough username, the password fell off the end, so a cached login could succeed with *any* password. It needed several
conditions (no MFA, a previous cached login, a username of 52 characters or more), and it was live for three months. You can reproduce the core in a few lines with `bcrypt` 4.x:

```python
uid, name = "0" * 20, "a" * 52
h = bcrypt.hashpw((uid + name + "correct-password").encode(), bcrypt.gensalt())
bcrypt.checkpw((uid + name + "anything").encode(), h)   # True
```

Version 5 of the Python package raises an error instead. Don't concatenate fields into a password hash, and don't use a password hash as a cache key: HMAC-SHA-256 over length-prefixed fields does that job.

**Memory-leak bugs steal sessions, not passwords.** CitrixBleed (CVE-2023-4966) and MongoBleed (CVE-2025-14847, on CISA's exploited list since 29 December 2025) let outsiders read chunks of server memory. What's in there is live session tokens, for which MFA has already been passed. After such a patch, **end all sessions** and rotate the credentials that passed through that process.

---

## 10. Adding passkeys to an existing app

A rollout that raises real strength, rather than adding one more door:

| Phase | Do | Security effect |
|---|---|---|
| 1. Offer | Prompt after a normal login. **Require a fresh strong check before enrolment.** Email the user on each new passkey | Adoption. Attackers can't enrol silently |
| 2. Prefer | Users with a passkey see it first. Choosing a weaker method shows friction and raises a risk flag | Downgrade becomes visible |
| 3. Restrict | Once a user has two passkeys (or one that's synced plus recovery codes), let them **disable password, SMS and email code**. Make it the default for admins | The strong door is now the only door |
| 4. Recover | Slow, notified recovery: waiting period, alerts to all contacts, identity check for high-value accounts | Recovery stops being the easy path |

Decisions you'll face:

- **Synced or device-bound?** For consumers, synced: losing a phone is far likelier than malware on it, and synced passkeys still stop phishing. For administrators and people who can move money, device-bound security keys, enforced through attestation.
- **`userVerification`:** use `required` and *check it* if the passkey replaces both password and second factor.
- **RP ID:** the registrable domain (`example.com`) lets every subdomain request a login. If you host user content on a subdomain, choose `app.example.com`. You can't change it later without re-enrolling everyone.
- **Backup-state flag:** store whether the passkey is synced. If a later response contradicts a device-bound claim, treat it as suspicious.
- **Sessions still get stolen.** Passkeys protect the login. An infostealer takes the cookie afterwards ([chapter 09](09-identity-and-saas-chains.md) §2).

---

## 11. Code: a flow with the rules built in

[`labs/login_flow.py`](https://github.com/Harut8/system-design/blob/main/security/labs/login_flow.py) uses the real `webauthn` library. The first factor returns a pending token and nothing else:

```python
def first_factor_ok(self, user_id: str) -> str:
    """Call after the password check. Returns a pending token, never a session."""
    token = secrets.token_urlsafe(32)
    self.pending[token] = Pending(user_id, self.clock() + PENDING_TTL, secrets.token_bytes(32))
    return token
```

The passkey step shows which checks are yours and which are the library's:

```python
challenge, p.challenge = p.challenge, secrets.token_bytes(32)  # single use, even on failure
passkey = user.passkeys.get(credential.get("id"))
if passkey is None:  # looked up under this user, not in a global table
    raise Denied("unknown passkey")
result = verify_authentication_response(
    credential=credential,
    expected_challenge=challenge,
    expected_rp_id=RP_ID,
    expected_origin=ORIGIN,                 # from configuration
    credential_public_key=passkey.public_key,
    credential_current_sign_count=passkey.sign_count,
    require_user_verification=True,         # the library default is False
)
```

The test file is the part to copy. **Each test is a public incident:**

| Test | Incident |
|---|---|
| `test_first_factor_does_not_create_a_session` | Better Auth cookie cache |
| `test_otp_budget_is_per_account_not_per_session` | AuthQuake |
| `test_old_code_rejected` | AuthQuake |
| `test_user_verification_enforced` | Better Auth passkey plugin, eBay |
| `test_sibling_origin_rejected` | Better Auth, CVE-2026-134320 |
| `test_other_users_passkey_rejected` | StrongKey |
| `test_reset_goes_only_to_the_stored_address` | GitLab |

Write the same seven against your own endpoints. The lab keeps state in dictionaries, for clarity. In your app, "check and increment" and "read and invalidate" must each be **one atomic database operation**, or the race in chapter 04 brings AuthQuake back.

---

## 12. Check your own app

An hour, against staging, with two test accounts:

- [ ] List all doors (§1), including mobile API versions, support tools and SSO callbacks. Is 2FA enforced on each?
- [ ] After the password step only, call five authenticated endpoints with whatever cookie you hold. All must return 401.
- [ ] Submit ten wrong codes across ten *new* logins. Does it lock? Did the owner get an email?
- [ ] Send 20 wrong codes in parallel. Does the counter say 20?
- [ ] Use one valid code twice.
- [ ] Reset the password on an account with 2FA. Are you asked for the second factor? Do old sessions die?
- [ ] Send `{"email": ["a@…", "b@…"]}` to reset, invite and verify endpoints.
- [ ] Register with an unverified email, then sign in by Google using that email. What happened to the first password?
- [ ] `grep -rnE "require_?[uU]ser_?[vV]erification|userVerification"`: is it checked on the server, for registration **and** login?
- [ ] `grep -rnE "expected_?[oO]rigin"`: is it a constant or configuration?
- [ ] From a session created by the weakest method, try to add a passkey. Were you asked to prove anything?
- [ ] Which version of your auth library is running, and who gets its security advisories?

---

## 13. Detecting it

- **Second-factor failures after a correct password.** This is the highest-value signal in the chapter: the password is known. Notify the user.
- **New authenticator enrolled within an hour of a login from a new device**, or right after a reset.
- **Weaker method used by someone with a passkey.** Rare for real users.
- **OTP sends per country and number prefix**, for pumping.
- **Passkey responses failing on origin or user verification.** Real browsers never cause this, so any occurrence is a bug or a probe.

---

## 14. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| "We support passkeys, so we're phishing-resistant" | The SMS fallback isn't | Let users and admins turn fallbacks off |
| `session.mfa_verified = False` | One forgotten check, or one cache, is a bypass | Pending token of a different type |
| OTP limit per session or per IP | Parallel sessions and proxies | Per account, atomic, with an end |
| Requesting user verification without checking the flag | Client ignores it | Verify on the server |
| Matching accounts by email | nOAuth, expired domains, pre-hijacking | `(iss, sub)`; explicit linking |
| Reset that logs you in directly | Skips the second factor | Reset, then a normal login |
| Support can disable MFA on request | Voice phishing wins | Waiting period and second approver |

---

## 15. Interview questions

**Q1. You added passkeys. What must be true before you can claim phishing resistance?**
No phishable path to a session may remain for that account: fallback codes, reset and support recovery included. Until then you've improved convenience and the average case, not the worst one.

**Q2. Six-digit codes, five attempts per 15 minutes. Good enough?**
For a day, yes: about 0.14%. Over a year it's about 40%, against a patient attacker who has the password. Add a cap on consecutive failures that forces another factor, plus a notification.

**Q3. Which WebAuthn checks can't your library do?**
That the challenge was issued for this attempt and not used before, and that the credential belongs to the account being logged in. Both need your state. Also confirm that user verification is enforced, as it's frequently optional.

**Q4. A user signs in with Google, and the email matches an existing password account. What do you do?**
Don't merge automatically. Ask them to authenticate to the existing account, then link `(iss, sub)`. If the existing account's email was never verified, discard its credentials.

**Q5. Are synced passkeys acceptable, given Pass-ta-key?**
For most users, yes. It requires malware on the machine, which could also steal sessions, while phishing at scale is the everyday threat they do stop. For administrators, use device-bound keys.

---

## Sources

- Oasis Security's AuthQuake, summarized by the Cloud Security Alliance: https://cloudsecurityalliance.org/blog/2025/01/28/oasis-security-research-team-discovers-microsoft-azure-mfa-bypass
- Better Auth 2FA bypass, GHSA-xg6x-h9c9-2m83: https://github.com/advisories/GHSA-xg6x-h9c9-2m83
- Better Auth passkey user verification, CVE-2026-150676: https://github.com/advisories/GHSA-4wqm-cxm3-pwvq
- Better Auth passkey origin, CVE-2026-134320: https://github.com/advisories/GHSA-98cg-qghr-qmqx
- StrongKey FIDO Server, CVE-2025-26788: https://cve.circl.lu/vuln/cve-2025-26788
- OffSec on CVE-2024-9956: https://www.offsec.com/blog/cve-2024-9956/
- SecurityWeek on "Passkeys Pwned": https://www.securityweek.com/passkey-login-bypassed-via-webauthn-process-manipulation/
- BleepingComputer on Unit 42's Pass-ta-key: https://www.bleepingcomputer.com/news/security/new-pass-ta-key-attacks-let-malware-hijack-google-synced-passkeys/
- Proofpoint, *FIDO authentication downgrade*: https://www.proofpoint.com/us/blog/threat-insight/dont-phish-let-me-down-fido-authentication-downgrade
- NVD, GitLab CVE-2023-7028: https://nvd.nist.gov/vuln/detail/CVE-2023-7028
- NVD, Twilio Authy CVE-2024-39891: https://nvd.nist.gov/vuln/detail/CVE-2024-39891
- Descope, nOAuth: https://www.descope.com/blog/post/noauth
- Truffle Security, *Millions at Risk Due to Google's OAuth Flaw*: https://trufflesecurity.com/blog/millions-at-risk-due-to-google-s-oauth-flaw
- MSRC, *Pre-hijacking attacks*: https://msrc.microsoft.com/blog/2022/05/pre-hijacking-attacks
- GitHub Security Lab, ruby-saml parser differentials: https://github.blog/security/sign-in-as-anyone-bypassing-saml-sso-authentication-with-parser-differentials/
- Retool, *When MFA isn't actually MFA*: https://retool.com/blog/mfa-isnt-mfa
- Okta advisory, usernames above 52 characters: https://trust.okta.com/security-advisories/okta-ad-ldap-delegated-authentication-username/
- Rapid7, MongoBleed: https://www.rapid7.com/blog/post/etr-mongobleed-cve-2025-1484-critical-memory-leak-in-mongodb-allowing-attackers-to-extract-sensitive-data/
- W3C, WebAuthn Level 3: https://www.w3.org/TR/webauthn-3/
