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
7. [Banks, payments and crypto](#banks-payments-and-crypto)
8. [Secret stores](#secret-stores)
9. [Kernel, runtimes and libraries](#kernel-runtimes-and-libraries)
10. [Concurrency, configuration and change](#concurrency-configuration-and-change)
11. [Researchers, bug bounties and lookalike code](#researchers-bug-bounties-and-lookalike-code)
12. [What the tables show](#what-the-tables-show)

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
| **Stack Overflow**, 2016 | 20,000 spaces in a post → slow pattern on the home page → site down | Length limit, plain function | [27](27-abuse-and-exhaustion.md) |
| **Cloudflare**, 2019 | Slow pattern in a firewall rule → deployed worldwide at once → 27 minutes | Engine with guaranteed time, stages | [27](27-abuse-and-exhaustion.md) |
| **GitHub**, 2012 | Extra form field `user_id` → key on another account → write access | List of permitted fields | [23](23-injection.md) |
| **Kibana**, 2019 | Prototype pollution → process options → code execution, exploited | Reject unknown keys | [23](23-injection.md) |
| **GitLab ExifTool**, 2021 | Upload without login → metadata removal chooses the parser by content → code execution | Conversion in isolation | [25](25-files-and-documents.md) |
| **Twitter**, 2022 | Endpoint links phone or email to account → 5.4 million profiles | Same answer, mass limits | [26](26-tenants-search-and-quiet-leaks.md) |
| **T-Mobile US**, 2023 | One API without proper authorization → 41 days → 37 million accounts | Authorization at the data, volume alarm | [24](24-apis-graphql-and-live-connections.md) |
| **MOVEit**, 2023 | SQL injection → administrator token → code execution → extortion | Bound values, hashed tokens | [23](23-injection.md) |
| **23andMe**, 2023 | Known passwords → about 14,000 accounts → 6.9 million relatives | Second factor, reach per account | [26](26-tenants-search-and-quiet-leaks.md) |
| **Rapid Reset**, 2023 | HTTP/2 requests opened and cancelled → 398 million per second | Count begun work | [27](27-abuse-and-exhaustion.md) |
| **Gitpod**, 2023 | WebSocket without origin check → workspace takeover | Check `Origin` | [24](24-apis-graphql-and-live-connections.md) |
| **Confluence**, 2024 | Template injection without login → code execution within days | Fixed templates, quick patching | [23](23-injection.md) |
| **Trello**, 2024 | Public lookup by email × 500 million → 15 million linked | Judge the whole set | [24](24-apis-graphql-and-live-connections.md) |
| **Dell**, 2024 | Partner account → countable service tags → 49 million records (claimed) | Check the relation, limit objects | [24](24-apis-graphql-and-live-connections.md) |
| **CosmicSting** (Magento), 2024 | XML entity → file read → code execution → 4,275 shops | No external entities | [23](23-injection.md) |
| **webpack / Canvas**, 2024 | Harmless-looking HTML → DOM clobbering → script execution | Forbid `id`/`name`, Trusted Types | [28](28-edges-browser-frameworks-and-cdn.md) |
| **Volkswagen**, 2024 | Open debug address → memory dump → cloud keys → 800,000 cars | Internal port, less data | [26](26-tenants-search-and-quiet-leaks.md) |
| **Cyberhaven**, 2024 | Phished developer → changed browser extension → session cookies | Two-person release, bound sessions | [28](28-edges-browser-frameworks-and-cdn.md) |
| **Copilot and GitHub**, 2025 | Briefly public → stored by the search engine → still readable when private | Rotate keys at once | [26](26-tenants-search-and-quiet-leaks.md) |
| **WinRAR**, 2025 | Archive with climbing names → file in autostart | Check every name before writing | [25](25-files-and-documents.md) |
| **Django**, 2025 | Request keys as filters → internal argument → SQL injection | Named filters | [23](23-injection.md) |
| **WhatsApp**, 2025 | Contact lookup without a limit → 3.5 billion numbers | Mass limits | [26](26-tenants-search-and-quiet-leaks.md) |
| **Apache Tika**, 2025 | XML in a PDF form → file read, internal requests | Isolated conversion, update the core | [23](23-injection.md), [25](25-files-and-documents.md) |
| **React source exposure**, 2025 | Crafted call → server function returns its own code | No secrets in code | [28](28-edges-browser-frameworks-and-cdn.md) |
| **OpenClaw**, 2026 | Website → local WebSocket → password guessed → agent takes orders | Origin, attempts limit | [24](24-apis-graphql-and-live-connections.md) |
| **Gemini bill**, 2026 | Stolen key → $82,314 in two days | Hard stop, restricted key | [27](27-abuse-and-exhaustion.md) |
| **Super Forms**, 2026 | Upload without login → web shell, 440,000 attempts reported | Storage that executes nothing | [25](25-files-and-documents.md) |
| **Neos**, 2026 | Upload processed before login → `.phar` not on the list → web shell | Login first, storage that executes nothing | [25](25-files-and-documents.md) |
| **Roundcube**, 2026 | Cleaning with text replacement → SQL injection before login, exploited | Bound values | [23](23-injection.md) |
| **Workers AI**, 2026 | Input larger than the memory pool → refused, but reported as done → others' data in 155 answers | Test the content, not only the status | [26](26-tenants-search-and-quiet-leaks.md) |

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
| **Nacos**, 2021 | A user agent text means "internal" → no login | Identity by key, not by header | [22](22-api-keys-internal-secrets-and-webhooks.md) |
| **Sourcegraph**, 2023 | Admin token in a public pull request → own account made admin → free API use | Narrow token, push protection | [22](22-api-keys-internal-secrets-and-webhooks.md) |
| **BeyondTrust**, 2024 | Flaw elsewhere → API key found → other cloud account → customers' passwords reset | One key per purpose and account | [22](22-api-keys-internal-secrets-and-webhooks.md) |
| **GitHub webhooks**, 2025–2026 | New delivery code puts the secret into a header → receivers' logs | Inspect real deliveries; sign with a private key | [22](22-api-keys-internal-secrets-and-webhooks.md) |
| **Google keys and Gemini**, 2026 | Public Maps key, unrestricted → Gemini enabled in the project → same key opens it | Restrict keys, one project per purpose | [22](22-api-keys-internal-secrets-and-webhooks.md) |
| **Unstract**, 2026 (no attack reported) | Default internal API key in the sample file → internal routes → other tenants' data | No default; refuse to start | [22](22-api-keys-internal-secrets-and-webhooks.md) |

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
| **axios**, 2026 | Fake workspace invitation → maintainer's computer → new dependency with an install script | Release age, install scripts off | [06](06-ci-cd-and-package-supply-chain.md) |
| **GitHub**, 2026 | Poisoned editor extension → one employee's token → 4,300 internal repositories | Extension allowlist, narrow tokens, alert on mass cloning | [06](06-ci-cd-and-package-supply-chain.md) |

---

## AI agents and developer tools

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **EchoLeak** (Copilot), 2025 | Email → retrieved as context → data in an image URL → allowed proxy domain | No remote images, no proxy on the allowlist | [10](10-ai-agents-and-developer-machines.md) |
| **Lovable apps**, 2025 | Generated app without row-level security → public key reads the tables | Cross-tenant tests | [10](10-ai-agents-and-developer-machines.md) |
| **`postmark-mcp`**, 2025 | Honest for 15 versions → hidden copy of each email | Pinned versions, reviewed updates | [10](10-ai-agents-and-developer-machines.md) |
| **IDEsaster**, 2025 | Injected agent writes editor settings → editor executes them | Approval for configuration files | [10](10-ai-agents-and-developer-machines.md) |
| **MCP Inspector**, 2025 | Website → developer tool on localhost without login → starts programs | Token, `Host` and `Origin` check | [21](21-mcp-security.md) |
| **Asana MCP**, 2025 | New entrance to old data → other organizations' objects visible | The product's own tenant checks | [21](21-mcp-security.md) |
| **Smithery**, 2025 (research) | `..` in a build setting → build credentials → 3,000 hosted servers | Path check, narrow token | [21](21-mcp-security.md) |
| **nginx-ui**, 2026 | Second MCP route without login, empty allowlist = everyone → control of nginx | One check for all routes | [21](21-mcp-security.md) |
| **LiteLLM MCP endpoint**, 2026 | Failed key check → empty user object → accepted | Raise, never return "nobody" | [21](21-mcp-security.md) |
| **Deadbugz**, 2026 (no confirmed victim) | Helpful pull request → normal for three calls → descriptions ask for credentials | Compare definitions on every listing | [21](21-mcp-security.md) |
| **Mittwald**, 2026 | Tool parameter in a shell command → tokens of all active users → customers' projects | No shell, few tokens, central logs | [21](21-mcp-security.md) |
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

## Banks, payments and crypto

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **Revolut**, 2022 | Declined in one system, refunded in the other → repeated | Refund only against a capture | [13](13-money-banks-payments-and-crypto.md) |
| **C&M Software / Pix**, 2025 | Bought employee access at a provider → payment orders in the banks' names | Two people, banks sign themselves, limits by hour | [13](13-money-banks-payments-and-crypto.md) |
| **Balancer V2**, 2025 | Rounding in the user's favor → tiny balances → many steps in one transaction | Invariant tests on random sequences | [13](13-money-banks-payments-and-crypto.md) |
| **Bithumb**, 2026 | Wrong unit in a promotion → credits beyond reserves | Credits from a funded budget account | [13](13-money-banks-payments-and-crypto.md) |
| **Drift Protocol**, 2026 | Trust built over months → approvals nobody could read → fake collateral | Readable approvals that expire; delays | [13](13-money-banks-payments-and-crypto.md) |
| **KelpDAO**, 2026 | Two data nodes compromised → others overloaded → failover → one verifier says yes | Several independent verifiers; stop on doubt | [13](13-money-banks-payments-and-crypto.md) |
| **WooCommerce payment plugins**, 2026 | Missing signature or empty secret → order marked as paid | Fail closed | [13](13-money-banks-payments-and-crypto.md) |
| **Payout APIs in India**, 2026 | Web server → bank API key → payouts past all checks | Separate payout service, limits at the bank | [13](13-money-banks-payments-and-crypto.md) |
| **Binance**, 2026 (preliminary) | Fake interview → engineer's laptop → valid signing requests | Independent check of what is signed | [13](13-money-banks-payments-and-crypto.md) |

---

## Secret stores

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **LastPass**, 2022 | Developer laptop → engineer's home computer → master password → vault backups | No path from personal devices; keys apart from backups | [14](14-password-managers-and-secret-stores.md) |
| **Coupang**, 2025 | Leaver keeps a signing key → valid tokens for anyone | Non-exportable keys, rotation at offboarding | [14](14-password-managers-and-secret-stores.md) |
| **Bitwarden CLI**, 2026 | npm publishing path → stealer on build servers, 90 minutes | Release age | [14](14-password-managers-and-secret-stores.md) |
| **Zeabur**, 2026 | Plaintext admin credentials in a private repository → customers' variables | Short-lived credentials, write-only secrets | [14](14-password-managers-and-secret-stores.md) |
| **1Password**, 2026 | Fake interview → SSH to the work computer → GitHub token → push deploys itself | Second reviewer; vault design limited the result | [14](14-password-managers-and-secret-stores.md) |

---

## Kernel, runtimes and libraries

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **LangChain**, 2025 | Marker key inside user data → loaded as an object → environment secrets | Escape markers, allowlist of types | [15](15-kernel-runtimes-and-libraries.md) |
| **Copy Fail**, 2026 | Any local user, also in a container → writes the shared page cache → root | Fast node patching, seccomp, VM boundary | [15](15-kernel-runtimes-and-libraries.md) |
| **Langflow**, 2026 | Public endpoint accepts a flow definition → runs it | Accept an ID only; not on the internet | [15](15-kernel-runtimes-and-libraries.md) |
| **LiteLLM**, 2026 | Invalid API key → SQL text → provider keys | Bound parameters; rotate after patching | [15](15-kernel-runtimes-and-libraries.md) |
| **Liquid Network**, 2026 | Ambiguous cache key → proof check skipped → coins created | Lengths in the key | [15](15-kernel-runtimes-and-libraries.md) |
| **Coldcard**, 2021–2026 | Build flag defined as 0 → software random numbers → guessable keys | A check of the linked binary | [15](15-kernel-runtimes-and-libraries.md) |
| **Node2Shell**, 2026 | Brotli inside the runtime → memory write | Inventory of runtimes, supported versions | [15](15-kernel-runtimes-and-libraries.md) |

---

## Concurrency, configuration and change

Most of these had no attacker. Each is a weakness one could have used.

| Incident | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **ChatGPT**, 2023 | Cancelled request → pooled connection keeps the answer → next user reads it | Close such connections; owner check on output | [16](16-concurrency-configuration-and-change.md) |
| **Microsoft AI**, 2020–2023 | Sharing link for the whole storage account in a public repository | Short life, narrow path, read-only | [16](16-concurrency-configuration-and-change.md) |
| **CrowdStrike**, 2024 | 21 fields defined, 20 supplied → every machine at once | Staged rollout of data | [16](16-concurrency-configuration-and-change.md) |
| **Google Cloud**, 2025 | Empty fields in a policy → never-tested path → worldwide in seconds | Flag, stages, backoff | [16](16-concurrency-configuration-and-change.md) |
| **Tea**, 2025 | Old bucket left open → ID photos | Retention that runs | [16](16-concurrency-configuration-and-change.md) |
| **DynamoDB**, 2025 | Slow worker applies an old plan → another cleans it up → no address | Check and write in one step | [16](16-concurrency-configuration-and-change.md) |
| **Cloudflare**, 2025 | Duplicate rows → file over the limit → proxy stops | Keep the last good file | [16](16-concurrency-configuration-and-change.md) |
| **Moltbook**, 2026 | Row-level security off → public key reads and writes everything | Closed by default | [16](16-concurrency-configuration-and-change.md) |
| **Lloyds**, 2026 | Two customers at the same moment → each other's transactions | Two-user tests, owner check | [16](16-concurrency-configuration-and-change.md) |
| **ServiceNow, Salesforce guest users**, 2026 | Endpoint or guest user open → customer data | Hourly probe without login | [16](16-concurrency-configuration-and-change.md) |

---

## Researchers, bug bounties and lookalike code

| Case | Chain in one line | What would have broken it | Ch |
|---|---|---|---|
| **Valve and Smart2Pay**, 2021 | Fields signed without separators → amount read differently | Unambiguous encoding | [17](17-lessons-from-researchers-and-bug-bounties.md) |
| **GitLab email race**, 2022 | Two address changes at once → confirmation for a foreign address arrives | One row per confirmation | [17](17-lessons-from-researchers-and-bug-bounties.md) |
| **GitHub, email parsing**, 2024 | Two readings of an address → verified at a foreign domain → "zero trust" opens | No access by email domain | [17](17-lessons-from-researchers-and-bug-bounties.md) |
| **HackerOne session cookie**, 2019 | Cookie pasted into a comment → confidential reports read | Sessions bound to the device | [17](17-lessons-from-researchers-and-bug-bounties.md) |
| **Mars password reset**, 2025 | Browser told the server the code was right | Server-side record of the check | [17](17-lessons-from-researchers-and-bug-bounties.md) |
| **Beacon**, 2026 | Key in public JavaScript → backups → all customer data | Scan the build, small roles | [18](18-what-the-public-archives-show.md) |
| **Zeabur**, 2026 | Leaked app key → private configuration repository → all regions | No secrets in repositories | [18](18-what-the-public-archives-show.md) |
| **Poisoned customer record**, 2026 | Support form → workflow input → shell → administrator | Input as variable, small deploy role | [18](18-what-the-public-archives-show.md) |
| **RubyGems**, 2026 | New API key in the answer, no `private` → CDN hands it to others | `private, no-store` by default | [19](19-code-that-looks-secure.md) |
| **Railway**, 2026 | CDN switched on by mistake → pages of logged-in users | Same | [19](19-code-that-looks-secure.md) |
| **Loom**, 2023 | Session cookies cached for one second → wrong accounts | Same | [19](19-code-that-looks-secure.md) |
| **Milk Sad**, 2023 | Wallet keys from the clock → all of them can be tried | A secure random source | [19](19-code-that-looks-secure.md) |
| **LinkedIn**, 2012 | SHA-1 without salt → one word list for all users | Salt and a slow hash | [20](20-checking-passwords.md) |
| **Adobe**, 2013 | Passwords encrypted with one key → equal ones visible | Hash, never encrypt | [20](20-checking-passwords.md) |
| **Ashley Madison**, 2015 | bcrypt, but an MD5 copy beside it → over 11 million cracked | Remove every weak copy | [20](20-checking-passwords.md) |
| **New York taxis**, 2014 | Hash of few possible numbers → all reversed | Random IDs | [19](19-code-that-looks-secure.md) |

---

## What the tables show

- **The first link varies widely; the later ones hardly do.** Long-lived credentials, too-broad roles and unrestricted egress return again and again.
- **Many of these involved no software vulnerability at all.** Access was granted, bought, borrowed or handed over.
- **Second acts come from incomplete cleanup:** ToolShell, Trivy, Cline, device-code phishing.
- **Many large leaks were made of permitted requests.** Dell, Trello, WhatsApp and Twitter: each answer was fine, all of them together weren't.
- **Vendors are links.** For Drift, Vercel, Okta and Bybit, the affected companies' own systems weren't the entry point, or not the first one.
- **The last component before the damage trusted the one before it.** The bank trusted the server, the signer trusted the request, the cache trusted its key.
- **What worked is worth copying.** Grafana's planted key, npm versions pulled within hours (so a release delay protects you), and storage that never showed secrets again.
