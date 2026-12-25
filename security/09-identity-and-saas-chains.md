# 09 — Identity and SaaS chains: when nobody hacks anything

> **Prerequisites:** [`identity/04`](../identity/04-oauth2-foundations-and-flows.md) (OAuth grants),
> [`identity/02`](../identity/02-sessions-cookies-and-browser-security.md) (session theft).
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md).
>
> **THESIS:** in the largest breaches of recent years the attacker **logged in**. They used a stolen cookie, an OAuth token held by a vendor, a password an
> infostealer copied years ago, or a help-desk agent who wanted to be helpful. Nothing was exploited, so nothing was patched. The controls that matter are how
> long a credential lives, what it's bound to, who can issue a new one, and which outside companies hold yours.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [What the attacker actually wants](#1-what-the-attacker-actually-wants)
2. [Infostealers and Snowflake, 2024](#2-infostealers-and-snowflake-2024)
3. [Vendor tokens: Salesloft Drift, 2025](#3-vendor-tokens-salesloft-drift-2025)
4. [Vendor tokens again: Vercel, 2026](#4-vendor-tokens-again-vercel-2026)
5. [Signing keys: Storm-0558, 2023](#5-signing-keys-storm-0558-2023)
6. [Support systems: Okta, 2023](#6-support-systems-okta-2023)
7. [Phishing that works against passkeys](#7-phishing-that-works-against-passkeys)
8. [The help desk](#8-the-help-desk)
9. [Breaking the chain](#9-breaking-the-chain)
10. [If you are the vendor](#10-if-you-are-the-vendor)
11. [Check your own app and company](#11-check-your-own-app-and-company)
12. [Detecting it](#12-detecting-it)
13. [Anti-patterns](#13-anti-patterns)
14. [Interview questions](#14-interview-questions)
15. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Think of a festival wristband. Security checks your ticket and passport once, at the gate. After that, anyone wearing the wristband walks in.

Companies have made the gate excellent: hardware keys, fingerprints. So attackers stopped going to the gate. They take a wristband from someone's bag (a session cookie on an infected laptop). They ask the wristband office for a replacement (the
help desk). Or they rob the catering firm that was given 700 wristbands for its staff (a SaaS vendor with OAuth access to all its customers).

You defend by making wristbands expire soon, making them work only on one wrist, being strict about replacements, and knowing which caterers have them.

---

## 1. What the attacker actually wants

| Credential | Has MFA already been passed? | Survives a password change? |
|---|---|---|
| Password | No | No |
| Session cookie | **Yes** | Often, unless sessions are revoked |
| OAuth refresh token held by an app | Yes, consent was given once | **Often yes** |
| Primary refresh token of a registered device | Yes | **Yes** |
| API key, service account key | No human is involved | Yes |
| Token-signing key | Can create any of the above | Yes |

The rows lower down are worth more and are watched less. "We enforced MFA" protects the first row.

---

## 2. Infostealers and Snowflake, 2024

> **Case.** In 2024 an actor tracked as UNC5537 took data from Snowflake customers. Mandiant and Snowflake notified about 165 potentially affected organizations. Snowflake's own platform wasn't breached.

| Link | Detail |
|---|---|
| 1 | Infostealer malware had copied credentials from employee or **contractor** machines, some of them personal laptops also used for gaming and pirated software. The oldest dated back to 2020 |
| 2 | The credentials still worked. Some hadn't been rotated in up to four years |
| 3 | The accounts had **no MFA** |
| 4 | There was **no network allowlist**, so a login from anywhere was fine |
| 5 | Ordinary SQL exported the data |

Any one of links 2, 3 or 4 would have ended it. All three were customer settings, and the platform didn't insist on them at the time. That's a lesson for people who build platforms: **an optional control is off for the customers who need it most.**

An infostealer grabs everything in one pass: saved passwords, cookies, SSH keys, `.env` files, wallet files. If one is found on a laptop, "change the password" isn't the response. Everything that machine could reach needs revoking.

---

## 3. Vendor tokens: Salesloft Drift, 2025

> **Case.** Between 8 and 18 August 2025, an actor tracked as UNC6395 exported data from the Salesforce instances of hundreds of companies. Several were security vendors. None of them was attacked directly.

| Link | Detail |
|---|---|
| 1 | Access to the vendor's GitHub organization, March to June 2025 |
| 2 | From there to the AWS environment of Drift, its chat product |
| 3 | Drift's AWS held **OAuth tokens for customers' integrations** |
| 4 | The tokens were valid from any address, and queried each customer's Salesforce in bulk |
| 5 | The exports were **searched for further secrets**: AWS keys (`AKIA…`), passwords, Snowflake tokens |

Link 5 deserves attention. Support cases contain what customers paste into them: keys, logs, connection strings. The CRM was a store of credentials that nobody had classified as one.

Tokens were revoked on 20 August. Google later advised treating *all* tokens stored in or connected to Drift as compromised, not just the Salesforce ones. In November 2025 a similar pattern was reported with another Salesforce-connected vendor, Gainsight.

What would have limited it on the customer's side: IP restrictions on the connected app, a scope that couldn't read support cases, an alert on bulk exports, and no secrets in tickets.

---

## 4. Vendor tokens again: Vercel, 2026

> **Case.** In April 2026 the hosting platform Vercel disclosed unauthorized access. The first link was in a small AI company most readers hadn't heard of. This account relies on press and researcher summaries of the two companies' statements, which differ on some details.

| Link | Detail |
|---|---|
| 1 | Context.ai, a small AI tool, was compromised. Researchers trace it to an infostealer infection of an employee around February 2026 |
| 2 | The attacker obtained OAuth tokens belonging to the tool's users |
| 3 | A **Vercel employee** had connected the tool to their corporate Google Workspace account |
| 4 | That account led into internal systems |
| 5 | Some customers' **environment variables that weren't marked "sensitive"** were readable. Vercel said it had no evidence that the ones marked sensitive were read |

Three lessons, each for a different reader:

- **As an employer:** one person's click on "Allow" extended trust to a startup's laptop security. Restrict which third-party apps can receive workspace scopes, and review the list.
- **As a platform:** the write-only storage held. The readable kind didn't. If the safe option exists, make it the default.
- **As a customer:** your deployment platform holds your database password. Mark secrets as write-only, and prefer OIDC federation, where there's no stored secret to read. Then practise rotating all of them in one day.

---

## 5. Signing keys: Storm-0558, 2023

> **Case.** From May 2023, an actor read mail of 22 organizations and more than 500 people, including US government officials, using **forged tokens** signed with a genuine Microsoft key.

| Link | What should have stopped it |
|---|---|
| A 2016 consumer signing key was stolen | Keys in hardware that can't export them |
| The key was still trusted in 2023 | Retirement. It was meant to be retired in 2021; manual rotation had been paused |
| A **consumer** key could sign **enterprise** tokens that were accepted | Checking that the issuer and the key belong together. The shared library didn't make it clear that callers had to do it |
| Discovery | A customer, the US State Department, noticed it, thanks to a more expensive log tier |

How the key was stolen is **still unknown**. Microsoft first published a likely explanation involving a crash dump and later corrected it. The US Cyber Safety Review Board's report of April 2024 called the intrusion preventable.

In 2025 a researcher found a related gap in Entra ID (CVE-2025-55241): internal "actor tokens" plus a missing tenant check in an old API could have allowed impersonation of nearly any user in **any** tenant, with little logging. It was fixed quickly, and no abuse was found.

**For your app**, the same check in one line of principle: *a key is valid only for the issuer that published it.* If you accept tokens from several issuers, select the key set **by the verified issuer from your configuration**, and compare tenant, audience and issuer every time ([identity/03](../identity/03-jwt-jose-and-signing-keys.md)).

---

## 6. Support systems: Okta, 2023

> **Case.** Between 28 September and 17 October 2023 an intruder was inside Okta's customer support system. Files of 134 customers were accessed, and session tokens from some were used against five.

| Link | Detail |
|---|---|
| 1 | An employee signed in to a **personal** Google profile in Chrome on a work laptop |
| 2 | A service account's credential was saved to that profile. The personal account or device was the likely point of theft |
| 3 | The service account could view support cases |
| 4 | Cases contained **HAR files**: browser recordings uploaded for troubleshooting, with **live session cookies** inside |
| 5 | The cookies opened customers' admin consoles |

Customers, including 1Password, BeyondTrust and Cloudflare, detected it before the vendor did.

If your support team asks for HAR files, strip cookies and `Authorization` headers **in the user's browser before upload**. Bind admin sessions to a network or device, so that a copied cookie fails elsewhere. And block personal profiles in managed browsers.

---

## 7. Phishing that works against passkeys

Passkeys stop fake login pages. These methods don't use one: the victim signs in to the **real** site.

**Device-code phishing.** The device flow exists for TVs: "go to this address and type this code". The attacker starts the flow and sends the victim *their* code. The victim types it on the genuine Microsoft page and approves with a genuine passkey, and the attacker's device receives the tokens. Microsoft described such a campaign, Storm-2372, in February 2025.

In November 2026 Huntress described cases where the attackers then **registered a device** of their own: 468 rogue devices, 326 identities, 305 organizations. A registered device obtains a primary refresh token, which survives a password reset. Hence the order of cleanup:

```
1. delete the rogue device   2. revoke sessions   3. reset credentials
```

In the wrong order, the attacker just gets new tokens.

**ConsentFix** (Push Security, December 2025). The victim signs in normally, the browser ends on a `localhost` error page, and the lure asks them to paste that address "to continue". The URL holds an OAuth authorization code for a first-party tool such as Azure CLI. By April 2026 an automated variant was reported.

**Consent phishing.** The victim approves a malicious app. In December 2024, a developer at **Cyberhaven** authorized an app named "Privacy Policy Extension". It could publish to the Chrome Web Store, and a malicious version of the company's own extension was live for about 25 hours, over Christmas, on roughly 400,000 browsers.

Defence is configuration, not training alone: **block the device-code flow** by policy except for the few who need it; allow user consent only for verified, pre-approved apps; require MFA or a managed device to register devices.

**If you implement a device flow yourself:** show what is requesting access, where it is and what it will be able to do; keep codes short-lived; never let a link pre-fill the code and skip the comparison; and don't let the resulting token change security settings.

---

## 8. The help desk

The process for people who lost everything is, by design, a login without credentials.

| Case | What happened |
|---|---|
| **MGM Resorts, 2023** | Reported to have begun with a call to the IT help desk impersonating an employee. Ended in ransomware and a cost MGM put at about $100 million |
| **Scattered Spider generally** | CISA's advisory, updated in July 2025: callers persuade the desk to reset a password **and** move MFA to a new device, sometimes over several calls that collect the desk's own procedure |
| **Uber, 2022** | A contractor's purchased password, then repeated push prompts plus a message pretending to be IT, until one was approved. Inside: a script containing admin credentials for the secrets manager |
| **Coinbase, 2025** | Overseas support agents were **bribed** to copy customer data. 69,461 people were affected. The attacker demanded $20 million, and Coinbase refused |

Note the last one. No process for verifying callers helps if the agent is the attacker. What helps is **limiting what one agent can see and how fast**: search for one customer with an open ticket, masked fields, and a rate alert.

A workable reset process: call back on the number in the HR system, never one given by the caller; or have the manager confirm over video; delay for privileged accounts; notify all the person's channels; and give the agent the explicit right to say no to anyone, including executives.

---

## 9. Breaking the chain

| Control | Infostealer | Vendor tokens | Device code | Help desk |
|---|---|---|---|---|
| Phishing-resistant MFA | – | – | – | – (reset moves it) |
| Short sessions, re-authentication for admin actions | ✔ | – | limits | limits |
| Sessions bound to device | ✔ | – | ✔ (if a managed device is required) | limits |
| IP or network allowlist for admin and service accounts | ✔ | ✔ | ✔ | ✔ |
| App allowlist and scope review | – | ✔ | ✔ | – |
| Write-only secrets, OIDC federation | limits | ✔ | – | – |
| Export limits and alerts | ✔ | ✔ | ✔ | ✔ |

The first row isn't an argument against passkeys: they remove the *most common* attack. It shows what's left after them.

**Session binding is becoming practical.** Device Bound Session Credentials (DBSC) tie a session to a key in the machine's TPM. A short-lived cookie is refreshed only by proving possession of the key, so a copied cookie dies within minutes. Chrome 146 made it available on Windows in April 2026, with fallback to normal cookies elsewhere. If you
run your own sessions, it's worth adding for admin users. For APIs, DPoP and mTLS do the same job ([identity/07](../identity/07-oauth-hardening-and-advanced-specs.md)).

---

## 10. If you are the vendor

Many readers build products that hold *other companies'* tokens. You are link 3 in someone's table.

- **Encrypt customer tokens with a separate key** (KMS, per tenant if feasible), with decryption allowed only to the service that calls the API. A database dump or a CI role should be useless.
- **Request the narrowest scopes**, and let customers refuse the optional ones.
- **Publish fixed egress IPs**, so that customers can allowlist you. Drift-type theft then fails outside your network.
- **Rotate refresh tokens** on use, and detect reuse.
- **Build the kill switch now:** revoke every token for one customer, or for all, in one command. Test it quarterly.
- **Delete tokens at offboarding.** Old trials are pure liability.

---

## 11. Check your own app and company

**Company, about two hours:**

- [ ] Export the list of third-party apps with access to Google Workspace or Microsoft 365. Sort by scope. Who uses each? Remove the unknown ones.
- [ ] Is device-code flow blocked? Can any user register a device, or consent to any app?
- [ ] Which data platforms allow password-only logins? Service accounts included.
- [ ] Search your ticket system for `AKIA`, `BEGIN PRIVATE KEY`, `password=`, `xoxb-`, `ghp_`.
- [ ] Phone your own help desk and ask to reset an admin's MFA. Agree it with management first, in writing.

**Application:**

- [ ] Take a session cookie from one browser to another machine and network. Does it work? For how long? Does it work for admin actions?
- [ ] Change the password. Are other sessions, refresh tokens and API keys revoked, or at least shown?
- [ ] If you verify JWTs from several issuers, sign a token with issuer A's key claiming issuer B, in a test. It must fail.
- [ ] Where do you store customers' tokens? Who can decrypt them? Can you revoke them all today?
- [ ] Are your platform's environment variables marked sensitive?
- [ ] What can one support agent export in an hour?

---

## 12. Detecting it

- **A session that changes network and device fingerprint** in the middle of its life.
- **A service integration calling from a new network.** Vendor traffic is very regular, so this is a cheap, high-value alert.
- **Bulk export jobs**, their size compared with that account's history, and deletion of job records afterwards.
- **New device registration within minutes of a sign-in.**
- **Password reset and MFA change for the same person within an hour, both by the help desk.**
- **Tokens whose signing key doesn't match their issuer or was never seen before.**

You need the logs. In Storm-0558 the decisive ones were a paid extra. Ask vendors about log access *before* signing.

---

## 13. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| "We have MFA" as the answer to session theft | The cookie has passed MFA | Binding, short sessions, re-authentication |
| Any employee can connect any app | Your security equals that of the weakest startup | App allowlist |
| Incident response starts with a password reset | Tokens and devices survive | Device, sessions, credentials, in that order |
| Secrets in tickets and chat | The CRM breach becomes a cloud breach | Scan and redact on entry |
| Security settings optional for customers | Snowflake | Secure defaults, enforced for admins |
| Long-lived integration tokens without IP limits | Replay from anywhere | Allowlist, rotation |

---

## 14. Interview questions

**Q1. All staff use hardware keys. How would an attacker still get in?**
Steal a session through an infostealer, use a vendor's OAuth token, get a device code approved, persuade the help desk to enrol a new key, or bribe someone. None involves a fake login page.

**Q2. A laptop had an infostealer for a day. What do you do?**
Isolate and rebuild the machine. Revoke sessions and refresh tokens for each account used on it, then rotate passwords, SSH keys, cloud keys and `.env` secrets it held. Check for new devices, OAuth grants, mail rules and API keys created since. The password is the least of it.

**Q3. You offer an integration that stores Salesforce tokens for 700 customers. Design for your own breach.**
Tokens encrypted with a dedicated KMS key usable by one service; that service has fixed egress IPs that customers allowlist; minimal scopes; anomaly alerts per tenant; a tested one-command revocation; tokens deleted at offboarding.

**Q4. What made the Storm-0558 key so powerful?**
Scope and age. One key was accepted in a system it was never meant for, years after its intended retirement. Validating issuer and key together, or retiring it on time, would have broken the chain even after the theft.

---

## Sources

- Google Cloud/Mandiant, *UNC5537 Targets Snowflake Customer Instances*: https://cloud.google.com/blog/topics/threat-intelligence/unc5537-snowflake-data-theft-extortion
- Google Threat Intelligence, *Widespread Data Theft Targets Salesforce Instances via Salesloft Drift*: https://cloud.google.com/blog/topics/threat-intelligence/data-theft-salesforce-instances-via-salesloft-drift
- Vercel, *April 2026 security incident*: https://vercel.com/kb/bulletin/vercel-april-2026-security-incident
- Trend Micro, *The Vercel Breach*: https://www.trendmicro.com/en_us/research/26/d/vercel-breach-oauth-supply-chain.html
- CISA, *Cyber Safety Review Board report on the Summer 2023 Microsoft Exchange Online Intrusion*: https://www.cisa.gov/resources-tools/resources/CSRB-Review-Summer-2023-MEO-Intrusion
- Okta, *Unauthorized Access to Okta's Support Case Management System: Root Cause and Remediation*: https://sec.okta.com/articles/2023/11/unauthorized-access-oktas-support-case-management-system-root-cause/
- Microsoft, *Storm-2372 conducts device code phishing campaign*: https://www.microsoft.com/en-us/security/blog/2025/02/13/storm-2372-conducts-device-code-phishing-campaign/
- Huntress, *Device code phishing and M365 device registrations*: https://www.huntress.com/blog/device-code-phishing-m365-registrations
- Push Security, *ConsentFix*: https://pushsecurity.com/blog/consentfix
- Cyberhaven, *Chrome extension security incident*: https://www.cyberhaven.com/blog/cyberhavens-chrome-extension-security-incident-and-what-were-doing-about-it
- CISA, *Scattered Spider*, AA23-320A: https://www.cisa.gov/news-events/cybersecurity-advisories/aa23-320a
- Uber, *Security update*, September 2022: https://www.uber.com/newsroom/security-update/
- Coinbase, *Protecting Our Customers: Standing Up to Extortionists*: https://www.coinbase.com/blog/protecting-our-customers-standing-up-to-extortionists
- Google, *Protecting cookies with Device Bound Session Credentials*: https://blog.google/security/protecting-cookies-with-device-bound-session-credentials/
