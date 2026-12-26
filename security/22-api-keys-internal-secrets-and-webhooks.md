# 22 — API Keys, Internal Service Secrets and Webhooks

> **Prerequisites:** [`19-code-that-looks-secure.md`](19-code-that-looks-secure.md) §3 (signatures)
> **Feeds into:** [`identity/12`](../identity/12-workload-and-service-identity.md) (services without shared secrets), [`identity/08`](../identity/08-storing-credentials-and-tokens-at-rest.md) §6 (key format and storage)
> **THESIS:** checking that a key is *known* is the easy tenth of the work. The incidents are in the rest: the key of someone who has left, one key for all services, a secret copied from the example file, an "internal" header anyone can send, a webhook secret that's empty.
> **Ask of every key: who holds it, what may it do, where, until when, and how do we take it back today?**

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Four kinds of keys](#1-four-kinds-of-keys)
2. [API keys you give out: validation beyond "it exists"](#2-api-keys-you-give-out-validation-beyond-it-exists)
3. [API keys you received: BeyondTrust, Sourcegraph, Google](#3-api-keys-you-received-beyondtrust-sourcegraph-google)
4. [Internal keys, part 1: the default that everyone knows](#4-internal-keys-part-1-the-default-that-everyone-knows)
5. [Internal keys, part 2: "it says it's internal"](#5-internal-keys-part-2-it-says-its-internal)
6. [Internal keys, part 3: a better call, step by step](#6-internal-keys-part-3-a-better-call-step-by-step)
7. [Receiving webhooks: the check that didn't run](#7-receiving-webhooks-the-check-that-didnt-run)
8. [Sending webhooks: you're the target too](#8-sending-webhooks-youre-the-target-too)
9. [Rotation and revocation: slower than you think](#9-rotation-and-revocation-slower-than-you-think)
10. [Breaking the chain](#10-breaking-the-chain)
11. [Detecting it](#11-detecting-it)
12. [Check your own app](#12-check-your-own-app)
13. [Anti-patterns](#13-anti-patterns)
14. [Interview questions](#14-interview-questions)
15. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A hotel has keys for guests, for cleaners, and one for the cellar where only staff go. Things that go wrong:

- **A guest leaves and keeps the key.** The door checks whether the key fits, and it still does.
- **All staff share one key.** When a cleaner loses it, the safe is open too, and nobody can say who was in there.
- **The key came with the lock.** The hotel never changed it. *Every hotel with this lock has the same one.*
- **Someone says "I'm staff" at the cellar door**, and that's enough, because "only staff come down here".
- **A courier brings a letter "from the bank".** The hotel has a rule to check the seal. But nobody ever told it what the seal looks like, so every seal is accepted.

In software these are the API key, the internal service key, the default secret, the trusted header and the webhook. The repairs are also the hotel's: names on keys, few doors per key, an end date, changing the lock on the first day, and *no seal on file means no letter*.

---

## 1. Four kinds of keys

| Key | Who creates it | Who checks it | Typical failure |
|---|---|---|---|
| **Issued API key** | You, for customers | You | Checked for existence, not for permission |
| **Received API key** (Stripe, OpenAI, cloud) | A vendor, for you | The vendor | Leaks, and can do far more than you use |
| **Internal key** between your services | You, for yourself | You | Shared, default, never changed, or only a header |
| **Webhook secret** | Sender or receiver | The receiver | Empty, not checked, or logged |

All four are *bearer* secrets or shared secrets: whoever has the value has the power. That's why most of this chapter is about making the value worth less. Where you can avoid a stored secret altogether (workload identity, cloud roles, mTLS), do that first. [`identity/12`](../identity/12-workload-and-service-identity.md) shows how.

How common are leaks? GitGuardian counted about 29 million new hardcoded secrets in public GitHub commits in 2025. More telling: of the secrets it had confirmed as valid in **2022**, **64% still worked in January 2026**. Finding them isn't the hard part. *Nobody dares to switch them off.*

---

## 2. API keys you give out: validation beyond "it exists"

This is what many APIs do, correctly hashed and all:

```python
def check_careless(self, key):
    return self.rows.get(self._digest(key))
```

Then Ann leaves the company:

```
careless, after Ann has left           True
careful, after Ann has left            refused: key
```

It's a real pattern in disclosed reports (we list them by title, see Sources):

| Report | The gap |
|---|---|
| **Mozilla** Bugzilla ([4000084](https://hackerone.com/reports/4000084)) | The API key of a *disabled* account still worked on one family of routes |
| **HackerOne** ([1577940](https://hackerone.com/reports/1577940), [2081930](https://hackerone.com/reports/2081930)) | A banned user got around the ban with an API key |
| **Frontegg** ([2149124](https://hackerone.com/reports/2149124)) | Users could change the settings of API keys to gain rights |
| **CoinMate** ([3670955](https://hackerone.com/reports/3670955)) | Requests were signed, but **address and content weren't part of the signature** |
| **AWS** Bedrock ([3702072](https://hackerone.com/reports/3702072)) | A second endpoint accepted API keys outside the documented deny rule and logging |

The common cause: *login* and *API key* are two entrances, and rules get added to the first. A complete check has seven questions:

1. Is it well formed? (Refuse 10,000 characters before the database sees them.)
2. Do we know its hash?
3. Is it expired or revoked?
4. **Is its owner still active**, and is the customer's account?
5. **May it do this?** Scope by action, not just "read/write".
6. **On this object, for this customer?** Take the tenant from the key, never from the request.
7. Is it within its limits (rate, address, money)?

```python
def check(self, key, scope, tenant, now=None):
    row = self.rows.get(self._digest(key))
    if row is None or row.revoked or (now or time.time()) >= row.expires or row.owner not in self.active_owners:
        raise Denied("key")
    if scope not in row.scopes or tenant != row.tenant:
        raise Denied("permission")
    return row
```

Five more rules that cost little:

- **One prefix per type** (`acme_live_…`), so scanners and people recognize it.
- **Header only.** Keys in a URL end up in logs, browser history and the `Referer` header.
- **Show it once**, store SHA-256 of it. It must be random with 128 bits or more. (Why no slow hash: [chapter 20](20-checking-passwords.md).)
- **Creating a key is a sensitive change**: ask for the password or passkey again, and send an email. An API key is a favourite way to *stay* after a stolen session.
- **A key can't create a stronger key**, or a new user.

If you cache validation results, the cache lifetime is your revocation delay. And key the cache with the hash of the *whole* key: LiteLLM used the first 20 characters ([chapter 15](15-kernel-runtimes-and-libraries.md)).

---

## 3. API keys you received: BeyondTrust, Sourcegraph, Google

**BeyondTrust, December 2024.** The company sells remote support software. According to its account, attackers used a flaw in a third party's application to reach one of its cloud resources, and **found an infrastructure API key there**. It worked in *another* cloud account, the one running the support product. With it they reset passwords in **17 customers' instances**, among them the US Treasury's. Parts of the chain remain disputed.

```
flaw in someone's app ──▶ one cloud asset ──▶ API key found there
   ──▶ valid in a different account ──▶ reset customers' passwords ──▶ customers' desktops
```

The key crossed a border that the network didn't. *A key is a path between two systems that no diagram shows.*

**Sourcegraph, August 2023.** A pull request in a public repository contained a site administrator's token. It lay there for over six weeks before someone used it, gave their own account admin rights, and raised limits so others could use the paid AI features for free. What revealed it was a jump in API use. A narrower token would have made it a nuisance.

**Google Cloud keys and Gemini, February 2026.** For years, Google described keys such as those for Maps as *not secret*: they sit in websites by design. New keys were unrestricted by default, valid for every API enabled in the project. Then teams switched on Gemini in the same project, and **the public Maps key now opened Gemini**, with its files and its bill. Truffle Security found 2,863 such live keys in public web pages. Google first called it intended, later changed it.

> **The lesson of the three.** The value never changed. What it could *do* did, or was larger than anyone remembered. Write down for each received key: what it opens, from where, with what limit. Restrict it at the vendor, and **use one project or account per purpose**.

**What belongs in the browser or app?** Anything you ship to users is public, minified or not. The HackerOne archive is full of secret keys in JavaScript and Android apps. A *publishable* key (Stripe `pk_`, Supabase `anon`) is made for this and safe only with its rules behind it, such as row-level security. A *secret* key (`sk_`, `service_role`) belongs on your server, behind an endpoint that checks the user. Check names such as `NEXT_PUBLIC_` and `VITE_`: the prefix *publishes* the variable.

---

## 4. Internal keys, part 1: the default that everyone knows

Many systems have a line like this in the example configuration:

```bash
INTERNAL_SERVICE_API_KEY=change-me-please
```

**Unstract, CVE-2026-156184 (December 2026).** Exactly this. The document-processing product shipped a **default `INTERNAL_SERVICE_API_KEY`**, printed in its public sample file. Its internal routes accepted it, and they returned data across customers. Whoever could reach the port and read GitHub was an internal service. The fixed version (0.207.0) has *no* default and binds the ports to localhost.

Others with the same line in 2026:

| Product | Known value | Result |
|---|---|---|
| **Crawl4AI**, CVE-2026-56265 | Signing key for login tokens, in the source | Anyone makes a token for any user. Fixed in 0.8.7: a random key is generated |
| **LightRAG**, CVE-2026-61740 | The same, plus a public route | API key protection bypassed |
| **WuKongIM**, CVE-2026-145558 | Signing key of the manager API | Administration without login |

We found no reports of attacks on these four. But this class needs no skill: the value is a search away.

**Why does it survive reviews?** Because everything *works*. No test fails, the setting has a name with "secret" in it, and a warning in the documentation reads like diligence. So the program must refuse:

```python
def load_secret(environment, name):
    value = environment.get(name, "").strip()
    if len(value) < 32 or any(word in value.lower() for word in PLACEHOLDERS):
        raise RuntimeError(f"{name} is missing, too short or a placeholder")
    return value.encode()
```

```
start with the example file's key      refused: INTERNAL_KEY is missing, too short or a placeholder
```

Generate the value in the installer, for instance with `openssl rand -hex 32` (hex can't contain one of the forbidden words by chance). If you publish software that others install, **leave the example empty**. A default secret is a published one.

---

## 5. Internal keys, part 2: "it says it's internal"

Sometimes the check isn't a key at all. It's a sentence.

- **Nacos, CVE-2021-29441 (9.8).** This configuration server let requests through without login if the header said `User-Agent: Nacos-Server`. It was meant for its own servers talking to each other.
- **Milvus, CVE-2025-64513 (critical).** The vector database's proxy treated a request as internal if the header `sourceID` carried a certain **constant from the source code**. Result: full administrator rights without a password.
- **Next.js, CVE-2025-29927.** A header the framework used internally made it skip the middleware, login check included ([chapter 03](03-http-parsers-and-caches.md)).

Three products, one thought: *"only our own component sends this"*. HTTP has no such thing. **Whatever a component can write, a stranger can write.**

The homemade version is more common than any of them:

```python
def internal_careless(shared, headers):
    if headers.get("X-Internal-Key") != shared:
        raise Denied("key")
    return headers.get("X-User")
```

```
shared key, user of my choice          admin
```

Here there's a real key, and the design still fails in four ways:

1. **All services share it.** Whoever takes the image resizer can call the ledger.
2. **The caller names the user**, without proof. One stolen key means *being everyone*.
3. **It's hard to change**: twenty services at the same moment. So nobody does.
4. **It's in every log** that records headers, and in twenty environments.

And often the internal route sits on the *same server* as the public one, one forgotten proxy rule away. An SSRF hole ([chapter 01](01-ssrf-to-cloud-account-takeover.md)) turns "not reachable from outside" into "reachable".

---

## 6. Internal keys, part 3: a better call, step by step

Take the first step that's possible for you, then the next:

| Step | What you gain | What remains |
|---|---|---|
| 0. Network only | Little | Anyone inside is trusted |
| 1. One key **per caller**, list of permitted routes per caller | You know who called; a loss stays small | The key travels with each request |
| 2. **Sign** the call instead of sending the key | An overheard request can't be changed or reused | You manage keys |
| 3. **Short-lived tokens or certificates** from the platform (Kubernetes service accounts, cloud roles, mTLS with SPIFFE) | No long-lived secret at all | You run or buy the platform |

If you're in one cloud or cluster, go straight to step 3. It's usually less work than doing step 2 properly.

Step 2, from [`service_keys.py`](https://github.com/Harut8/system-design/blob/main/security/labs/service_keys.py). What goes into the signature decides everything:

```python
def _message(caller, audience, method, target, body, stamp, nonce, user):
    parts = [caller, audience, method, target, hashlib.sha256(body).hexdigest(), stamp, nonce, user]
    return json.dumps(parts).encode()  # a list keeps the borders between the fields
```

| Part | Without it |
|---|---|
| `audience` | A call meant for "reports" is replayed at "ledger" |
| method, address **with query** | `GET` becomes `DELETE`; `?force=1` is added (CoinMate's gap) |
| hash of the body | The amount changes |
| time and one-time value | The call is repeated |
| user | The caller stays honest, someone in between becomes admin |

```
billing refunds                        ('billing', 'ann')
the same call again                    refused: repeat
other amount, same signature           refused: signature
refund with the mail service's key     refused: permission
```

The last line matters most. The signature was *right*, the mail service really was the mail service. **It just may not do refunds.** Authentication without a list of permissions is half a check.

Some honest limits: the memory of used values must be shared between instances (Redis with an expiry), or a repeat goes to another one. The user is only as true as the caller. For sensitive actions pass on *proof*, such as a short-lived token from your login service that names the user ([`identity/12` §7](../identity/12-workload-and-service-identity.md#7-propagating-end-user-context-across-services)). And for a standard format use HTTP Message Signatures (RFC 9421) instead of your own.

**At the edge:** the public proxy removes *all* headers that have an internal meaning (`X-User`, `X-Internal-*`, `sourceID`) from incoming requests. Internal routes get their own port, or better their own hostname, that the public proxy doesn't know.

---

## 7. Receiving webhooks: the check that didn't run

[Chapter 13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid) covers payment webhooks and has a complete handler. The 2026 advisories show that the *mathematics* is never the problem:

| Product | What happened | Class |
|---|---|---|
| **New API**, CVE-2026-41432 | Stripe secret **empty by default**: anyone can compute an HMAC with an empty key. Free credit | Empty means valid |
| **Coolify**, CVE-2026-41896 | New apps had **no** GitHub secret, treated as an empty key: a stranger triggers deployments | Empty means valid |
| **PraisonAI**, CVE-2026-57122 | Variable not set, check skipped, on a fresh installation | Missing means skip |
| **Symfony Twilio**, CVE-2026-47212 | The signature was **never checked**, *even with a secret configured* | Not connected |
| **n8n**, CVE-2026-21894 | The Stripe trigger never called the check | Not connected |
| **Symfony Mailomat**, CVE-2026-48747 | The **sender's header chose the algorithm** | Attacker chooses |

The middle group is the unpleasant one. The user did everything right, entered a secret, and it had no effect. **You only notice if you test with a wrong signature.** So that test isn't optional, even for a well-known library.

What a receiver has to do, in order:

1. Read the **raw bytes**, with a size limit, before any JSON parsing.
2. Find the secret for *this* sender or customer. None: error and alarm, never "accept".
3. Check the signature with a **fixed** algorithm, in constant time.
4. Check the time, if the sender signs it. GitHub signs only the body, so repeats must be harmless.
5. Remember the event's ID, and make a second delivery do nothing.
6. **Check it belongs together.** The signature says "Shop A sent this". Does the order inside belong to Shop A?
7. Answer quickly, work through a queue.
8. For anything valuable, treat the event as a hint and **ask the sender's API** for the current state.

**Events overtake each other.** "Cancelled" arrives, and *after it* a delayed "active" from earlier. Whoever simply writes the last one received gives a cancelled customer access again. Compare the event's own time or version with the stored one, and ignore older ones, or use point 8, which solves it completely.

One secret per customer *and* point 6 go together. With a single secret for all, or without 6, one of your customers can write events for another. And a webhook that starts a deployment or a CI job is remote code execution with a signature in front, so protect it like one.

---

## 8. Sending webhooks: you're the target too

If your product sends webhooks, three things turn around.

**1. Customers give you an address, and your server calls it.** That's SSRF as a feature. The archive has it at Omise ([508459](https://hackerone.com/reports/508459), whose title says it led to AWS keys, and [1716069](https://hackerone.com/reports/1716069), with DNS rebinding) and at HackerOne itself ([2301565](https://hackerone.com/reports/2301565)). It's used in real break-ins: at **Mittwald** in 2026, an attacker changed an extension's webhook address over 2,000 times to probe internal services ([chapter 21 §2](21-mcp-security.md#2-case-study-mittwald-november-2026)). Allow only `https:`, check the address *actually connected to* ([`safe_fetch.py`](https://github.com/Harut8/system-design/blob/main/security/labs/safe_fetch.py)), follow no redirects, and send from a network that can't reach your internal services. Don't show the answer's body to the customer.

**2. You hold the secrets of all customers.** A receiver can store a hash of an API key, but a webhook secret must be *readable* to sign. So encrypt it, with the key in a key service, and show it once. **GitHub, September 2025 to January 2026:** a new version of its delivery system put the secret itself, base64-encoded, in a header called `X-Github-Encoded-Secret` on part of the deliveries. It went to the right receiver, but also into every log and proxy on the way. HashiCorp, among others, had to replace secrets and clean logs. It was an accident at a very careful sender, so test *what actually leaves your system*: record a real delivery and search it for the secret.

If you start from scratch, **sign with a private key** (Ed25519) and publish the public one. Then a receiver's leak forges nothing, and you store one secret instead of thousands.

**3. Webhook settings are a sensitive permission.** Whoever changes the address receives the data. Reports show another account's webhooks being changed (Basecamp, [3979217](https://hackerone.com/reports/3979217)) and staff doing it without the right (Shopify, [431633](https://hackerone.com/reports/431633)). Same checks as for exporting data, plus a notice by email. It's also a quiet way to stay after a break-in: *a new webhook address survives a password change*.

---

## 9. Rotation and revocation: slower than you think

**Deleted isn't dead.** In May 2026, researchers at Aikido deleted Google API keys and kept calling. In ten trials the keys worked for **up to almost 23 minutes**, with a median around 16, while the console said they no longer could. Earlier research on AWS found a gap of about 4 seconds, enough to create a new key with the deleted one.

For an incident this means: *deletion starts a clock*. Watch the logs until calls really fail, look for things created **with the key during the gap**, and block at a second place too (disable the project, deny by policy).

**Two ways to rotate, and they're opposites:**

| | Planned | After a leak |
|---|---|---|
| Old key | Stays valid for hours or days | Dies now, even if something breaks |
| Order | New one everywhere, then remove the old | Remove, then repair |
| Danger | The old one is never removed | Someone "keeps it until Monday" |

For the planned kind, the receiver accepts several secrets and tries each:

```python
def verify_webhook(active_secrets, event_id, stamp, body, signatures, now=None, window=300):
    if not active_secrets or not all(active_secrets):
        raise RuntimeError("no webhook secret configured")
    if abs((now or time.time()) - int(stamp)) > window:
        raise Denied("age")
    expected = [sign_webhook(secret, event_id, stamp, body) for secret in active_secrets]
    if not any(hmac.compare_digest(good, given) for good in expected for given in signatures):
        raise Denied("signature")
```

Note the first line: an *empty* second slot, normal outside a rotation, would again be a key that everyone knows. Leave it out of the list instead.

**Rotate once before you must.** The 64% from §1 are keys whose owners don't know what would break. A rotation on a quiet Tuesday answers that.

---

## 10. Breaking the chain

| Control | Would have cut |
|---|---|
| Program refuses to start with an empty, short or example secret | Unstract, Crawl4AI, New API, Coolify, PraisonAI |
| One key per caller and purpose, with a list of what it may do | BeyondTrust, Sourcegraph, Google/Gemini |
| Owner's state checked on every use of a key | Mozilla, HackerOne |
| Internal headers removed at the edge, identity by key or certificate | Nacos, Milvus, Next.js |
| The whole request is signed | CoinMate |
| A test with a *wrong* signature for every webhook | Symfony, n8n |
| Outgoing calls restricted and separate | Omise, HackerOne |
| No stored key at all (platform identity) | Most of the above |

---

## 11. Detecting it

| Signal | Points to |
|---|---|
| A key used from a new network, country or program | Stolen |
| A key idle for 90 days wakes up | Leaked long ago, or a job nobody knows |
| One internal key, calls to routes it never used | A service was taken over |
| Internal header on a request from outside | Someone is trying §5 |
| Failed webhook signatures rise, or *drop to zero for good* | Forgery, or the check no longer runs |
| A webhook with a valid signature that the sender's API doesn't know | Leaked secret |
| New API key or webhook address soon after a login from a new device | Attacker settling in |
| API spending jumps | Sourcegraph, Gemini |

To make this possible, **log the key's ID with every request**, never the key. Plant one fake key in a likely place ([chapter 12](12-breaking-the-chain.md)), and register your prefix with GitHub's secret scanning.

---

## 12. Check your own app

**Default and example secrets in your repository.** Every hit is a question: does the program start with it?

```bash
grep -rniE '(secret|api_?key|token|internal_[a-z_]*key)["'"'"']?\s*[:=]\s*["'"'"']?[a-z0-9_-]*(change|default|example|secret|test|123)' --include='*.env*' --include='*.y*ml' --include='*.py' --include='*.ts' --include='*.js' --include='*.go' --exclude-dir=node_modules .
```

**Secrets read with a fallback.** This is how empty keys are born:

```bash
grep -rnE "(getenv|environ\.get)\([^)]*(SECRET|KEY|TOKEN)[^)]*,|process\.env\.[A-Z_]*(SECRET|KEY|TOKEN)[A-Z_]*\s*(\|\||\?\?)" --include='*.py' --include='*.ts' --include='*.js' --exclude-dir=node_modules .
```

**Secrets in what you ship to browsers** (after a build; adjust the folder):

```bash
grep -rnoE '(sk_live_|sk-proj-|sk-ant-|AKIA|ghp_|xox[bp]-|service_role)[A-Za-z0-9_-]{0,12}' dist/ .next/static/ build/ 2>/dev/null | sort -u | head
```

**A webhook with a wrong signature**, on staging. Expect 401, for each webhook you have. Send it once more without the header:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST https://staging.example.com/webhooks/github -H 'Content-Type: application/json' -H "X-Hub-Signature-256: sha256=$(printf '{}' | openssl dgst -sha256 -hmac 'wrong' | awk '{print $NF}')" -d '{}'
```

**Internal routes from outside**, on staging. Expect 404 or 401:

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://staging.example.com/internal/users -H 'X-User: admin' -H 'X-Internal-Key: change-me'
```

Issued API keys:

- [ ] Test: disable a user, then use their key on **every** family of routes
- [ ] Each key has owner, scopes, expiry and "last used"
- [ ] The tenant comes from the key, not from the request
- [ ] Creating one asks for the password or passkey again and sends a notice

Internal calls:

- [ ] The program doesn't start without its own random secret
- [ ] Each caller has its own identity and a list of permitted routes
- [ ] The public proxy removes headers with internal meaning
- [ ] Internal routes aren't on the public hostname

Webhooks:

- [ ] A test with a wrong, missing, old and repeated signature for each one
- [ ] One secret per customer or sender, and content is checked against its owner
- [ ] Outgoing: addresses checked at connection, secrets encrypted, one delivery recorded and searched for secrets

Received keys:

- [ ] A list says what each opens, who owns it and how it's replaced
- [ ] Restricted at the vendor, with a spending limit
- [ ] The most dangerous one has been rotated once as an exercise

**Fix in this order:** default and empty secrets (minutes, highest gain) → webhooks without a working check → secret keys in browser code → internal routes on the public host → keys of departed users → one key per service → no stored keys.

---

## 13. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| `os.environ.get("SECRET", "dev")` | Production runs with `dev` one day | Stop at startup |
| `if secret: verify(...)` | No secret, no check | No secret, no service |
| One `INTERNAL_API_KEY` for all services | The weakest one opens all | One per caller, plus permissions |
| Trusting `X-Internal: true` or a user agent | Nacos, Milvus | Key, signature or certificate |
| `X-User` from the caller without proof | One key is everyone | Signed or exchanged token |
| "It's in a private network" | SSRF, VPN, a neighbour's container | Check every call |
| Key in the URL | Logs, history, `Referer` | Header |
| API key belonging to a person, used by a service | Stops when they leave, or doesn't | Service account with an owner |
| Signing only the body | Repeated, or sent to another address | Method, address, time and audience too |
| IP allowlist *instead of* a signature | Shared cloud addresses, SSRF | As an extra |
| Logging all headers | Secrets in the log system | List of permitted headers |
| Re-serialized JSON for the signature check | Fails at random, then someone turns the check off | Raw bytes |
| Rotating by adding, never removing | Two valid leaks | Expiry date on the old one |

---

## 14. Interview questions

**Q1. How do you store and check API keys?**
Random, 256 bits, with a readable prefix. Store SHA-256 and look up by it. Then: expiry, revocation, *owner active*, scope, tenant, limits. A slow hash isn't needed, as nobody can guess the value. Log the ID.

**Q2. Your services share one internal key. Convince a manager to change that.**
Whoever breaks into the least important service can act as any service and any user. We can't tell afterwards who it was, and can't change the key without stopping everything. First step this week: a key per caller and a list of routes. Goal: platform identities without stored keys.

**Q3. A webhook has a valid signature. Can you process it?**
Check age and repetition, that the content belongs to this sender's customer, and that amount or state matches your records. For money, ask the provider. Also ask whether your check would really have refused a wrong one.

**Q4. Is an HMAC with an empty key invalid?**
No, mathematically it's an ordinary value, and anyone can compute it. The program must refuse. Several 2026 vulnerabilities are exactly this.

**Q5. You delete a leaked cloud key. Are you done?**
No. It may work for seconds or minutes. Watch until calls fail, look for new keys, users, webhooks and roles created with it, check what it read since the *leak*, and find the reason it was there.

**Q6. Design webhooks for a platform with 10,000 customers.**
Queue and separate senders in an isolated network, address check at connection, no redirects. Asymmetric signature over ID, time and body with published keys, so no secrets per customer. New signature for each retry, growing pauses, a limit per customer. An event ID for duplicates, and a list of deliveries with a resend button. Changing the address needs a fresh login and sends a notice.

---

## Sources

**What this chapter rests on.** We read the OWASP cheat sheet in full. The incident facts come from search summaries of the linked pages. The HackerOne reports are taken from their *titles* in a public archive, as their pages can't be read by our tools, so the descriptions here say no more than the titles do. Check the advisory before acting on a version number.

Guides:

- OWASP, *Webhook Security Cheat Sheet*: https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html
- OWASP, *Secrets Management Cheat Sheet*: https://cheatsheetseries.owasp.org/cheatsheets/Secrets_Management_Cheat_Sheet.html
- Standard Webhooks specification: https://github.com/standard-webhooks/standard-webhooks/blob/main/spec/standard-webhooks.md
- RFC 9421, *HTTP Message Signatures*: https://www.rfc-editor.org/rfc/rfc9421

Keys received and issued:

- BeyondTrust: [The Hacker News](https://thehackernews.com/2025/02/beyondtrust-zero-day-breach-exposes-17.html), [Washington State advisory](https://soc.cyber.wa.gov.au/advisories/20250203001-BeyondTrust-Data-Breach/)
- Sourcegraph: [company report](https://sourcegraph.com/blog/security-update-august-2023), [SecurityWeek](https://www.securityweek.com/sourcegraph-discloses-data-breach-following-access-token-leak/)
- Google keys and Gemini: [Truffle Security](https://trufflesecurity.com/blog/google-api-keys-werent-secrets-but-then-gemini-changed-the-rules), [the fix](https://trufflesecurity.com/blog/google-fixes-the-gemini-api-key-privilege-escalation-issue)
- Delayed deletion: [Aikido](https://www.aikido.dev/blog/google-api-keys-deletion), [Help Net Security](https://www.helpnetsecurity.com/2026/05/22/deleted-google-api-keys-risk/)
- GitGuardian, *State of Secrets Sprawl 2026*: https://blog.gitguardian.com/the-state-of-secrets-sprawl-2026/
- HackerOne report titles: https://github.com/reddelexc/hackerone-reports

Internal keys and headers:

- Unstract, CVE-2026-156184: [summary](https://mallory.ai/vulnerabilities/CVE-2026-156184)
- Crawl4AI, CVE-2026-56265: [Ionix](https://www.ionix.io/threat-center/cve-2026-56265/). LightRAG: [CVE-2026-61740](https://cvepremium.circl.lu/vuln/cve-2026-61740). WuKongIM: [CVE-2026-145558](https://cvefeed.io/vuln/detail/CVE-2026-145558)
- Nacos, CVE-2021-29441: [GitHub Security Lab](https://securitylab.github.com/advisories/GHSL-2020-325_326-nacos)
- Milvus, CVE-2025-64513: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-64513), [GHSA-mhjq-8c7m-3f7p](https://github.com/advisories/GHSA-mhjq-8c7m-3f7p)

Webhooks:

- GitHub's header: [HashiCorp bulletin HCSEC-2026-09](https://discuss.hashicorp.com/t/hcsec-2026-09-remediation-and-improved-secret-management-for-github-webhook-secret-exposure/77357)
- [CVE-2026-41432 (New API)](https://github.com/advisories/ghsa-xff3-5c9p-2mr4), [CVE-2026-41896 (Coolify)](https://cvefeed.io/vuln/detail/CVE-2026-41896), [CVE-2026-57122 (PraisonAI)](https://www.ionix.io/threat-center/cve-2026-57122/), [CVE-2026-47212 (Symfony Twilio)](https://symfony.com/blog/cve-2026-47212-twilio-notifier-webhook-parser-never-verifies-the-x-twilio-signature-hmac-unauthenticated-webhook-event-injection), [CVE-2026-48747 (Symfony Mailomat)](https://www.sentinelone.com/vulnerability-database/cve-2026-48747/), [CVE-2026-21894 (n8n)](https://nvd.nist.gov/vuln/detail/CVE-2026-21894)
