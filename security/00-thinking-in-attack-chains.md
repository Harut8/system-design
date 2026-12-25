# 00 — Thinking in attack chains

> **Prerequisites:** none. **Feeds into:** every chapter of this track; the model here is applied to real systems in
> 01–11 and turned into a defense plan in [`12-breaking-the-chain.md`](12-breaking-the-chain.md).
>
> **THESIS:** breaches are rarely one catastrophic bug. They are **several ordinary weaknesses where the output of one
> is the input of the next**. Severity scores rate bugs one at a time, so they miss this. The defender's job is
> to know which capabilities each component would hand over, find the points that many paths share, and spend effort
> there first.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Capabilities, not bugs](#1-capabilities-not-bugs)
2. [A worked chain](#2-a-worked-chain)
3. [Why severity scores mislead](#3-why-severity-scores-mislead)
4. [The capability table](#4-the-capability-table)
5. [Choke points: where one fix breaks many paths](#5-choke-points-where-one-fix-breaks-many-paths)
6. [Code: a small chain solver](#6-code-a-small-chain-solver)
7. [Drawing a chain for your own system](#7-drawing-a-chain-for-your-own-system)
8. [Where the usual frameworks fit](#8-where-the-usual-frameworks-fit)
9. [Anti-patterns](#9-anti-patterns)
10. [Interview questions](#10-interview-questions)
11. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Imagine a building. A side door has a weak lock. Inside there's a coat rack, and in one coat is a badge. The badge
opens the server room, because all badges do. Three small problems, none of which would worry you alone. Together they
are a burglary.

Software breaches work the same way. Someone finds a small thing (a feature that fetches URLs, a forgotten subdomain, a
CI job that runs strangers' code). It gives them one new **capability**: "I can now make requests from inside the
network." They ask what that capability opens, and repeat until they reach something valuable.

Two consequences follow:

- You don't have to make every link perfect. **You have to break every path at least once**, and preferably twice.
- A "low severity" bug is low only until you ask what it connects to.

---

## 1. Capabilities, not bugs

> **In plain words.** Stop asking "how bad is this bug?" Ask "what can someone do after it that they couldn't before?"

Describe each weakness as a step with **preconditions** and a **gain**:

```
step = { needs: capabilities I must already have } → { gives: a new capability }
```

| Weakness | Needs | Gives |
|---|---|---|
| Link preview fetches any URL (SSRF) | Internet access, maybe a login | HTTP requests from inside your network |
| Instance metadata readable with a plain GET | HTTP requests from that instance | The instance role's cloud credentials |
| Role allows `s3:GetObject` on `*` | The role's credentials | Every object in the account |

A chain exists when each step's `needs` is covered by earlier steps' `gives`. That is all chaining is: the reachability
problem on a graph, with an attacker doing the search.

Capabilities come in a few families, and naming them makes the matching mechanical:

- **Position**: where requests come from (internet, inside the VPC, inside the pod network, inside the victim's browser tab).
- **Identity**: whose authority they carry (a user's session, a service role, a CI job's token, a signing key).
- **Execution**: running code (in a browser origin, in a container, on a node, in a build).
- **Knowledge**: internal hostnames, IDs, source code, secrets.

Most chains alternate between them: position yields identity, identity yields execution, execution yields more identity.

---

## 2. A worked chain

A fictional SaaS, `docs.example`, runs on virtual machines in AWS. A review finds these three issues:

| # | Finding | Rated alone |
|---|---|---|
| A | Link preview will fetch internal addresses, but only returns the page title and first 2 KB | Medium |
| B | Instances still answer metadata requests without a session token (IMDSv1) | Low, "hardening" |
| C | The web role can list and read all buckets, "because the export job needed it" | Low, "tech debt" |

Joined:

```
internet ──A──▶ requests from inside the instance
                        │
                        B
                        ▼
              the web role's temporary credentials (they fit in 2 KB)
                        │
                        C
                        ▼
              every customer's documents
```

Nobody filed a critical, and the outcome is total data loss. This is the shape of the 2019 Capital One
breach, which [chapter 01](01-ssrf-to-cloud-account-takeover.md) walks through.

Now look at it from the other side. **Any one** of these would have stopped it: an egress rule on A, requiring IMDSv2 on
B, or a scoped role on C. That is why chains are good news for defenders. The attacker needs every link; you need one break
per path.

---

## 3. Why severity scores mislead

CVSS scores one vulnerability in isolation. Its *Scope* (v3.1) and *Subsequent System* (v4.0) metrics nod at onward
impact, but no score can know that your metadata service is open or your role is over-permissioned. Three effects follow:

1. **Lows that connect are under-prioritized.** An open redirect is a nuisance until an OAuth client allows any path on
   that host as a redirect URI. Then it moves authorization codes ([chapter 02](02-browser-chains-to-account-takeover.md)).
2. **Highs that lead nowhere are over-prioritized.** Remote code execution in a sandbox with no network, no credentials
   and no persistent disk is contained. It still needs fixing, but not before the medium that reaches production data.
3. **Findings get closed one at a time.** The team that owns A closes it as "limited response size", the team that owns C
   says "requires credentials". Both are correct about their own box, and the arrow between them belongs to nobody.

The practical rule: **rate the best path a finding completes, not the finding.** Real triage also weighs whether the bug
is being exploited in the wild (CISA's KEV catalogue) and how likely it is to be (EPSS). Chapter 12 §2 puts these together.

---

## 4. The capability table

Most of this track fits in one table. Read down the first column and ask where in your system someone could get that
capability. Then ask what the third column looks like for you.

| Capability gained | Common sources | What it typically opens | Chapter |
|---|---|---|---|
| Requests from inside your network | SSRF, webhooks, PDF renderers, importers | Metadata service, unauthenticated internal admin pages | 01 |
| Script in your web origin | XSS, compromised third-party script | Any action the user can take; account changes | 02 |
| Control of a sibling subdomain | Dangling DNS, user-content host | Cookies, CORS trust, OAuth redirects | 02 |
| A request others will receive | Smuggling, cache poisoning | Other users' sessions, edge rules bypassed | 03 |
| Another tenant's object ID | Sequential IDs, logs, shared links | Their data, if ownership isn't checked | 04 |
| Code execution in a service | Deserialization, injection, dependency CVE | Environment secrets, service identity, neighbours | 05 |
| Code execution in CI | Fork PRs, compromised action or package | Deploy credentials, releases, downstream users | 06 |
| Code execution in a pod | Any of the above | Service account token, node role, other pods | 07 |
| A login flow's weakest path | OTP guessing, reset, SSO linking, passkey fallback | The account, however strong the main path is | 08 |
| A valid session or token | Infostealer, support file, vendor breach | Whatever that identity can do, MFA already satisfied | 09 |
| Text that an AI agent will read | Issue title, web page, email, package README | Whatever the agent's tools and credentials allow | 10 |
| A cloud name or trust rule you rely on | Unowned bucket name, public image, wildcard CI trust | Code or credentials inside your account | 11 |

---

## 5. Choke points: where one fix breaks many paths

Put several chains on one drawing and they converge. In almost every real system the same few nodes appear on most paths:

- **Machine credentials with broad permissions.** Nearly everything that ends in data goes through a role or a key.
- **Outbound network access.** SSRF needs it, payload delivery needs it, exfiltration needs it.
- **CI's ability to deploy.** It is often the most powerful identity in the company and among the least watched.
- **Account recovery and credential changes.** Browser chains end here, and so do help-desk chains.

A fix at an entry point removes one path. A fix at a choke point shortens all of them, including those you haven't
found. So:

> Patch entry points because they're known. Harden choke points because the next entry point isn't.

---

## 6. Code: a small chain solver

[`labs/attack_chain.py`](https://github.com/Harut8/system-design/blob/main/security/labs/attack_chain.py) implements the
model in under 100 lines. Steps are data:

```python
EXAMPLE = [
    step("SSRF in link preview", "internet", "internal_http", "egress_proxy"),
    step("Read instance metadata", "internal_http", "node_role", "egress_proxy imdsv2_hop1"),
    step("Node role lists buckets", "node_role", "customer_data", "least_privilege_role"),
    step("Fork PR runs in trusted CI", "internet", "ci_code_exec", "no_untrusted_ci"),
    step("Read long-lived cloud key", "ci_code_exec", "deploy_key", "oidc_federation"),
    step("Deploy key reads buckets", "deploy_key", "customer_data", "least_privilege_role"),
]
```

The arguments are name, what it needs, what it gives, and which controls stop it. Reachability is a fixed-point loop:

```python
while changed:
    changed = False
    for s in steps:
        if s.gives not in have and s.needs <= have.keys() and not (s.stopped_by & set(controls)):
            have[s.gives] = s
            changed = True
```

Output:

```
path: SSRF in link preview -> Read instance metadata -> Node role lists buckets
after egress_proxy: Fork PR runs in trusted CI -> Read long-lived cloud key -> Deploy key reads buckets
minimal cut: ['least_privilege_role']
```

The second line is the lesson. The team fixed the SSRF, closed the ticket, and customer data is still reachable
another way. The third line says which single control ends both paths.

It is a whiteboard aid, not a scanner. It treats controls as perfect and steps as certain, so use the answer to
start an argument about priorities. For the same idea on real inventories, look at BloodHound (identity graphs) and the
attack-path features in cloud security products.

---

## 7. Drawing a chain for your own system

An hour with the people who run the system is enough for a first version.

1. **Name the crown jewels**, at most three. "Customer documents", "the signing key", "the ability to move money".
2. **Work backwards.** For each: which identities can touch it? Who or what can become those identities? Repeat until you
   reach the internet, an employee's laptop, or a vendor.
3. **Work forwards from the edge.** For each entry point, *assume it falls* and list what the attacker holds: environment
   variables, network reach, tokens on disk. Don't debate whether it could fall.
4. **Join the two halves.** Each connected path is a chain. Mark each arrow as *prevented*, *detected*, or *nothing*.
5. **Look for arrows marked "nothing" that several paths share.** That's your backlog, in order.

Step 3 is where people stall, arguing that the first bug is unlikely. The useful question is not "will this service be
compromised?" but **"on the day it is, what does it cost us?"**

---

## 8. Where the usual frameworks fit

| Tool | Good for | Not for |
|---|---|---|
| **STRIDE** | Enumerating what can go wrong with one component or data flow | How the results combine |
| **OWASP Top 10 / ASVS** | Classes of weakness to prevent and test | Ranking your own risks |
| **MITRE ATT&CK** | Shared names for post-entry behaviour; checking detection coverage | Finding application bugs |
| **Kill chain** (Lockheed Martin) | Explaining stages to a wide audience | Non-linear attacks, which is most of them |
| **Attack trees / graphs** | Combination and choke points: this chapter | Enumerating the weaknesses in the first place |

The OWASP Top 10:2025 reflects how often the first link is authorization or the supply chain: *Broken Access Control*
stays first and now absorbs SSRF, and *Software Supply Chain Failures* is third.

---

## 9. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| "It's internal, so it doesn't need auth" | One SSRF or one pod exposes it | Authenticate every service; treat network position as a hint |
| Closing a finding as "requires prior access" | The prior access is someone else's ticket | Record what access it needs, and check who grants it |
| Fixing only the entry point after an incident | Same path, new entry point next year | Also fix the furthest-downstream link that failed |
| One control carrying a whole path | A bypass is a breach | Two independent controls on paths to crown jewels |
| Two "layers" that fail together (WAF and app sharing one parser rule) | Defense in depth on paper only | Layers of different kinds: network, identity, data |
| Threat model written once, before launch | Describes a system that no longer exists | Revisit on new entry point, new credential, new vendor |

---

## 10. Interview questions

**Q1. A pentest returns 40 findings: 2 high, 38 medium and low. What do you do first?**
Map each finding to the capability it gives and look for paths to the crown jewels. Fix anything on a complete path first,
starting with links several paths share. The two highs get checked the same way: one may be a dead end.

**Q2. What's the difference between defense in depth and redundancy?**
Independence. Two controls that fail for the same reason count as one. An egress proxy and a scoped role are
independent; two regex filters on the same input are not.

**Q3. Why prioritize a least-privilege role over the bug that leaks its credentials?**
You should do both, but the bug is one way of getting the credentials and there will be others. Scoping the role bounds the
damage from all of them, including the unknown ones.

**Q4. How do you argue for work that prevents something that hasn't happened?**
Draw the path, mark which arrows are unprotected, and point to a public incident with the same shape. "We have the same
three links as this breach, and nothing on the second" is concrete in a way that a severity score isn't.

---

## Sources

- FIRST, CVSS v4.0 specification: https://www.first.org/cvss/v4-0/specification-document
- FIRST, Exploit Prediction Scoring System: https://www.first.org/epss/
- CISA, Known Exploited Vulnerabilities catalogue: https://www.cisa.gov/known-exploited-vulnerabilities-catalog
- MITRE ATT&CK: https://attack.mitre.org/
- OWASP Top 10:2025: https://owasp.org/Top10/2025/0x00_2025-Introduction/
- Bruce Schneier, *Attack Trees* (1999): https://www.schneier.com/academic/archives/1999/12/attack_trees.html
- BloodHound Community Edition: https://github.com/SpecterOps/BloodHound
