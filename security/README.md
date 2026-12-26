# security — How real breaches are chained, and how to break the chain

Most security material explains one bug at a time. Real breaches are sequences: a fetch feature, plus a readable metadata endpoint, plus a role with too many rights. Each piece
looked minor on somebody's list. This track teaches the sequences, using **public incidents**, and shows how to find the same shape in **your own application**.

> **How this track relates to the rest of the repo.** [`identity/`](../identity/README.md) explains how login and authorization protocols work; this track shows how they
> fail in combination. Prompt injection has its own depth in [`ai-rag/17`](../ai-rag/17-safety-guardrails-and-prompt-injection.md), and Kubernetes policy in
> [`kubernetes/28`](../kubernetes/28-runtime-security-and-policy.md). Chapters here link to them instead of repeating them.

**Use it to defend.** Chapters describe mechanisms and what broke, and leave out working exploits. Test only systems you own or have written permission to test. Many checks are safe on staging and not on production, and say so.

---

## 1. The one-paragraph version

Every attack step **needs** something and **gives** something. A chain works because each step gives exactly what the next one needs. So you don't have to fix everything: you have to make sure every path to what matters is
broken at least once, preferably twice by controls that fail independently. The same dozen controls come up in nearly every incident ([chapter 12](12-breaking-the-chain.md) §3), and a planted fake credential catches many of the rest.

---

## 2. Reading order

| If you want to… | Read |
|---|---|
| Understand the method | 00 → 01 → 12 |
| Protect a web application or API | 00 → 04 → 02 → 03 → 08 |
| Ship passkeys, OTP or SSO without a bypass | 08 → 09 → [`identity/01`](../identity/01-passwords-mfa-and-passkeys.md) |
| Protect your pipeline and dependencies | 06 → 10 → 11 |
| Protect cloud and Kubernetes | 01 → 07 → 11 |
| Use AI agents, or build them into a product | 10 → 06 → [`ai-rag/17`](../ai-rag/17-safety-guardrails-and-prompt-injection.md) |
| Build an API, GraphQL or live updates | 04 → 24 → 23 → 27 |
| Accept files from users | 25 → 01 → 05 |
| Run a product with many customers in one database | 04 → 26 → 16 |
| Sell something, send SMS, or pay for AI per call | 27 → 13 → 22 |
| Build with React, Next.js or another full-stack framework | 02 → 28 → 03 |
| Issue API keys, connect services, send or receive webhooks | 22 → 13 → [`identity/12`](../identity/12-workload-and-service-identity.md) |
| Build or connect MCP servers | 21 → 10 → [`identity/13`](../identity/13-mcp-and-agent-protocol-authorization.md) |
| Move money, or take payments | 04 → 13 → 16 |
| Store secrets for yourself or customers | 14 → 09 → [`identity/08`](../identity/08-storing-credentials-and-tokens-at-rest.md) |
| Run servers and keep dependencies patched | 05 → 15 → 07 |
| Prevent leaks and outages that need no attacker | 16 → 04 → 11 |
| Store and check passwords correctly | 20 → 08 |
| Review code that hashes, signs or caches | 19 → 04 → 03 |
| Learn from bug reports and public archives | 17 → 18 |
| Start a security program in a small team | 12, then the chapters its plan links to |
| Look up an incident | [`INCIDENTS.md`](INCIDENTS.md) |

---

## 3. Chapters

