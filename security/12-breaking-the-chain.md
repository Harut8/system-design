# 12 — Breaking the chain: a program for a normal team

> **Prerequisites:** [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md). The other chapters supply the examples.
> **Feeds into:** your backlog.
>
> **THESIS:** you can't fix everything, and you don't have to. The incidents in this track repeat **about a dozen missing controls**. Pick the few that
> cut the most paths, put a tripwire on the rest, and practise the response before you need it. A small team that finishes five controls is safer than a large
> one with forty in progress.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Start from what would end the company](#1-start-from-what-would-end-the-company)
2. [Which finding first?](#2-which-finding-first)
3. [The controls that appear again and again](#3-the-controls-that-appear-again-and-again)
4. [Detection for people without a security team](#4-detection-for-people-without-a-security-team)
5. [Canaries: a tripwire for every chain](#5-canaries-a-tripwire-for-every-chain)
6. [Response: the order matters](#6-response-the-order-matters)
7. [Let people tell you](#7-let-people-tell-you)
8. [A 90-day plan](#8-a-90-day-plan)
9. [A one-hour chain review](#9-a-one-hour-chain-review)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A ship doesn't stay afloat because its hull can't be damaged. It has compartments, water sensors, pumps, and a crew that has practised.

Compartments are the controls that stop one mistake from becoming ten. Sensors are canaries and a few good alerts. Practice is knowing, on a Sunday night, how to revoke every token.

This chapter is about building those in the right order, with the people you have.

---

## 1. Start from what would end the company

Write down three to five **targets**: outcomes, not systems.

- All customer data is downloaded.
- Money is sent to the wrong account.
- Our release contains someone else's code.
- Everything is deleted, backups included.

For each, work **backwards**. What identity could do this today? Who or what can obtain that identity? Keep going until you reach the internet or an employee's inbox. It takes an hour per target, and produces chains that no scanner reports, because each step is *allowed*.

---

## 2. Which finding first?

A scanner gives you 400 findings sorted by CVSS. CVSS rates a bug alone, but attackers use it in context. Sort by these questions:

| Question | Why | Source |
|---|---|---|
| Is it being exploited now? | Attackers have working tools | [CISA KEV](https://www.cisa.gov/known-exploited-vulnerabilities-catalog) |
| Is it likely to be soon? | A prediction, updated daily | [EPSS](https://www.first.org/epss/) |
| Can an outsider reach it in *our* setup? | Many can't | Your architecture |
| **What does it give, and does another weakness need exactly that?** | This is the chain | [Chapter 00](00-thinking-in-attack-chains.md) |

| Finding | CVSS | Context | Do |
|---|---|---|---|
| RCE in an image library in an offline batch job | 9.8 | Trusted input only | This month |
| SSRF in "import from URL" | 6.5 | Instance role can read customer buckets | **Today** |
| Open redirect | 4.7 | On a domain allowed as an OAuth redirect | **This week** |
| Open redirect | 4.7 | On a static marketing site | Whenever |

The two redirects are the same bug.

**Time matters more than it did.** For React2Shell (chapter 05), attacks were reported within hours of publication. A monthly patch cycle can't meet that. Prepare a fast path for internet-facing frameworks: automatic dependency PRs, tests you trust, and deployment on the same day.

---

## 3. The controls that appear again and again

Every row is a control that would have broken or limited real incidents in this track:

| # | Control | Would have mattered in | Effort |
|---|---|---|---|
| 1 | **Least privilege for machine identities** | Capital One, IngressNightmare | Medium |
| 2 | **Short-lived credentials** instead of stored ones | tj-actions, Cline, Vercel, Snowflake | Medium |
| 3 | **Egress allowlist** for servers and CI | Capital One, Equifax, tj-actions, agents | Medium |
| 4 | **Re-authentication for sensitive changes** (email, authenticator, payout, API key) | Browser chains, stolen sessions | Low |
| 5 | **Authorization enforced next to the data** (RLS, tenant-scoped repositories) | Optus, First American, Lovable, Next.js CVE | Medium |
| 6 | **Phishing-resistant login, and closing the weaker ways in** | Retool, Uber | Medium |
| 7 | **Only the pipeline writes to production**, frontend bucket included | Bybit | Low to medium |
| 8 | **Pin content, not names** (hashes, digests, owners) | tj-actions, Trivy, polyfill.io, whoAMI | Low |
| 9 | **Delay on new package versions** | Most npm incidents: found within hours | **Low** |
| 10 | **Revocation that works and is tested** | Cline, Trivy, SharePoint, Drift | Low |
| 11 | **Backups that production can't delete** | Codefinger | Low |
| 12 | **Limits on volume** per identity | First American, Optus, Coinbase, Drift | Low |

If you can do only five, take **4, 7, 8, 9 and 11**. They're cheap, and they each cover a different kind of chain. Then 1, 2 and 3, which are more work and have the widest effect.

Chapters 13 to 21 add recent cases to the same rows, and three controls that matter when no login is broken: **check each payment against a record the caller didn't write** ([13](13-money-banks-payments-and-crypto.md)), **compare the data's owner with the session's user on the way out**, and **roll out data in stages like code** ([16](16-concurrency-configuration-and-change.md)).

Compare what's missing from the table: web application firewalls, more scanners, longer passwords. They have uses. They seldom broke the chains described here.

---

## 4. Detection for people without a security team

You can't watch everything. Watch **the narrow places** every chain passes through, and choose signals that are almost never innocent:

| # | Alert | Catches |
|---|---|---|
| 1 | A machine role used from outside your network | Stolen instance or CI credentials |
| 2 | Second-factor failures after a correct password | Known passwords (notify the *user*) |
| 3 | New admin, access key, OAuth app, device or trust policy | Persistence |
| 4 | A write to the production assets bucket by anyone but the pipeline | Bybit |
| 5 | One identity reading 10 times its usual number of records | Scraping, exports, insiders |
| 6 | A shell or `curl` started by your web server process | Code execution |
| 7 | Outbound connection to a domain not on the allowlist | Nearly everything |
| 8 | Logging turned off or a log gap | Someone cleaning up |

Rules of thumb: every alert has an owner and a written first action. An alert that fires weekly for nothing gets fixed or deleted. Logs go to an account that production can't write to except by appending. Keep at least 90 days, and a year for authentication events: Snowflake's stolen credentials were up to four years old.

---

## 5. Canaries: a tripwire for every chain

Nearly all chains contain the step "find credentials, try them". So leave some for them to find.

> **Case: Grafana Labs, April 2025.** An attacker exploited a vulnerable GitHub Actions workflow and extracted secrets from CI. Among them were **fake AWS keys** that Grafana had planted. The attacker's tool, TruffleHog, tests the keys it finds. That test called AWS, and the alert reached Grafana's team at once. The company reported no change to production systems or customer data.

It's the same class of attack as tj-actions, where the exposure lasted most of a day. The difference was a key that does nothing except ring.

| Canary | Where | Fires when |
|---|---|---|
| Cloud access key with no permissions | CI secrets, `.env` on servers, developer home directories, the wiki | Anyone calls the cloud API with it |
| Database row or a customer that doesn't exist | Each tenant-separated table | It appears in a response or an export |
| URL or hostname | Internal documents, a `prod-backup` DNS name | Someone opens or resolves it |
| Fake admin account | Directory | Any login attempt |

Practical notes:

- **Make them yourself** where you can. Known public canary formats are recognized by some tools, TruffleHog included, and skipped without a call.
- Name them as an attacker would hope: `prod-deploy`, `billing-readonly`.
- The alert must say **where the canary was planted**. One unique key for each place turns an alarm into a location.
- Document them privately, so that your own scan at 3 a.m. isn't an incident.
- Test them quarterly by triggering one.

Cost: an afternoon. No other control in this track gives as much detection for the effort.

---

## 6. Response: the order matters

Many incidents had a second act, because the cleanup was incomplete:

| Case | What was left |
|---|---|
| SharePoint, 2025 | Patched, but machine keys not rotated: attackers could return (chapter 05) |
| Trivy, 2026 | Credentials rotated after a first incident, but not all at the same moment. The project says that gap may have exposed the new ones (chapter 06) |
| Cline, 2026 | The wrong token was deleted (chapter 10) |
| Device-code phishing | Password reset, attacker's device still registered (chapter 09) |
| CitrixBleed, 2023 | Patched, but stolen **sessions** stayed valid |

The order that avoids it:

```
1. CONTAIN    cut access: isolate the host, disable the identity, block egress
2. PRESERVE   snapshot disk, memory, logs. A rebuilt server has no evidence
3. CLOSE      patch or remove the entry point
4. EVICT      persistence first: devices, OAuth apps, keys, users, web shells, CI runners
5. ROTATE     everything the attacker could READ, all of it, then sessions
6. VERIFY     use each OLD credential. It must fail
7. WATCH      the same alerts, with extra attention, for weeks
```

Two rules behind it:

**Rotate after closing and evicting.** Otherwise the attacker reads the new secrets. If you can't close quickly, take the system offline.

**Rotate by what was readable, not by what was seen to be used.** For a compromised CI job, that's every secret the job could access. "No evidence of use" often means no logs.

**Before** you need it, write one page: who decides, how you communicate if chat and email are compromised, how to revoke all sessions, all tokens for one integration and all CI secrets, and whom you must inform and when. Under GDPR, the authority must generally be told within **72 hours** of becoming aware of a personal-data breach, unless a risk to people is unlikely. Other laws differ, so ask a lawyer now.

Then hold a two-hour exercise twice a year. Good first scenario: *"A package we use was malicious from 14:00 to 17:00 yesterday. Were we affected, and what do we rotate?"*

---

## 7. Let people tell you

Capital One learned of its breach from an outsider's email. First American got a warning from its own tester months earlier. The researcher in the Cline case reported on 1 January and, by their account, had no answer when they published five weeks later.

**`/.well-known/security.txt`** (RFC 9116) takes ten minutes:

```
Contact: mailto:security@example.com
Expires: 2027-06-30T00:00:00Z
Policy: https://example.com/security-policy
Preferred-Languages: en
```

What makes it work: a mailbox read by **more than one person**, a first human answer within two working days, a promise not to take legal action against good-faith research within the published rules, and a status update when it takes long. Payment is optional. An answer isn't.

**If you're the one who finds something in another company's system:** stop at the first evidence. Don't download data to prove a point, don't use credentials you find, write down what you did, and report privately. Testing systems without permission is a crime in many countries, whatever your intention.

---

## 8. A 90-day plan

For a team of 5 to 50 without a security person. Each item is small enough to finish.

**Days 1–30: cheap and wide**

- [ ] Targets and backward chains (§1). One afternoon with the whole team
- [ ] Package release delay and lockfile installs in CI (chapter 06)
- [ ] Phishing-resistant MFA for cloud, GitHub, email, DNS and the registrar
- [ ] Workspace: allowlist of third-party apps, device-code flow blocked (chapter 09)
- [ ] Metadata protection: IMDSv2, hop limit 1 (chapters 01, 07)
- [ ] Backups copied to a separate, locked account
- [ ] Five canaries, `security.txt`

**Days 31–60: narrow the paths**

- [ ] CI: read-only tokens by default, actions pinned by hash, OIDC instead of stored keys
- [ ] Only the pipeline can write to production, assets bucket included
- [ ] Re-authentication for sensitive account changes. The seven login tests (chapter 08 §11)
- [ ] A cross-tenant test for each endpoint (chapter 04)
- [ ] Alerts 1 to 4 from §4

**Days 61–90: make it hold**

- [ ] Egress allowlist for the most exposed service, then CI
- [ ] Least privilege for the three most powerful machine identities
- [ ] One-page response plan and the first exercise
- [ ] Rotate one real secret of each kind, and time it
- [ ] Repeat §1. Which chains still work?

After that, one chain review per new feature (§9) keeps it from decaying.

---

## 9. A one-hour chain review

For any feature that touches data, money, files, URLs or login:

| Minutes | Question |
|---|---|
| 0–10 | Draw the data flow. Mark each point where an outsider supplies text, a file or a URL |
| 10–25 | For each: *suppose it is fully controlled by an attacker.* What capability results? |
| 25–40 | For each capability: what does this component's identity allow? Which internal services trust it? |
| 40–50 | Which two controls stop the worst path? Do they fail independently? |
| 50–60 | How would we notice? What would we revoke? Write three tickets, not thirty |

The question that finds the most: *"What does this trust, and who can write there?"*

You can put the result into [`labs/attack_chain.py`](https://github.com/Harut8/system-design/blob/main/security/labs/attack_chain.py) as steps and capabilities. It prints a remaining path and the smallest set of fixes that removes all of them.

---

## 10. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| Work by CVSS alone | The medium SSRF waits behind harmless criticals | KEV, reach, chain |
| "Internal only" as a reason to skip | All second steps are internal | Assume one foothold |
| Forty controls in progress | None complete | Five finished |
| Rotating before evicting | The attacker reads the new secrets | §6 order |
| Assuming a revocation worked | Cline | Try the old credential |
| Blaming the person who clicked | The next one won't report it | Ask why one click was enough |
| An annual penetration test as the program | A snapshot of one week | Chain review per feature |

---

## 11. Interview questions

**Q1. You join a startup as the first security-minded engineer. What do you do in the first month?**
Define the outcomes that would be fatal and trace the paths to them. Then apply cheap, wide controls: MFA on the critical accounts, a package delay, locked backups, limits on third-party apps, some canaries. Deeper work follows once the paths are known.

**Q2. How do you decide between fixing a critical CVE and a medium design flaw?**
By exploitation in the wild, by reachability in our setup, and by what each gives an attacker who then uses the next weakness. A medium flaw that leads directly to customer data comes before a critical one nobody can reach.

**Q3. Your CI provider reports that an action you use was compromised for five hours. Go.**
Find the runs in that window that used it. Block or pin the action. List every secret those jobs could *read*. Check for persistence in what they built or published. Rotate all of them, verify that the old ones fail, then review use of those credentials since that time.

**Q4. Why are canaries so effective against chains in particular?**
An attacker has to look for the next step, and can't tell a planted credential from a real one without trying it. A chain has many steps and one alert suffices, so the defender gets several chances instead of one.

---

## Sources

- CISA, *Known Exploited Vulnerabilities Catalog*: https://www.cisa.gov/known-exploited-vulnerabilities-catalog
- FIRST, *EPSS*: https://www.first.org/epss/
- Grafana Labs, *Post-incident review for GitHub workflow vulnerability*: https://grafana.com/blog/2025/05/15/grafana-security-update-post-incident-review-for-github-workflow-vulnerability-and-whats-next/
- Grafana Labs, *Canary tokens*: https://grafana.com/blog/2025/08/25/canary-tokens-learn-all-about-the-unsung-heroes-of-security-at-grafana-labs
- Mandiant, *Remediation for CitrixBleed*: https://cloud.google.com/blog/topics/threat-intelligence/remediation-netscaler-adc-gateway-cve-2023-4966
- RFC 9116, *security.txt*: https://www.rfc-editor.org/rfc/rfc9116
- GDPR, Article 33: https://gdpr-info.eu/art-33-gdpr/
- NIST SP 800-61 Rev. 3, *Incident Response Recommendations*: https://csrc.nist.gov/pubs/sp/800/61/r3/final
- disclose.io, safe-harbour templates: https://disclose.io/
