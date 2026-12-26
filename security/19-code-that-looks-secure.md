# 19 — Code That Looks Secure: Hashing, Signatures, Caching

> **Prerequisites:** none. [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md) and [`03-http-parsers-and-caches.md`](03-http-parsers-and-caches.md) help
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md), and your next code review
> **THESIS:** the most dangerous security code isn't missing, it's **present and slightly wrong**. A hash that hides nothing, a signature over something else, a cache that forgot whose answer it holds. All of it passes review, because the right words are there.
> For each mistake this chapter shows the code, a real incident, and the version that holds.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Which tool for which promise](#1-which-tool-for-which-promise)
2. [Hashing](#2-hashing)
3. [Signatures and tokens](#3-signatures-and-tokens)
4. [Caching](#4-caching)
5. [Randomness](#5-randomness)
6. [Encryption](#6-encryption)
7. [Comparing text](#7-comparing-text)
8. [When two of them meet](#8-when-two-of-them-meet)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A guard checks each visitor's pass very carefully. The pass is genuine. But nobody compares the *name on the pass* with the *person*. From outside, everything looks like security.

Code does this too. It says `hash`, `verify` and `cache`, and reviewers nod. The mistake is in one small question nobody asked:

- **Hash:** could somebody simply try all possible inputs?
- **Signature:** *what exactly* was signed, and is it the same thing we use afterwards?
- **Cache:** what did this answer *depend on*, and is all of it in the key?
- **Random number:** could somebody guess it?

These four questions find most of the mistakes below. The examples run: the code is in [`lookalikes.py`](https://github.com/Harut8/system-design/blob/main/security/labs/lookalikes.py), with tests.

---

## 1. Which tool for which promise

Many errors start with the wrong tool. Begin with the promise you need:

| You want… | Use | Not |
|---|---|---|
| To check passwords | Argon2id, scrypt or bcrypt, with their own salt | SHA-256, with or without salt |
| To notice changes **by accident** | SHA-256 | CRC against an attacker |
| To notice changes **on purpose** | HMAC (shared key) or a signature (key pair) | A bare hash: the attacker computes a new one |
| To replace a personal value with a stable stand-in | HMAC with a guarded key, or a random ID in a table | A bare hash |
| To keep something secret | Authenticated encryption (AES-GCM, ChaCha20-Poly1305) through a library | Base64, ECB mode, your own invention |
| A value nobody can guess | `secrets`, `crypto.randomBytes`, `SecureRandom` | `random`, `Math.random`, the time, a UUID you didn't check |
| To store an API key you must recognize | SHA-256 of a **random** 256-bit key | A slow hash: not needed here, and it costs time per request |

The last row surprises people. Slow hashes protect *guessable* secrets. A long random key can't be guessed, so a fast hash is right.

---

## 2. Hashing

**2a. "We hashed it, so it's anonymous."** In 2014 New York published data about millions of taxi rides, with license numbers hidden behind MD5. A developer computed the hash of *every possible* number, about 22 million, and had them all back in about two hours. The hash wasn't broken. There were just too few inputs.

```python
def unhash_phone(digest, prefix, digits):
    for n in range(10**digits):
        phone = f"{prefix}{n:0{digits}d}"
        if hashlib.sha256(phone.encode()).hexdigest() == digest:
            return phone
```

One processor core in plain Python managed almost three million hashes per second in our test. A country's phone numbers are gone within minutes, and graphics cards are thousands of times faster. The same goes for national ID numbers, card numbers, dates of birth, IP addresses, and email addresses (from lists). In data protection terms, a hashed phone number is still personal data.

*Better:* HMAC with a key kept elsewhere, or a random ID.

**2b. A fast hash for passwords.** One scrypt computation with OWASP's recommended settings took 0.28 seconds in the same test. Compare this with three million per second. That difference is the whole protection when the table leaks. [Chapter 20](20-checking-passwords.md) explains step by step how bcrypt and Argon2id do it, and why `==` isn't a password check.

**2c. Secret plus message.** `sha256(secret + message)` looks like a signature. With SHA-256, whoever has one valid value can *append* text and compute the new value without knowing the secret (length extension). Use `hmac.new(key, message, sha256)`: one line, made for this.

**2d. Fields glued together.** `hash(a + b)` is the same for `("ab", "c")` and `("a", "bc")`. This one mistake appears in three chapters: a login cache at Okta ([08](08-passkeys-otp-and-login-flows.md) §9), a blockchain proof cache ([15](15-kernel-runtimes-and-libraries.md) §6), and Valve's payment form ([17](17-lessons-from-researchers-and-bug-bounties.md) §2). Hash `json.dumps([a, b])` or add lengths.

**2e. Shortened hashes.** The first eight hex characters have 32 bits. Among about 77,000 items, two are equal with a probability of one half. Fine for display, wrong as a key or for deduplicating files.

**2f. MD5 and SHA-1 as proof of content.** Two different files with the same value can be made on purpose. Fine against bad disks, not against people.

---

## 3. Signatures and tokens

**3a. Checked one thing, used another.** The signature is correct, and the program reads a field *beside* it:

```python
def amount_trusting(key, request):
    if not hmac.compare_digest(mac(key, request["signed"]), request["signature"]):
        raise PermissionError("bad signature")
    return request["amount"]  # this field was never signed
```

```
amount used: 1000 / amount signed: 1
```

Forged SAML logins work this way: a genuine signed part, and an unsigned one that the application reads ([chapter 17](17-lessons-from-researchers-and-bug-bounties.md) §5). *Better:* the verifying function **returns** the verified data, and nothing else is in reach.

**3b. An empty secret.** ([Chapter 22](22-api-keys-internal-secrets-and-webhooks.md) has more of these, and internal keys.) In April 2026, CVE-2026-41432 described a payment gateway for AI services. Its Stripe webhook secret was empty by default, and an HMAC with an empty key is something **anyone can compute**. Another 2026 advisory (PraisonAI) covers the variant "no secret configured, so skip the check". The comparison itself was correct in both.

```python
if not secret:
    raise RuntimeError("webhook secret is not configured")   # at startup, not at the first request
```

**3c. The token chooses how it is checked.** If the algorithm comes from the token's own header, an attacker writes `none`, or `HS256` and uses your *public* key as the shared secret. A report about 8x8 in 2026 was the second kind. *Better:* `algorithms=["RS256"]`, fixed in code.

**3d. A valid signature from the wrong signer.** In Storm-0558 (2023), Microsoft's mail system accepted tokens signed with a key for *consumer* accounts for company mailboxes. According to Microsoft, the developers assumed the library checked issuer and scope. It didn't ([chapter 09](09-identity-and-saas-chains.md) §5). *Better:* check issuer, audience, expiry and purpose explicitly, and write **one failing test for each**.

**3e. One key for everything.** If a password reset link and a login token are made in the same way, one works as the other. Put the purpose inside:

```python
def token(key, purpose, user):
    return mac(key, json.dumps([purpose, user]).encode())
```

**3f. Parse, then verify.** JSON is read, written again and then checked. Now you verify *your* version: other spaces, other order, and with duplicate keys another meaning. Verify the raw bytes first.

**3g. The library accepts nonsense.** Java's ECDSA check accepted a signature consisting of zeros (CVE-2022-21449, "psychic signatures", versions 15 to 18). You can't prevent that, but a test can notice it: **an empty signature, a signature of zeros, and a changed byte must fail.** Keep it in your test suite, and it also checks every library update.

**3h. The result is ignored.** Some libraries *return* false, others *raise* an error. `verify(sig, data)` without looking at the result compiles and passes the happy test. Only a negative test finds it.

**3i. Comparing with `==`.** It stops at the first difference, and time leaks how far it got. Over a network this is difficult to use, but the fix is free: `hmac.compare_digest`.

---

## 4. Caching

A cache is a claim: *this answer is right for everyone who asks with the same key*. Every bug here is a claim that wasn't true.

**4a. Personal answers in a shared cache.** Four companies, one mistake:

| Incident | What happened |
|---|---|
| **RubyGems**, disclosed July 2026 | An address returned a *freshly made API key* after login. It lacked `Cache-Control: private`. Together with compression headers, the CDN stored the answer and gave the **same key to later callers** at that location for up to an hour. The code dated from 2016. RubyGems revoked all keys of this type and found no evidence of abuse in its logs |
| **Railway**, March 2026 | The CDN was switched on by mistake for some customers' domains. For 52 minutes, logged-in pages could reach other visitors |
| **Loom**, March 2023 | A CDN change caused answers with session cookies to be stored for one second. Whoever asked within this second was logged in as someone else |
| **Ory**, December 2022 | A damaged cache key at the edge: for about three and a half hours, some users appeared as others |

Railway shows why the header belongs in *your* application: **its customers changed nothing.** An answer that says `private, no-store` is safe even when someone else switches on a cache in front.

```python
@app.middleware("http")
async def private_by_default(request, call_next):
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "private, no-store")
    return response   # public pages opt in with their own header
```

**4b. Something is missing in the key.** The role depends on tenant *and* user, but the key contains only the user:

```
user 7 at globex: admin / viewer
```

The left value came from another company's user 7. Ask of every cache: *what did this answer depend on?* Tenant, user, role, language, feature flags, version. For permissions, a wrapper that **demands** the tenant is worth the effort.

**4c. A cached "yes" that outlives its reason.** Checking a token is slow, so the verdict is kept for five minutes. The token expires in ten seconds, or the user is blocked. The cache still says yes:

```python
self.seen[tok] = min(self.clock() + self.ttl, expires)   # never longer than the token
```

For revocation, delete the entry when it happens, or choose a lifetime you'd defend aloud: *"A fired employee keeps access for up to N minutes."* If N sounds bad, it's too long.

**4d. Everybody holds the same object.** The cache returns a list, one caller changes it, and everyone has the change:

```python
@functools.lru_cache
def default_scopes_shared():
    return ["read"]

default_scopes_shared().append("admin")
```

```
default scopes for the next user: ['read', 'admin'] / ('read',)
```

*Better:* cache only things that can't be changed (tuples, frozen objects), or return a copy.

**4e. Errors are cached.** A database hiccup gives an empty permission list, which is then remembered as "no rules". Don't store failures, and never as if they were an answer.

**4f. The cache is trusted more than it's protected.** If objects from Redis are deserialized with `pickle` or `Marshal`, write access to Redis means running code. The Rails audit notes exactly this ([chapter 18](18-what-the-public-archives-show.md) §5). Store JSON, set a password, use TLS.

**4g. Caching decisions about money.** Balance, stock and limits come from the database, in the transaction. A cached value may be *shown* but doesn't *decide* ([chapter 04](04-access-control-logic-and-races.md) §5).

---

## 5. Randomness

**Milk Sad (2023).** A command-line tool for Bitcoin wallets made keys that looked like 256 random bits, but they came from an ordinary generator with a **32-bit** start value taken from the clock. So only about four billion wallets were possible, and an attacker could try them all. At least $900,000 was taken, by the finders' estimate. The maintainers' view was that the command had been misused. Coldcard in [chapter 15](15-kernel-runtimes-and-libraries.md) §7 is a relative.

The number *looks* random in both cases. That's the danger: no test of the output shows it. **Only the source of the randomness counts.**

| Looks fine | Problem |
|---|---|
| `random.choice(...)`, `Math.random()` | Predictable after seeing some outputs. Made for games and statistics |
| `md5(time + user_id)` | Time and user are guessable, hashing adds nothing |
| UUID version 1 or 7 as a secret | Contains the time. Fine as an ID. A version 4 from a good source has 122 random bits, but say so in the code |
| A seed set for tests that reaches production | Everyone gets the same "random" values |

Use `secrets.token_urlsafe(32)`, or your language's equivalent, and nothing else, for anything whose guess would hurt.

---

## 6. Encryption

| Looks fine | Problem | Instead |
|---|---|---|
| Encrypted, so nobody can change it | Without authentication, bits can be changed unread, and error messages can reveal the content (padding oracles) | An *authenticated* mode |
| ECB mode, the default in some libraries when you write just `AES` | Equal blocks give equal results: patterns stay visible | GCM through a high-level library |
| A fixed or repeated nonce with GCM | Two messages with the same nonce reveal their combination, and forging becomes possible | A fresh one per message. Rotate keys long before random nonces repeat |
| The key next to the data, in the same database or backup | One leak gives both | A key service (KMS) |
| Encrypted without context | Anna's encrypted value copied into Ben's row decrypts happily | Bind the row: put table, column and ID in as *associated data* |

The last row is rarely known and easily added. More on this in [`identity/08`](../identity/08-storing-credentials-and-tokens-at-rest.md).

---

## 7. Comparing text

**GitHub, published 2019.** The password reset looked up accounts while ignoring upper and lower case. The Turkish letter `ı` (without a dot) becomes `I` in upper case, exactly like a normal `i`. So `mıke@…` found the account of `mike@…`. The link then went **to the address that was typed**. Practical limits applied, and no abuse is known.

```
reset link goes to: mıke@example.com / mike@example.com
```

Two rules, and either would have sufficed:

1. **After finding the record, use the record.** Send to the *stored* address, never to the typed one.
2. **Normalize once, at the entrance**, store the result, and compare only that. If you check first and normalize later, you've checked a different text.

The same class: path checks before `../` is resolved, blocked words before Unicode normalization, host names with a final dot, and databases that ignore accents or trailing spaces while your code doesn't.

---

## 8. When two of them meet

Single mistakes are often harmless. The incidents above are mostly *pairs*:

```mermaid
flowchart TB
    A["Hash with a length limit"] --> X["Okta 2024: login<br/>with any password"]
    B["Cache for logins"] --> X
    C["Answer creates a secret"] --> Y["RubyGems 2026: one key<br/>for several people"]
    D["No private header"] --> Y
    E["Lookup ignores case"] --> Z["GitHub 2019: link<br/>to a stranger"]
    F["Sends to typed address"] --> Z
```

So review the *seams*: where a hash becomes a key, a signature becomes a decision, or a decision becomes a cached value. The author of each half was right.

---

## 9. Detecting it

| Signal | For |
|---|---|
| `Age:` or `X-Cache: HIT` on an answer to a logged-in request | 4a. Run it as a test every hour |
| Two users with the same session ID or API key | 4a, 5 |
| The same `Set-Cookie` value twice in your logs (store a hash) | Loom's case |
| User ID in the token differs from the user ID in the answer | 4b. Stop the answer, raise an alarm |
| Rejected signatures suddenly **zero** | The check may be off. Send yourself one false webhook per hour |
| Tokens accepted after a user was blocked | 4c |

The false webhook is the most useful of these. A check that never refuses anything looks exactly like a check that isn't there.

---

## 10. Check your own app

**1. Search for the words** (adjust folder and languages):

```bash
grep -rnE 'md5|sha1|createHash|random\.(choice|random|randint)|Math\.random|MODE_ECB|AES/ECB|pickle\.loads|yaml\.load\(' src/ | head -50
grep -rnE 'lru_cache|@cache|cache\.(get|set)|setex|redis\.' src/ | head -50
```

For each hit, ask the question from the start of this chapter. Most are harmless, and a sentence of comment records why.

**2. Is a personal answer cacheable?** Test with a real session:

```bash
curl -s -o /dev/null -D - -H "Cookie: session=$YOUR_TEST_SESSION" https://example.com/api/me | grep -iE '^(cache-control|vary|age|x-cache|cf-cache-status|set-cookie)'
```

Expect `private` or `no-store`, and no `Age`. Then ask the same address **without** the cookie: 401 is right, anything personal is an incident.

**3. Write the five tests that should fail**, for each place that checks a signature:

```python
@pytest.mark.parametrize("bad", ["", "0" * 64, None, VALID[:-1] + ("0" if VALID[-1] != "0" else "1"), OTHER_KEY])
def test_bad_signature_is_refused(client, bad):
    headers = {} if bad is None else {"X-Signature": bad}
    assert client.post("/webhook", content=BODY, headers=headers).status_code in (400, 401, 403)
```

Add for tokens: expired, wrong issuer, wrong audience, wrong purpose, algorithm `none`.

**4. Start the application without each secret.** It must refuse to start. If it runs, find out what it does without.

**5. Two users, one cache.** User A asks, user B asks the same address, compare. Repeat with two *tenants* that have the same user number.

**6. Block a user, then measure** how many seconds until the last request is refused. Write down the number.

**7. Play with the lab:**

```bash
python3 security/labs/lookalikes.py
```

```
phone behind the hash: +37400004217
amount used: 1000 / amount signed: 1
user 7 at globex: admin / viewer
default scopes for the next user: ['read', 'admin'] / ('read',)
reset link goes to: mıke@example.com / mike@example.com
```

In the last four lines, the careless version is on the left.

**Checklist**

- [ ] Passwords: Argon2id, scrypt or bcrypt, with current settings
- [ ] No bare hash of phone, ID or card numbers is called anonymous
- [ ] Verifying functions return the verified data
- [ ] Algorithm, issuer, audience, expiry and purpose are fixed and tested
- [ ] Missing secrets stop the start
- [ ] `private, no-store` is the default, public is the exception
- [ ] Permission cache keys contain the tenant, and lifetimes have a reason
- [ ] Security tokens come from the system's secure generator
- [ ] Emails go to the stored address

**Fix in this order:** private by default (an hour) → negative signature tests → empty secrets → cache keys → password hashing.

---

## 11. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| "It's hashed" as the end of the discussion | Few inputs can be tried | How many possible inputs are there? |
| Testing only that valid signatures pass | `return true` passes too | One test per way to be invalid |
| "The library surely checks that" | Storm-0558 | Read it, and test it |
| `if secret: verify()` | No secret, no check | Refuse to start |
| Trusting `Vary: Cookie` to separate users | Another hop may ignore it | `private, no-store` |
| Cache first, think about the key later | The key *is* the access control | List the dependencies first |
| Your own scheme of hash, salt and secret | Small errors, no reviewers | HMAC, or a well-known library |
| Swapping MD5 for SHA-256 for passwords | Still fast | A slow password hash |

---

## 12. Interview questions

**Q1. An analytics team stores SHA-256 of phone numbers and calls the data anonymous. Your answer?**
Phone numbers are few enough to try all of them in minutes, so it's reversible, and personal data. Use HMAC with a key the analysts don't have, or random IDs, and set retention and access rules accordingly.

**Q2. Why hash passwords slowly but API keys quickly?**
Slowness protects guessable secrets by making each guess expensive. A random 256-bit key can't be guessed at any speed, and it's checked at every request.

**Q3. How would you review a function named `verify_webhook`?**
Which bytes are verified, raw or parsed again? What if the secret is empty or the header missing? Is the algorithm fixed? Does the caller use the verified data? Is there a time limit and protection against repeats? Then I look for the negative tests.

**Q4. After enabling a CDN, some users see other users' profiles. What do you do first, and how do you prevent it?**
Switch off caching for these paths and clear the cache. End the sessions that may have leaked through `Set-Cookie`, then find out from logs who received what. Later: `private, no-store` by default from the application, public by explicit choice, and an hourly test with two accounts.

**Q5. You cache authorization decisions for speed. What must be in the design?**
A key with tenant, user, action, resource and policy version. A lifetime no longer than the token and accepted by the business as revocation delay. Active deletion at revocation. No cached errors. And no use for money or for changing permissions.

---

## Sources

The incidents come from the linked reports, partly by way of search summaries. All measurements are from our own test machine and only show the order of magnitude.

- Taxi data: [Help Net Security, 2014](https://www.helpnetsecurity.com/2014/06/24/improperly-anonymized-taxi-logs-reveal-drivers-identity-movements/)
- RubyGems: [advisory of July 22, 2026](https://blog.rubygems.org/2026/07/22/security-advisory-legacy-api-key-leak.html), [Truffle Security](https://trufflesecurity.com/blog/rubygems-cache-vulnerability)
- Railway: [incident report, March 30, 2026](https://blog.railway.com/p/incident-report-march-30-2026-accidental-cdn-caching)
- Loom: [March 7 incident update](https://www.loom.com/blog/march-7-incident-update)
- Ory: [post-mortem, December 20, 2022](https://www.ory.com/postmortem/post-mortem-2022-12-20)
- Empty webhook secrets: [CVE-2026-41432](https://advisories.gitlab.com/golang/github.com/quantumnous/new-api/CVE-2026-41432/), [PraisonAI advisory](https://advisories.gitlab.com/pypi/praisonai/GHSA-x92v-rpx6-p6cw/)
- Java signatures: [JFrog on CVE-2022-21449](https://jfrog.com/blog/cve-2022-21449-psychic-signatures-analyzing-the-new-java-crypto-vulnerability/). The OpenJDK advisory lists fewer affected versions
- Storm-0558: [Microsoft's investigation](https://msrc.microsoft.com/blog/2023/09/results-of-major-technical-investigations-for-storm-0558-key-acquisition/)
- Milk Sad: [NVD, CVE-2023-39910](https://nvd.nist.gov/vuln/detail/CVE-2023-39910), [Unchained](https://unchainedcrypto.com/milk-sad-issue-results-in-900000-stolen-from-crypto-wallets/)
- GitHub and the dotless i: [write-up on DEV](https://dev.to/jagracey/hacking-github-s-auth-with-unicode-s-turkish-dotless-i-460n)
- OWASP cheat sheets: [Password storage](https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html), [Cryptographic storage](https://cheatsheetseries.owasp.org/cheatsheets/Cryptographic_Storage_Cheat_Sheet.html), [JSON Web Token](https://cheatsheetseries.owasp.org/cheatsheets/JSON_Web_Token_Cheat_Sheet.html), [Web cache security](https://cheatsheetseries.owasp.org/cheatsheets/Web_Cache_Security_Cheat_Sheet.html)
- [RFC 8725: JSON Web Token best current practices](https://www.rfc-editor.org/rfc/rfc8725)