| Doc | Topic | Main incidents |
|---|---|---|
| [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md) | Capabilities, choke points, why severity scores mislead, a chain solver in Python | – |
| [`01-ssrf-to-cloud-account-takeover.md`](01-ssrf-to-cloud-account-takeover.md) | SSRF, metadata services, role permissions, a safe fetcher | Capital One |
| [`02-browser-chains-to-account-takeover.md`](02-browser-chains-to-account-takeover.md) | XSS, forgotten subdomains, OAuth redirects, reset poisoning, third-party scripts | polyfill.io, British Airways |
| [`03-http-parsers-and-caches.md`](03-http-parsers-and-caches.md) | Request smuggling, proxy and app disagreement, cache poisoning and deception | Next.js middleware |
| [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md) | Object-level access, tenant isolation, race conditions, workflow bugs | First American, Optus |
| [`05-code-execution-and-what-it-leaves-behind.md`](05-code-execution-and-what-it-leaves-behind.md) | Deserialization, what a hijacked process can reach, patch *and* rotate | React2Shell, ToolShell, Equifax |
| [`06-ci-cd-and-package-supply-chain.md`](06-ci-cd-and-package-supply-chain.md) | CI triggers, tags, caches, worms, provenance | tj-actions, TanStack, Trivy, Shai-Hulud |
| [`07-container-to-cluster-to-cloud.md`](07-container-to-cluster-to-cloud.md) | RBAC escalation, node roles, escapes, flat networks | IngressNightmare |
| [`08-passkeys-otp-and-login-flows.md`](08-passkeys-otp-and-login-flows.md) | **OTP limits, half-logged-in state, passkey server checks, reset, account linking, SAML** | AuthQuake, Better Auth, GitLab, Retool |
| [`09-identity-and-saas-chains.md`](09-identity-and-saas-chains.md) | Infostealers, vendor tokens, signing keys, device-code phishing, help desks | Snowflake, Salesloft Drift, Vercel, Okta |
| [`10-ai-agents-and-developer-machines.md`](10-ai-agents-and-developer-machines.md) | Prompt injection as a link, exits, editor configuration, MCP | Cline, EchoLeak, IDEsaster |
| [`11-cloud-control-plane-and-names.md`](11-cloud-control-plane-and-names.md) | Names others can claim, trust policies, IAM escalation, destructive attacks | Bybit, whoAMI, Codefinger |
| [`12-breaking-the-chain.md`](12-breaking-the-chain.md) | Prioritizing, twelve controls, canaries, response order, **a 90-day plan** | Grafana Labs |
| [`13-money-banks-payments-and-crypto.md`](13-money-banks-payments-and-crypto.md) | Payout APIs, **payment webhooks**, rounding, signing and approvals | Pix, Balancer, KelpDAO, Drift, Binance |
| [`14-password-managers-and-secret-stores.md`](14-password-managers-and-secret-stores.md) | Where vaults are open, signing keys, "zero knowledge" tested | LastPass, 1Password, Bitwarden CLI, Coupang |
| [`15-kernel-runtimes-and-libraries.md`](15-kernel-runtimes-and-libraries.md) | Kernel bugs under containers, runtime copies, AI libraries, cache keys, **how to read an audit** | Copy Fail, Node2Shell, LiteLLM, Langflow, vLLM, Coldcard |
| [`16-concurrency-configuration-and-change.md`](16-concurrency-configuration-and-change.md) | Customers seeing each other, races in automation, data pushed everywhere, open settings | Lloyds, ChatGPT, DynamoDB, CrowdStrike, Cloudflare |
| [`17-lessons-from-researchers-and-bug-bounties.md`](17-lessons-from-researchers-and-bug-bounties.md) | PortSwigger research and disclosed HackerOne reports, sorted by the mistake | Valve, GitLab email race, SAML "Fragile Lock", HTTP Terminator |
| [`18-what-the-public-archives-show.md`](18-what-the-public-archives-show.md) | **102 cloud breaches and 15,000 reports counted**, a Rails audit, which public repository answers what | Beacon, Zeabur, the poisoned customer record |
| [`19-code-that-looks-secure.md`](19-code-that-looks-secure.md) | **Anti-patterns of hashing, signatures, caching, randomness, encryption**, with runnable code | RubyGems, Railway, Loom, Milk Sad, GitHub |
| [`20-checking-passwords.md`](20-checking-passwords.md) | **Why `==` isn't enough**, salt, bcrypt, scrypt and Argon2id explained, migration, limits | LinkedIn, Adobe, Ashley Madison |
| [`21-mcp-security.md`](21-mcp-security.md) | **MCP servers as API and as text source**: open doors, changing tools, stored tokens, false limits, with runnable code | Mittwald, nginx-ui, Deadbugz, Asana |
| [`22-api-keys-internal-secrets-and-webhooks.md`](22-api-keys-internal-secrets-and-webhooks.md) | **API key validation, internal service keys, webhook secrets**, default secrets, trusted headers, rotation, with runnable code | BeyondTrust, Unstract, Milvus, GitHub webhooks, Google keys |
| [`23-injection.md`](23-injection.md) | **Data that turns into instructions**: SQL beyond placeholders, ORM leaks, NoSQL, mass assignment, templates, XML, spreadsheets | MOVEit, Django, Confluence, CosmicSting |
| [`24-apis-graphql-and-live-connections.md`](24-apis-graphql-and-live-connections.md) | **Every other entrance to the same data**: old versions, GraphQL, WebSockets, CORS, partner APIs | Dell, T-Mobile, Trello, Gitpod |
| [`25-files-and-documents.md`](25-files-and-documents.md) | **Upload, unpack, convert, download**, and the isolated room for it | GitLab, WinRAR, Super Forms, Tika |
| [`26-tenants-search-and-quiet-leaks.md`](26-tenants-search-and-quiet-leaks.md) | **Leaks through copies**: tenants, connections, jobs, search, logs, analytics, enumeration | Volkswagen, Meta, 23andMe, WhatsApp |
| [`27-abuse-and-exhaustion.md`](27-abuse-and-exhaustion.md) | **Permitted requests that hurt**: slow patterns, bombs, SMS and AI bills, business logic, bots, limits | Cloudflare, Rapid Reset, Stack Overflow |
| [`28-edges-browser-frameworks-and-cdn.md`](28-edges-browser-frameworks-and-cdn.md) | **Blurred lines**: server functions, prebuilt pages, mutation XSS, CDN origin, extensions, headers, defaults | React, webpack, Cyberhaven |
| [`COVERAGE.md`](COVERAGE.md) | **345 topics, and where each is treated** | Look up a topic or review a feature |
| [`INCIDENTS.md`](INCIDENTS.md) | Every incident in one table: chain, missing link, lesson | |
| [`LABS.md`](LABS.md) | Hands-on tasks and runnable code | |

---

## 4. How to read the facts

Incident reports disagree and get corrected. Chapters 13 to 28 are case files of recent events, some still under investigation, and rest partly on press and search summaries of the linked reports. Where accounts differ, or a figure is a claim by one party, the text says so. Attribution to countries or groups is that of the cited source. Version numbers and vendor defaults change, so check the linked advisory before acting on one.
Facts are as of December 2026.
