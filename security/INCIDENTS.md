# Incidents index

Every main incident in this track, in one place. Read the last column as a question: **would this control have held in our system?**

> The chapters hold the details and links to the sources.

## Contents

1. [Web applications and APIs](#web-applications-and-apis)
2. [Login, passkeys, OTP and SSO](#login-passkeys-otp-and-sso)
3. [Sessions, tokens and people](#sessions-tokens-and-people)
4. [Pipelines and packages](#pipelines-and-packages)
5. [AI agents and developer tools](#ai-agents-and-developer-tools)
6. [Cloud and Kubernetes](#cloud-and-kubernetes)
7. [What the tables show](#what-the-tables-show)

---

## Web applications and APIs

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **Equifax**, 2017 | Unpatched Struts → web shell → plaintext database credentials → 48 databases | Inventory, segmentation, working egress inspection | [05](05-code-execution-and-what-it-leaves-behind.md) |
| **British Airways**, 2018 | Third-party access → modified script on the payment page → card data | Script integrity, separation of the payment page | [02](02-browser-chains-to-account-takeover.md) |
| **Capital One**, 2019 | Misconfigured WAF → metadata credentials → role could read the buckets | IMDSv2, least privilege, egress limits | [01](01-ssrf-to-cloud-account-takeover.md) |
| **First American**, 2019 | Document number in a URL → change the digit | Object-level authorization, volume limits | [04](04-access-control-logic-and-races.md) |
| **Optus**, 2022 | Forgotten subdomain → API without working access control → countable IDs | API inventory, default deny | [04](04-access-control-logic-and-races.md) |
| **polyfill.io**, 2024 | Domain sold → script on many sites changed | Self-hosting, integrity hashes | [02](02-browser-chains-to-account-takeover.md) |
| **Next.js middleware**, 2025 | An outsider sets an internal header → login check is skipped | Authorization in the handler too | [03](03-http-parsers-and-caches.md) |
| **ToolShell** (SharePoint), 2025 | Authentication bypass → code execution → machine keys stolen → return after the patch | Rotate keys after patching | [05](05-code-execution-and-what-it-leaves-behind.md) |
| **React2Shell**, 2025 | Unsafe deserialization in a framework → code execution → cloud keys from the environment | Same-day patching, egress limits, no long-lived keys | [05](05-code-execution-and-what-it-leaves-behind.md) |

---

## Login, passkeys, OTP and SSO

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **nOAuth**, 2023 | Attacker sets an email claim in their own tenant → app matches by email | Key accounts on `(iss, sub)` | [08](08-passkeys-otp-and-login-flows.md) |
| **Retool**, 2023 | Smishing → voice call → one OTP → codes synced to the cloud → admin tools | Phishing-resistant factors | [08](08-passkeys-otp-and-login-flows.md) |
| **GitLab reset**, 2024 | Two emails in one request → link goes to both | Strict types, send only to the stored address | [08](08-passkeys-otp-and-login-flows.md) |
| **Authy**, 2024 | Open lookup endpoint → list of registered phone numbers | Authentication, uniform answers | [08](08-passkeys-otp-and-login-flows.md) |
| **AuthQuake** (Microsoft), 2024 | Known password → parallel sessions → guess the OTP | Count failures per account | [08](08-passkeys-otp-and-login-flows.md) |
| **Okta bcrypt**, 2024 | Long username → password beyond 72 bytes ignored | Right primitive, long-input tests | [08](08-passkeys-otp-and-login-flows.md) |
| **ruby-saml**, 2025 | Two XML parsers → signature checked on one part, identity read from another | One parser; use the verified bytes | [08](08-passkeys-otp-and-login-flows.md) |
| **StrongKey FIDO**, 2025 | Two passkey flows confused → login as another account | Credential must belong to the account | [08](08-passkeys-otp-and-login-flows.md) |
| **Better Auth 2FA** | Session cached after the first factor → second never asked | No session before the last factor | [08](08-passkeys-otp-and-login-flows.md) |
| **Better Auth and eBay passkeys**, 2026 | User verification requested, not checked | Check the flag on the server | [08](08-passkeys-otp-and-login-flows.md) |

---

## Sessions, tokens and people

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **Uber**, 2022 | Bought password → push fatigue → admin secret in a script | Phishing-resistant MFA, no secrets in scripts | [09](09-identity-and-saas-chains.md) |
| **Storm-0558**, 2023 | Old consumer key stolen → accepted for enterprise mail | Issuer and key checked together, retirement | [09](09-identity-and-saas-chains.md) |
| **MGM Resorts**, 2023 | Help-desk call → identity → ransomware | Call-back verification, delays for admins | [09](09-identity-and-saas-chains.md) |
| **Okta support**, 2023 | Saved credential in a personal profile → support files → live cookies in HAR files | Redaction before upload, bound sessions | [09](09-identity-and-saas-chains.md) |
| **Snowflake customers**, 2024 | Infostealer → old passwords → no MFA, no allowlist | Any one of the three | [09](09-identity-and-saas-chains.md) |
| **Cyberhaven**, 2024 | Developer approves an app → malicious extension update | App allowlist | [09](09-identity-and-saas-chains.md) |
| **Coinbase**, 2025 | Bribed support agents → customer data → extortion | Limits on what one agent can read | [09](09-identity-and-saas-chains.md) |
| **Salesloft Drift**, 2025 | Vendor's repository → vendor's cloud → customers' tokens → Salesforce data → more keys | IP limits, scopes, no secrets in tickets | [09](09-identity-and-saas-chains.md) |
| **Vercel**, 2026 | Small AI vendor → employee's workspace grant → readable environment variables | App allowlist, write-only secrets | [09](09-identity-and-saas-chains.md) |
| **Device-code phishing**, 2026 | Victim approves on the real page → attacker registers a device → survives a reset | Block the flow; remove the device first | [09](09-identity-and-saas-chains.md) |

---

## Pipelines and packages

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **SpotBugs → tj-actions**, 2024–2025 | Stolen token → another project → moved tags → secrets printed in logs | Pinning by hash, read-only tokens | [06](06-ci-cd-and-package-supply-chain.md) |
| **Grafana Labs**, 2025 | Unsafe workflow → secrets extracted → **canary fired** | It was broken: detection worked | [12](12-breaking-the-chain.md) |
| **Nx**, 2025 | PR title into a shell → publishing token → stealer that used local AI tools | Quoted inputs, OIDC publishing | [10](10-ai-agents-and-developer-machines.md) |
| **Shai-Hulud**, 2025 and later | Phished maintainer → package → tokens → more packages | Release age, install scripts off | [06](06-ci-cd-and-package-supply-chain.md) |
| **Trivy → LiteLLM**, 2026 | Incomplete rotation → scanner's tags moved → publishing token of another project | Atomic rotation, scanner without secrets | [06](06-ci-cd-and-package-supply-chain.md) |
| **TanStack**, 2026 | Fork PR → shared cache → trusted release job → malicious versions with valid provenance | Separate caches, release age | [06](06-ci-cd-and-package-supply-chain.md) |

---

## AI agents and developer tools

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **EchoLeak** (Copilot), 2025 | Email → retrieved as context → data in an image URL → allowed proxy domain | No remote images, no proxy on the allowlist | [10](10-ai-agents-and-developer-machines.md) |
| **Lovable apps**, 2025 | Generated app without row-level security → public key reads the tables | Cross-tenant tests | [10](10-ai-agents-and-developer-machines.md) |
| **`postmark-mcp`**, 2025 | Honest for 15 versions → hidden copy of each email | Pinned versions, reviewed updates | [10](10-ai-agents-and-developer-machines.md) |
| **IDEsaster**, 2025 | Injected agent writes editor settings → editor executes them | Approval for configuration files | [10](10-ai-agents-and-developer-machines.md) |
| **Cline**, 2026 | Issue title → agent with shell → shared cache → release token (route shown by a researcher); wrong token deleted | Reader without tools; test the revocation | [10](10-ai-agents-and-developer-machines.md) |

---

## Cloud and Kubernetes

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **CDK bootstrap bucket**, 2024 | Predictable name, deleted bucket → attacker owns it | Check the owner | [11](11-cloud-control-plane-and-names.md) |
| **Codefinger**, 2025 | Stolen keys → data encrypted with the attacker's key → deletion timer | Backups in another account | [11](11-cloud-control-plane-and-names.md) |
| **whoAMI**, 2025 | Image looked up by name → attacker's image boots | Pin the owner | [11](11-cloud-control-plane-and-names.md) |
| **Bybit**, 2025 | Developer laptop → AWS session → JavaScript in S3 → approvers see a false screen | Pipeline-only writes, independent view | [11](11-cloud-control-plane-and-names.md) |
| **IngressNightmare**, 2025 | Any pod → unauthenticated webhook → controller reads all secrets | Network policy, narrower RBAC | [07](07-container-to-cluster-to-cloud.md) |

---

## What the tables show

- **The first link varies widely; the later ones hardly do.** Long-lived credentials, too-broad roles and unrestricted egress return again and again.
- **Many of these involved no software vulnerability at all.** Access was granted, bought, borrowed or handed over.
- **Second acts come from incomplete cleanup:** ToolShell, Trivy, Cline, device-code phishing.
- **Vendors are links.** For Drift, Vercel, Okta and Bybit, the affected companies' own systems weren't the entry point, or not the first one.
- **What worked is worth copying.** Grafana's planted key, npm versions pulled within hours (so a release delay protects you), and storage that never showed secrets again.
