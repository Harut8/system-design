# 05 — Code execution, and what it leaves behind

> **Prerequisites:** [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md),
> [`identity/08`](../identity/08-storing-credentials-and-tokens-at-rest.md) (where secrets live).
> **Feeds into:** [`07-container-to-cluster-to-cloud.md`](07-container-to-cluster-to-cloud.md),
> [`12-breaking-the-chain.md`](12-breaking-the-chain.md) §6 (response order).
>
> **THESIS:** you will run a vulnerable dependency at some point, and the exploit may arrive within a day of disclosure. So the design
> question isn't only "how do we prevent remote code execution?" but **"what does a process hold on the day it's hijacked, and does
> patching evict the intruder?"** If the process held a signing key, the patch closes the hole and leaves the attacker with a valid key.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Where code execution comes from now](#1-where-code-execution-comes-from-now)
2. [Case study: React2Shell, 2025](#2-case-study-react2shell-2025)
3. [Case study: ToolShell, 2025, when patching isn't enough](#3-case-study-toolshell-2025-when-patching-isnt-enough)
4. [Case study: Equifax, 2017, and the walk from server to data](#4-case-study-equifax-2017-and-the-walk-from-server-to-data)
5. [What a hijacked process is worth](#5-what-a-hijacked-process-is-worth)
6. [Patch, then rotate: which secrets outlive the bug](#6-patch-then-rotate-which-secrets-outlive-the-bug)
7. [Breaking the chain](#7-breaking-the-chain)
8. [The first 24 hours of a critical CVE](#8-the-first-24-hours-of-a-critical-cve)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Sometimes an attacker gets your server to run their code. The hole is often in a library you've never opened. That's bad, but how
bad depends on what the server had in its pockets: database passwords, cloud keys, the key that signs everyone's login.

Fixing the hole is like changing a broken lock. If they already copied your keys, a new lock on that one door doesn't help. **You have to change
the keys too**, and you should know in advance which ones.

---

## 1. Where code execution comes from now

Classic SQL and shell injection still exist, but default framework APIs prevent most of it. What remains is where **data is
turned into objects, templates or code by design**:

| Source | Why it survives in modern stacks |
|---|---|
| **Deserialization** in framework protocols | RPC-like features (server functions, view state, job queues) rebuild objects from client bytes |
| **Pickle and model files** | Loading a Python pickle runs code. Many ML checkpoints are pickles; prefer `safetensors` |
| **Template and expression languages** | User-supplied templates for emails, reports, alerts |
| **File processors** | PDF, image, video and archive tools with a large native attack surface |
| **Sandboxes for user code** | Notebooks, workflow builders, AI code interpreters: executing code is the feature |
| **Edge appliances** | VPNs, gateways and file-transfer products, internet-facing and hard to monitor |
| **Admission webhooks, plugins, operators** | Privileged code that parses untrusted objects ([chapter 07](07-container-to-cluster-to-cloud.md)) |

The common pattern: **the more a framework hides the network, the easier it is to forget that a client controls the bytes.**

---

## 2. Case study: React2Shell, 2025

> **CVE-2025-55182, disclosed 3 December 2025, CVSS 10.0.** Unauthenticated remote code execution in React Server Components.

React Server Components let the browser call server functions using a serialization protocol called Flight. The server-side decoder trusted the structure
of what it received, so a crafted request ended in code execution. A **default** Next.js App Router project was exposed. The developer
didn't need to write anything unsafe.

| Date | Event |
|---|---|
| 3 December | Disclosure, with fixes in React 19.0.1, 19.1.2 and 19.2.1 |
| 4 December | Public proof of concept |
| 5 December | CISA adds it to the Known Exploited Vulnerabilities catalogue |
| 11 December | Further bugs disclosed in the same code (denial of service, source exposure), needing further upgrades: 19.0.4, 19.1.5, 19.2.4 |

What to learn from it:

- **Two days** from disclosure to confirmed exploitation. A monthly patch cycle doesn't address this. A same-day path to production does.
- **A new wire protocol is new attack surface**, even if it's presented as a function call. Treat server functions as public API endpoints: validate arguments,
  check authorization inside each one.
- **The first patch wasn't the last.** After a serious bug, researchers study the neighbourhood. Expect a second upgrade within weeks.
- **Source exposure matters** because of what people put in source. A secret hard-coded in a server function becomes public with it.

Check React's advisories for current version numbers rather than relying on this table.

---

## 3. Case study: ToolShell, 2025, when patching isn't enough

> **On-premises Microsoft SharePoint, July 2025.** A chain of an authentication bypass and unsafe deserialization, shown at Pwn2Own Berlin in
> May, patched in July as CVE-2025-49704 and CVE-2025-49706, then exploited through bypasses of those patches (CVE-2025-53770 and CVE-2025-53771).

The notable part is what attackers did *after* getting in. Instead of only installing a backdoor, they read the server's **ASP.NET machine keys**.
Those keys sign `ViewState`, a blob the server hands to browsers and later deserializes.

```
auth bypass ──▶ deserialization RCE ──▶ read the machine keys
                                             │
                      admin installs patch ──┤   (the first two links are gone)
                                             ▼
              attacker signs their own ViewState with the stolen key
                                             ▼
              server verifies the signature, trusts it, runs code again
```

After the patch, the attacker no longer exploits a vulnerability. They present a **correctly signed** message. CISA's guidance was therefore to rotate the machine
keys, apply the update, rotate **again**, and restart IIS. The second rotation covers a key stolen while patching was under way.

Any symmetric or private key held by the application has this property: session-signing secrets (`SECRET_KEY` in Django and Flask, `NEXTAUTH_SECRET`), JWT signing
keys, webhook secrets, SAML certificates.

---

## 4. Case study: Equifax, 2017, and the walk from server to data

It's older, but still the best-documented account of everything after the first link, thanks to a US Government Accountability Office report.

| Link | What the GAO found |
|---|---|
| Entry | A known, unpatched Apache Struts flaw on the online dispute portal |
| Credentials | A repository holding **unencrypted usernames and passwords** for other databases |
| Movement | From the 3 databases the portal used to **48 more**, unrelated ones; databases weren't segmented |
| Volume | About 9,000 queries over 76 days |
| Blindness | A traffic inspection device didn't work because its **certificate had expired** about ten months earlier (a congressional report says 19) |
| Discovery | An administrator renewed the certificate on 29 July 2017 and saw the suspicious traffic at once |

Public discussion centred on the missed patch. But the patch was one link of five, and the failed detection is the most instructive: **the control
existed, and nobody was alerted that it had stopped working.** Monitor your security controls the way you monitor production, including "this sensor has
reported nothing for a day".

---

## 5. What a hijacked process is worth

Take one of your services and list what a process inside it can reach. Not what it uses, but what it *could*.

| Pocket | Typical contents | Make it worth less |
|---|---|---|
| Environment variables | Database URL, API keys, signing secret | Short-lived credentials; fetch on use; only this service's secrets |
| Local files | Service account token, `.env`, cloud config | Don't mount what isn't used |
| Metadata service | Cloud role credentials | [Chapter 01](01-ssrf-to-cloud-account-takeover.md) §7 |
| Network | Every internal service that trusts the network | Default-deny policies; authenticate calls |
| Memory | Decrypted secrets, other users' data in flight | Keep signing in a KMS, separate from the web tier |
| Outbound internet | Downloading tools, sending data out | Egress allowlist |

Egress is the most neglected row. Many exploits need to **fetch a second stage** or call out. A service that can reach only its database and three named APIs turns a lot of
working exploits into log entries.

**Keep the signing key out of the process.** With a KMS, the application can *ask* for signatures but can't copy the key. An attacker inside the process can also ask,
while they're inside. When they're evicted, the ability ends, and the KMS log shows every signature made. That is the difference between "patch" and "patch and rotate everything".

---

## 6. Patch, then rotate: which secrets outlive the bug

| Secret | If stolen, does patching end access? | Rotation effect |
|---|---|---|
| Session or JWT signing key | **No**: attacker mints sessions for any user | Everyone logs in again. Support two keys (old for verification, new for signing), but in a compromise drop the old one immediately |
| Data-encryption key | **No** for data already copied | Re-encrypt; assume the copied data was read |
| Database password | **No** | Rotate per service. Dual credentials avoid downtime |
| Cloud role credentials | Until they expire | Revoke sessions on the role by issue time |
| OAuth refresh tokens you store for users | **No** | Revoke at the provider; users reconnect |
| Third-party API keys | **No** | Rotate, then check the vendor's logs for use |
| Inbound webhook secrets | **No**: attacker forges events to you | Rotate with the sender |

Keep this table, filled in for your system, next to the incident runbook. Add a column with **how long each rotation takes** and find out by doing it.

---

## 7. Breaking the chain

1. **Know what you run.** You can't answer "are we affected?" without an SBOM or lockfile search across all repositories *and deployed images*. The target is minutes ([kubernetes/27](../kubernetes/27-supply-chain-security.md)).
2. **A fast lane to production.** Automated dependency PRs with tests you trust enough to merge on green, and a rehearsed emergency deploy.
3. **Egress allowlist** per workload.
4. **Credentials that expire or can't be copied**: workload identity, KMS signing.
5. **Contain the process**: non-root, read-only filesystem, no shell in the image, dropped capabilities, seccomp ([kubernetes/28](../kubernetes/28-runtime-security-and-policy.md)).
6. **Isolate by design whatever must run untrusted input**: file converters, model loading and user code go in a separate sandbox with no network and no secrets ([kubernetes/29](../kubernetes/29-pod-sandboxing.md)).
7. **Never deserialize client bytes into arbitrary types.** Parse JSON, then validate into declared types.

A WAF rule can buy hours during the first day of a CVE, and that's worth having. It isn't the fix: rules match known payloads, and variants appear quickly.

---

## 8. The first 24 hours of a critical CVE

| Hour | Action |
|---|---|
| 0–1 | Someone is assigned. Search the SBOMs: which services, which are internet-facing, which versions? |
| 1–3 | Mitigate: WAF rule, disable the feature, or take a low-value service offline. **Preserve logs** (extend retention now) |
| 3–12 | Patch in order of exposure, not team convenience |
| Same day | Look back: any sign of exploitation *since the disclosure*, and before the patch? New child processes, odd outbound connections |
| If any doubt | Treat the service as compromised: rebuild from image, rotate per §6 |
| Next weeks | Watch the advisory for a second fix |

The step teams skip is the fourth. A patch closes the door without telling you whether someone came in.

---

## 9. Detecting it

- **A web process starting a shell or a new binary.** Node, Python and Java servers rarely spawn `sh`. Falco and Tetragon detect this at the kernel level, and the false positive rate is low once tuned.
- **First-seen outbound destination** from a service.
- **A service reading secrets it never read before.** Secret-manager audit logs are quiet, so anomalies stand out.
- **Sessions with no matching login event.** This is the sign of a stolen signing key: valid tokens your login service never issued. Storm-0558 (chapter 09 §5) was a case of this kind.
- **Silence.** Alert when a sensor, log source or scanner stops reporting.

---

## 10. Check your own app

**Where it appears.** In dependencies far more than in your code. Still, look at yours:

```bash
grep -rnE "pickle\.loads|yaml\.load\(|eval\(|exec\(|child_process|os\.system|shell=True|ObjectInputStream|unserialize\(|render_template_string" src/
```

**Test your readiness**, more than for the bug:

- [ ] Open a shell in a staging container of your web app. Can you write to disk? Reach the internet? Read secrets of other services? Install a package?
- [ ] From there, run `env`. Each value is what an attacker would have. Which of them would still work next month?
- [ ] Pick a library. How long does it take you to answer "which services run it, in which version"?
- [ ] How long from a published fix to production? Measure the last one.
- [ ] Rotate your framework's signing or session secret in staging. What breaks? If nobody knows how, that's the finding.
- [ ] Would a `sh` started by the web process alert anyone?

**Fix in this order:** a dependency inventory; a read-only file system and non-root user; default-deny egress; a tested rotation procedure; then process alerts.

---

## 11. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| "Patched, closing the incident" | Attacker holds the keys | Rotate what the process could read |
| One `.env` with every secret in every service | Any service's RCE is all services' | Per-service secrets |
| Signing key in an environment variable | Copied once, valid until someone notices | KMS signing, or short-lived keys |
| Unrestricted egress | Second stage and exfiltration are free | Allowlist |
| `pickle.load` or `torch.load` on downloaded models | Code execution as a feature | `safetensors`; `weights_only=True`; sandbox |
| Monitoring apps but not the security controls | Equifax's certificate | Heartbeat alerts on sensors |

---

## 12. Interview questions

**Q1. A framework you use has a pre-auth RCE disclosed this morning. Walk me through the day.**
Identify exposure from SBOMs, mitigate at the edge, extend log retention, patch internet-facing services first, then look for prior exploitation. If a service was exposed while exploits were public and I can't
rule out compromise, I rebuild and rotate its secrets.

**Q2. Why did ToolShell victims get re-compromised after patching?**
The attackers had stolen the machine keys, which let them sign payloads that the server accepts. Patching removed the original bug, not the trust in that key.

**Q3. What does moving JWT signing to a KMS buy you?**
The key can't be exfiltrated, so the attacker's ability to mint tokens ends with their access. It also gives an audit log of signatures. It doesn't prevent misuse during the compromise.

**Q4. Which single control most limits an unknown RCE?**
I'd argue for egress allowlisting. It blocks second-stage download, command-and-control and bulk exfiltration, without needing to know the bug.

---

## Sources

- React, *Critical Security Vulnerability in React Server Components*: https://react.dev/blog/2025/12/03/critical-security-vulnerability-in-react-server-components
- React, *Denial of Service and Source Code Exposure in React Server Components*: https://react.dev/blog/2025/12/11/denial-of-service-and-source-code-exposure-in-react-server-components
- Rapid7 on CVE-2025-55182: https://rapid7.com/blog/post/etr-react2shell-cve-2025-55182-critical-unauthenticated-rce-affecting-react-server-components
- Rapid7 on CVE-2025-53770 (SharePoint): https://www.rapid7.com/blog/post/etr-zero-day-exploitation-of-microsoft-sharepoint-servers-cve-2025-53770/
- CSA Singapore, SharePoint remediation guide: https://www.csa.gov.sg/alerts-and-advisories/advisories/ad-2025-016/
- GAO-18-559, *Actions Taken by Equifax and Federal Agencies in Response to the 2017 Breach*: https://www.gao.gov/products/gao-18-559
- Python documentation, `pickle` security warning: https://docs.python.org/3/library/pickle.html
