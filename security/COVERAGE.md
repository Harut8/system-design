# Security — Coverage Map

This page answers one question: **"Is my topic in here, and where?"** It lists 345 topics around web applications and APIs, sorted into 20 groups, and links each to the section that treats it.

Use it in two ways:

- **To look something up.** Search the page for a word.
- **As a review list.** Take the group that fits your feature (files, webhooks, GraphQL) and ask for each line: *does this exist with us, and what stops it?*

**How honest is the map?** 327 topics are treated in a section: the mechanism and a way to prevent it, sometimes in a paragraph or a table row rather than at length. 15 are only mentioned in passing, and are marked so. 3 aren't covered. A link doesn't mean there's a public incident for the topic. For those, see the [incident index](INCIDENTS.md).

**References.** `API1`–`API10` is the [OWASP API Security Top 10 (2023)](https://owasp.org/API-Security/editions/2023/en/0x11-t10/), `A01`–`A10` the [OWASP Top 10 (2025)](https://owasp.org/Top10/2025/), and CWE numbers are from [MITRE](https://cwe.mitre.org/). They were assigned by us per group, as a starting point for your own mapping. To practise, use the [PortSwigger Academy](https://portswigger.net/web-security); to go deeper on prevention, the [OWASP cheat sheets](https://cheatsheetseries.owasp.org/).

## API authorization and access control

Reference: API1, API3, API5; CWE-639, 862, 863, 915

| # | Topic | Where |
|---|---|---|
| 1 | Broken Object-Level Authorization (BOLA) | [04 §3](04-access-control-logic-and-races.md#3-object-level-checks-that-cant-be-forgotten), [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 2 | Broken Function-Level Authorization (BFLA) | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 3 | Broken Object Property-Level Authorization (BOPLA) | [23 §5](23-injection.md#5-too-many-fields-mass-assignment-and-prototype-pollution) |
| 4 | Cross-tenant data access | [26 §2](26-tenants-search-and-quiet-leaks.md#2-one-building-many-tenants), [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 5 | Horizontal privilege escalation | [04 §3](04-access-control-logic-and-races.md#3-object-level-checks-that-cant-be-forgotten) |
| 6 | Vertical privilege escalation | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 7 | Nested resource authorization failures | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 8 | Parent-child resource authorization inconsistencies | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 9 | Authorization bypass through alternative API endpoints | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 10 | Authorization bypass through HTTP methods | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 11 | Missing authorization on bulk operations | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 12 | GraphQL resolver authorization failures | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 13 | Authorization inconsistencies between REST and GraphQL | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 14 | Search endpoint authorization leakage | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 15 | Export endpoint authorization failures | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances), [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 16 | Attachment and document authorization failures | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |
| 17 | Unauthorized access through predictable resource identifiers | [04 §2](04-access-control-logic-and-races.md#2-case-studies-first-american-and-optus), [24 §12](24-apis-graphql-and-live-connections.md#12-anti-patterns) |
| 18 | Stale authorization after ownership transfer | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 19 | Authorization cache invalidation failures | [19 §4](19-code-that-looks-secure.md#4-caching), [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 20 | Race conditions in permission checks | [04 §5](04-access-control-logic-and-races.md#5-races-the-check-was-true-a-millisecond-ago) |

## API design and protocol vulnerabilities

Reference: API8, API9; CWE-235, 436, 209

| # | Topic | Where |
|---|---|---|
| 21 | Mass assignment vulnerabilities | [23 §5](23-injection.md#5-too-many-fields-mass-assignment-and-prototype-pollution) |
| 22 | Excessive data exposure | [23 §5](23-injection.md#5-too-many-fields-mass-assignment-and-prototype-pollution) |
| 23 | Improper API response filtering | [23 §5](23-injection.md#5-too-many-fields-mass-assignment-and-prototype-pollution), [26 §11](26-tenants-search-and-quiet-leaks.md#11-check-your-own-app) |
| 24 | Undocumented API endpoint exposure | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 25 | Shadow API discovery and exploitation | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 26 | Deprecated API version exploitation | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 27 | API version authorization inconsistencies | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 28 | HTTP method override vulnerabilities | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 29 | Content-Type confusion | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 30 | Request parameter pollution | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 31 | Duplicate JSON key interpretation | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 32 | JSON parser differential vulnerabilities | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 33 | XML parser differential vulnerabilities | [08 §7](08-passkeys-otp-and-login-flows.md#7-enterprise-sso-signatures-and-parsers) |
| 34 | API schema validation bypass | [23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected), [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 35 | OpenAPI specification drift | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 36 | Inconsistent validation between API gateway and backend | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests), [03 §4](03-http-parsers-and-caches.md#4-what-is-the-path-rules-enforced-in-the-wrong-place) |
| 37 | Inconsistent normalization of request paths | [03 §4](03-http-parsers-and-caches.md#4-what-is-the-path-rules-enforced-in-the-wrong-place) |
| 38 | Header trust and forwarding inconsistencies | [22 §5](22-api-keys-internal-secrets-and-webhooks.md#5-internal-keys-part-2-it-says-its-internal), [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it) |
| 39 | API gateway authentication versus backend authorization gaps | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests), [22 §5](22-api-keys-internal-secrets-and-webhooks.md#5-internal-keys-part-2-it-says-its-internal) |
| 40 | Improper error handling and information disclosure | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests), [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |

## Injection vulnerabilities

Reference: A05; CWE-89, 78, 94, 117, 611, 943, 1236, 1336

| # | Topic | Where |
|---|---|---|
| 41 | Classic SQL injection | [23 §2](23-injection.md#2-sql-what-a-placeholder-cant-hold) |
| 42 | Blind SQL injection | [23 §2](23-injection.md#2-sql-what-a-placeholder-cant-hold), [23 §3](23-injection.md#3-orms-the-caller-picks-the-column) |
| 43 | Second-order SQL injection | [23 §2](23-injection.md#2-sql-what-a-placeholder-cant-hold) |
| 44 | ORM query injection | [23 §3](23-injection.md#3-orms-the-caller-picks-the-column) |
| 45 | NoSQL injection | [23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected) |
| 46 | MongoDB operator injection | [23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected) |
| 47 | LDAP injection | **Not covered.** Escape with the library's function, as for SQL values in [23 §2](23-injection.md#2-sql-what-a-placeholder-cant-hold) |
| 48 | XPath injection | **Not covered.** Use variables in the XPath library |
| 49 | XML External Entity (XXE) vulnerabilities | [23 §7](23-injection.md#7-xml-that-opens-files) |
| 50 | Server-side template injection (SSTI) | [23 §6](23-injection.md#6-templates-and-expressions) |
| 51 | Expression Language injection | [23 §6](23-injection.md#6-templates-and-expressions) |
| 52 | Operating-system command injection | [23 §8](23-injection.md#8-spreadsheets-logs-headers-and-commands), [21 §8](21-mcp-security.md#8-limits-that-werent-folders-and-read-only) |
| 53 | Stored procedure injection | *In passing:* [23 §2](23-injection.md#2-sql-what-a-placeholder-cant-hold) |
| 54 | GraphQL query injection | [23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected), [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 55 | Header injection | [23 §8](23-injection.md#8-spreadsheets-logs-headers-and-commands) |
| 56 | CRLF injection | [23 §8](23-injection.md#8-spreadsheets-logs-headers-and-commands), [17 §4](17-lessons-from-researchers-and-bug-bounties.md#4-every-request-is-several-steps) |
| 57 | Log injection | [23 §8](23-injection.md#8-spreadsheets-logs-headers-and-commands) |
| 58 | CSV/formula injection | [23 §8](23-injection.md#8-spreadsheets-logs-headers-and-commands) |
| 59 | ORM filter and sort parameter injection | [23 §2](23-injection.md#2-sql-what-a-placeholder-cant-hold), [23 §3](23-injection.md#3-orms-the-caller-picks-the-column) |
| 60 | Injection through deserialization and object reconstruction | [05 §2](05-code-execution-and-what-it-leaves-behind.md#2-case-study-react2shell-2025) |

## Browser-side and frontend security

Reference: CWE-79, 352, 601, 942, 1021, 1321

| # | Topic | Where |
|---|---|---|
| 61 | Stored Cross-Site Scripting (XSS) | [02 §2](02-browser-chains-to-account-takeover.md#2-chain-a-script-on-the-page-to-permanent-takeover) |
| 62 | Reflected XSS | *In passing:* [02 §2](02-browser-chains-to-account-takeover.md#2-chain-a-script-on-the-page-to-permanent-takeover) |
| 63 | DOM-based XSS | *In passing:* [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api), [02 §2](02-browser-chains-to-account-takeover.md#2-chain-a-script-on-the-page-to-permanent-takeover) |
| 64 | Mutation XSS | [28 §3](28-edges-browser-frameworks-and-cdn.md#3-html-that-changes-after-cleaning) |
| 65 | Cross-Site Request Forgery (CSRF) | [02 §6](02-browser-chains-to-account-takeover.md#6-chain-e-two-harmless-bugs-self-xss-and-login-csrf), [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 66 | Cross-Site WebSocket Hijacking | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 67 | Clickjacking | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates), [02 §8](02-browser-chains-to-account-takeover.md#8-breaking-the-chains) |
| 68 | CORS misconfiguration | [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api) |
| 69 | Origin validation bypass | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams), [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api) |
| 70 | postMessage origin validation failures | [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api) |
| 71 | DOM clobbering | [28 §3](28-edges-browser-frameworks-and-cdn.md#3-html-that-changes-after-cleaning) |
| 72 | Prototype pollution | [23 §5](23-injection.md#5-too-many-fields-mass-assignment-and-prototype-pollution) |
| 73 | Client-side template injection | [28 §3](28-edges-browser-frameworks-and-cdn.md#3-html-that-changes-after-cleaning) |
| 74 | Open redirect vulnerabilities | [02 §4](02-browser-chains-to-account-takeover.md#4-chain-c-open-redirect-plus-loose-oauth) |
| 75 | URL parsing discrepancies | [01 §5](01-ssrf-to-cloud-account-takeover.md#5-why-url-validation-keeps-failing), [03 §4](03-http-parsers-and-caches.md#4-what-is-the-path-rules-enforced-in-the-wrong-place) |
| 76 | Client-side path traversal | [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api) |
| 77 | JavaScript dependency compromise | [06 §4](06-ci-cd-and-package-supply-chain.md#4-case-study-tanstack-may-2026), [02 §7](02-browser-chains-to-account-takeover.md#7-third-party-scripts) |
| 78 | Subresource Integrity failures | [02 §7](02-browser-chains-to-account-takeover.md#7-third-party-scripts) |
| 79 | Content Security Policy bypass and misconfiguration | [02 §8](02-browser-chains-to-account-takeover.md#8-breaking-the-chains), [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 80 | Trusted Types enforcement gaps | [28 §3](28-edges-browser-frameworks-and-cdn.md#3-html-that-changes-after-cleaning) |

## Server-side request and network-boundary vulnerabilities

Reference: API7; CWE-918, 444, 113

| # | Topic | Where |
|---|---|---|
| 81 | Server-Side Request Forgery (SSRF) | [01 §1](01-ssrf-to-cloud-account-takeover.md#1-where-ssrf-hides) |
| 82 | Blind SSRF | [01 §1](01-ssrf-to-cloud-account-takeover.md#1-where-ssrf-hides) |
| 83 | SSRF through PDF generation | [25 §4](25-files-and-documents.md#4-making-pdfs-a-browser-inside-your-network) |
| 84 | SSRF through image processing | [25 §2](25-files-and-documents.md#2-parsers-gitlab-flickr-and-a-pdf) |
| 85 | SSRF through URL preview services | [25 §4](25-files-and-documents.md#4-making-pdfs-a-browser-inside-your-network), [18 §4](18-what-the-public-archives-show.md#4-shapes-that-repeat-second-factor-invitations-fetchers-webhooks) |
| 86 | SSRF through webhook configuration | [22 §8](22-api-keys-internal-secrets-and-webhooks.md#8-sending-webhooks-youre-the-target-too) |
| 87 | SSRF through document import functionality | [25 §2](25-files-and-documents.md#2-parsers-gitlab-flickr-and-a-pdf), [25 §4](25-files-and-documents.md#4-making-pdfs-a-browser-inside-your-network) |
| 88 | DNS rebinding | [01 §5](01-ssrf-to-cloud-account-takeover.md#5-why-url-validation-keeps-failing), [22 §8](22-api-keys-internal-secrets-and-webhooks.md#8-sending-webhooks-youre-the-target-too) |
| 89 | DNS pinning and resolution inconsistencies | [01 §6](01-ssrf-to-cloud-account-takeover.md#6-code-a-fetcher-that-checks-what-it-connects-to) |
| 90 | IPv4/IPv6 validation inconsistencies | [01 §5](01-ssrf-to-cloud-account-takeover.md#5-why-url-validation-keeps-failing) |
| 91 | URL parser differential vulnerabilities | [01 §5](01-ssrf-to-cloud-account-takeover.md#5-why-url-validation-keeps-failing), [03 §4](03-http-parsers-and-caches.md#4-what-is-the-path-rules-enforced-in-the-wrong-place) |
| 92 | Redirect-based SSRF | [01 §5](01-ssrf-to-cloud-account-takeover.md#5-why-url-validation-keeps-failing) |
| 93 | Internal service exposure through application proxies | [07 §6](07-container-to-cluster-to-cloud.md#6-exit-four-the-network), [22 §5](22-api-keys-internal-secrets-and-webhooks.md#5-internal-keys-part-2-it-says-its-internal) |
| 94 | Host header injection | [02 §5](02-browser-chains-to-account-takeover.md#5-chain-d-password-reset-and-the-host-header) |
| 95 | Password reset poisoning through Host headers | [02 §5](02-browser-chains-to-account-takeover.md#5-chain-d-password-reset-and-the-host-header) |
| 96 | Reverse proxy trust-boundary failures | [03 §4](03-http-parsers-and-caches.md#4-what-is-the-path-rules-enforced-in-the-wrong-place), [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it) |
| 97 | HTTP request smuggling | [03 §2](03-http-parsers-and-caches.md#2-where-does-the-request-end-smuggling) |
| 98 | HTTP response splitting | [23 §8](23-injection.md#8-spreadsheets-logs-headers-and-commands), [17 §4](17-lessons-from-researchers-and-bug-bounties.md#4-every-request-is-several-steps) |
| 99 | HTTP/2 request splitting and desynchronization | [03 §3](03-http-parsers-and-caches.md#3-why-the-modern-stack-still-has-it) |
| 100 | HTTP/2 downgrade-related vulnerabilities | [03 §3](03-http-parsers-and-caches.md#3-why-the-modern-stack-still-has-it) |

## Caching, CDN and edge security

Reference: CWE-444, 524, 525

| # | Topic | Where |
|---|---|---|
| 101 | Web cache poisoning | [03 §6](03-http-parsers-and-caches.md#6-is-this-the-same-request-cache-poisoning) |
| 102 | Web cache deception | [03 §7](03-http-parsers-and-caches.md#7-is-this-static-cache-deception) |
| 103 | Cache key normalization vulnerabilities | [03 §6](03-http-parsers-and-caches.md#6-is-this-the-same-request-cache-poisoning), [03 §7](03-http-parsers-and-caches.md#7-is-this-static-cache-deception) |
| 104 | Cache key collision vulnerabilities | [19 §4](19-code-that-looks-secure.md#4-caching), [15 §6](15-kernel-runtimes-and-libraries.md#6-two-things-one-cache-key-liquid-network-and-litellm) |
| 105 | Unkeyed request-header cache poisoning | [03 §6](03-http-parsers-and-caches.md#6-is-this-the-same-request-cache-poisoning) |
| 106 | Host-header-based cache poisoning | [03 §6](03-http-parsers-and-caches.md#6-is-this-the-same-request-cache-poisoning) |
| 107 | CDN origin bypass | [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it) |
| 108 | CDN access-control inconsistencies | [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it), [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |
| 109 | Authenticated response caching | [19 §4](19-code-that-looks-secure.md#4-caching), [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance) |
| 110 | Cross-user cache contamination | [16 §1](16-concurrency-configuration-and-change.md#1-when-customers-see-each-other-lloyds-and-chatgpt), [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 111 | Cache invalidation race conditions | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 112 | Stale authorization decisions in distributed caches | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking), [19 §4](19-code-that-looks-secure.md#4-caching) |
| 113 | Negative caching vulnerabilities | [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance) |
| 114 | Cache poisoning through query parameters | [03 §6](03-http-parsers-and-caches.md#6-is-this-the-same-request-cache-poisoning) |
| 115 | Cache poisoning through content negotiation | [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it) |
| 116 | Edge-to-origin request interpretation differences | [03 §2](03-http-parsers-and-caches.md#2-where-does-the-request-end-smuggling), [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it) |
| 117 | Accidental caching of API credentials | [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance), [19 §4](19-code-that-looks-secure.md#4-caching) |
| 118 | Incorrect Vary header behavior | [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it), [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api) |
| 119 | Cache-control policy failures on sensitive responses | [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance), [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 120 | CDN configuration changes exposing private content | [19 §4](19-code-that-looks-secure.md#4-caching) |

## File upload, download and document processing

Reference: CWE-22, 434, 409, 611

| # | Topic | Where |
|---|---|---|
| 121 | Unrestricted file upload | [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 122 | MIME type spoofing | [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 123 | File extension validation bypass | [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 124 | Polyglot file vulnerabilities | [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 125 | Path traversal in upload destinations | [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 126 | Path traversal in download endpoints | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |
| 127 | Insecure temporary file handling | *In passing:* [25 §7](25-files-and-documents.md#7-design-the-quarantine-room) |
| 128 | Archive extraction vulnerabilities (Zip Slip) | [25 §3](25-files-and-documents.md#3-archives-names-that-climb-files-that-grow) |
| 129 | Decompression bombs | [25 §3](25-files-and-documents.md#3-archives-names-that-climb-files-that-grow) |
| 130 | Image parser vulnerabilities | [25 §2](25-files-and-documents.md#2-parsers-gitlab-flickr-and-a-pdf) |
| 131 | PDF parser vulnerabilities | [25 §2](25-files-and-documents.md#2-parsers-gitlab-flickr-and-a-pdf), [23 §7](23-injection.md#7-xml-that-opens-files) |
| 132 | Office document processing vulnerabilities | [23 §7](23-injection.md#7-xml-that-opens-files), [25 §3](25-files-and-documents.md#3-archives-names-that-climb-files-that-grow) |
| 133 | Antivirus and sandbox scanning bypass | [25 §7](25-files-and-documents.md#7-design-the-quarantine-room) |
| 134 | Malware scanning time-of-check/time-of-use gaps | [25 §7](25-files-and-documents.md#7-design-the-quarantine-room) |
| 135 | Publicly accessible object-storage uploads | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |
| 136 | Predictable download URLs | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |
| 137 | Insecure direct file download | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |
| 138 | File overwrite vulnerabilities | [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 139 | Metadata leakage through uploaded documents | [25 §6](25-files-and-documents.md#6-whats-still-in-the-file-metadata-and-hidden-text) |
| 140 | Content-disposition and MIME sniffing vulnerabilities | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file) |

## Business logic and application workflow abuse

Reference: API6; CWE-840, 841, 362

| # | Topic | Where |
|---|---|---|
| 141 | Coupon and discount abuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong), [04 §6](04-access-control-logic-and-races.md#6-code-a-single-use-coupon-used-twenty-times) |
| 142 | Referral program abuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong), [27 §10](27-abuse-and-exhaustion.md#10-detecting-it) |
| 143 | Free-trial and subscription abuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 144 | Price manipulation | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 145 | Negative quantity and negative amount vulnerabilities | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 146 | Cart manipulation | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 147 | Inventory reservation abuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 148 | Ticket and seat reservation race conditions | *In passing:* [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 149 | Payment state manipulation | [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid), [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 150 | Refund workflow abuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 151 | Duplicate transaction processing | [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid), [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 152 | Double-spending through application workflows | [04 §5](04-access-control-logic-and-races.md#5-races-the-check-was-true-a-millisecond-ago), [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 153 | Idempotency key misuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 154 | Order state transition bypass | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong), [04 §7](04-access-control-logic-and-races.md#7-workflow-bugs) |
| 155 | Approval workflow bypass | [13 §6](13-money-banks-payments-and-crypto.md#6-wrong-approvals-kelpdao-drift-binance), [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 156 | Multi-step transaction validation bypass | [04 §7](04-access-control-logic-and-races.md#7-workflow-bugs), [17 §4](17-lessons-from-researchers-and-bug-bounties.md#4-every-request-is-several-steps) |
| 157 | Account balance inconsistencies | [13 §5](13-money-banks-payments-and-crypto.md#5-wrong-sums-revolut-bithumb-balancer), [27 §10](27-abuse-and-exhaustion.md#10-detecting-it) |
| 158 | Loyalty points manipulation | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 159 | Gift card abuse | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 160 | Rate and quota manipulation through business workflows | [27 §8](27-abuse-and-exhaustion.md#8-limits-that-work) |

## GraphQL security

Reference: API1, API3, API4; CWE-770, 862

| # | Topic | Where |
|---|---|---|
| 161 | GraphQL introspection exposure | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 162 | GraphQL query depth exhaustion | [24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| 163 | GraphQL query complexity exhaustion | [24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| 164 | GraphQL alias-based batching abuse | [24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| 165 | GraphQL mutation authorization failures | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 166 | GraphQL resolver-level data leakage | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 167 | GraphQL subscription authorization failures | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams), [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 168 | GraphQL persisted query inconsistencies | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field), [24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| 169 | GraphQL federation trust-boundary failures | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |
| 170 | GraphQL schema information disclosure | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field) |

## WebSocket, real-time and streaming APIs

Reference: CWE-1385, 862, 613

| # | Topic | Where |
|---|---|---|
| 171 | WebSocket authentication inconsistencies | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 172 | WebSocket authorization failures | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 173 | Cross-Site WebSocket Hijacking | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 174 | Missing origin validation | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 175 | WebSocket message validation failures | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 176 | WebSocket tenant isolation failures | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 177 | Subscription topic authorization failures | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 178 | Unauthorized event replay | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 179 | Real-time data leakage through shared channels | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 180 | Server-Sent Events (SSE) authorization failures | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |

## Webhooks and third-party integrations

Reference: API10; CWE-345, 294, 347

| # | Topic | Where |
|---|---|---|
| 181 | Webhook signature verification failures | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 182 | Webhook replay attacks | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 183 | Webhook timestamp validation failures | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 184 | Webhook secret rotation failures | [22 §9](22-api-keys-internal-secrets-and-webhooks.md#9-rotation-and-revocation-slower-than-you-think) |
| 185 | Webhook event spoofing | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run), [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid) |
| 186 | Webhook tenant confusion | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 187 | Duplicate webhook processing | [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid), [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 188 | Out-of-order webhook event processing | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 189 | Webhook endpoint authorization failures | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 190 | Third-party integration permission overreach | [24 §8](24-apis-graphql-and-live-connections.md#8-data-from-other-apis), [09 §3](09-identity-and-saas-chains.md#3-vendor-tokens-salesloft-drift-2025) |
| 191 | Unsafe consumption of third-party API responses | [24 §8](24-apis-graphql-and-live-connections.md#8-data-from-other-apis) |
| 192 | Third-party API response deserialization vulnerabilities | [24 §8](24-apis-graphql-and-live-connections.md#8-data-from-other-apis), [05 §2](05-code-execution-and-what-it-leaves-behind.md#2-case-study-react2shell-2025) |
| 193 | Vendor callback trust failures | [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid) |
| 194 | OAuth-connected application data exposure | [09 §3](09-identity-and-saas-chains.md#3-vendor-tokens-salesloft-drift-2025) |
| 195 | Integration token leakage through application logs | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |

## Denial of service and resource consumption

Reference: API4; CWE-400, 770, 1333, 409

| # | Topic | Where |
|---|---|---|
| 196 | Unrestricted API resource consumption | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 197 | Expensive database query abuse | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 198 | Regular Expression Denial of Service (ReDoS) | [27 §1](27-abuse-and-exhaustion.md#1-one-line-of-text-cloudflare-and-stack-overflow) |
| 199 | GraphQL resource exhaustion | [24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| 200 | Large JSON payload exhaustion | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 201 | XML entity expansion attacks | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 202 | Decompression bomb attacks | [25 §3](25-files-and-documents.md#3-archives-names-that-climb-files-that-grow) |
| 203 | Image-processing resource exhaustion | [25 §3](25-files-and-documents.md#3-archives-names-that-climb-files-that-grow) |
| 204 | PDF-generation resource exhaustion | [25 §4](25-files-and-documents.md#4-making-pdfs-a-browser-inside-your-network), [25 §7](25-files-and-documents.md#7-design-the-quarantine-room) |
| 205 | Pagination abuse | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 206 | Unbounded result-set retrieval | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 207 | Expensive search endpoint abuse | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 208 | Recursive API operation exhaustion | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 209 | Batch request amplification | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work), [24 §5](24-apis-graphql-and-live-connections.md#5-graphql-one-request-isnt-one-attempt) |
| 210 | Connection exhaustion through long-lived requests | [27 §3](27-abuse-and-exhaustion.md#3-holding-instead-of-flooding) |
| 211 | Slow HTTP request attacks | [27 §3](27-abuse-and-exhaustion.md#3-holding-instead-of-flooding) |
| 212 | Application-level amplification attacks | [27 §3](27-abuse-and-exhaustion.md#3-holding-instead-of-flooding) |
| 213 | Expensive password-reset and email workflows | [27 §4](27-abuse-and-exhaustion.md#4-when-the-bill-is-the-damage) |
| 214 | Resource exhaustion through asynchronous jobs | [27 §2](27-abuse-and-exhaustion.md#2-small-input-large-work) |
| 215 | Cost-amplification attacks against metered APIs | [27 §4](27-abuse-and-exhaustion.md#4-when-the-bill-is-the-damage) |

## Serialization, parsing and data integrity

Reference: A08; CWE-502, 843, 190, 1286

| # | Topic | Where |
|---|---|---|
| 216 | Insecure deserialization | [05 §2](05-code-execution-and-what-it-leaves-behind.md#2-case-study-react2shell-2025) |
| 217 | Unsafe object reconstruction | [05 §1](05-code-execution-and-what-it-leaves-behind.md#1-where-code-execution-comes-from-now) |
| 218 | Type confusion in JSON processing | [23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected) |
| 219 | Polymorphic deserialization vulnerabilities | *In passing:* [05 §1](05-code-execution-and-what-it-leaves-behind.md#1-where-code-execution-comes-from-now) |
| 220 | Serialization format confusion | *In passing:* [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 221 | Duplicate field interpretation | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests) |
| 222 | Unicode normalization inconsistencies | [19 §7](19-code-that-looks-secure.md#7-comparing-text) |
| 223 | Null-byte handling inconsistencies | *In passing:* [25 §1](25-files-and-documents.md#1-upload-from-picture-to-web-shell) |
| 224 | Numeric overflow in application validation | [27 §6](27-abuse-and-exhaustion.md#6-numbers-and-time) |
| 225 | Floating-point precision errors in financial APIs | [27 §6](27-abuse-and-exhaustion.md#6-numbers-and-time) |
| 226 | Timestamp and timezone validation errors | [27 §6](27-abuse-and-exhaustion.md#6-numbers-and-time) |
| 227 | Locale-dependent parsing vulnerabilities | [27 §6](27-abuse-and-exhaustion.md#6-numbers-and-time) |
| 228 | Encoding and character-set inconsistencies | *In passing:* [19 §7](19-code-that-looks-secure.md#7-comparing-text) |
| 229 | Canonicalization vulnerabilities | [19 §7](19-code-that-looks-secure.md#7-comparing-text), [03 §4](03-http-parsers-and-caches.md#4-what-is-the-path-rules-enforced-in-the-wrong-place) |
| 230 | Data integrity failures between frontend and backend validation | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |

## Application configuration and security boundaries

Reference: A02; CWE-489, 1188, 538, 540

| # | Topic | Where |
|---|---|---|
| 231 | Debug endpoint exposure | [26 §1](26-tenants-search-and-quiet-leaks.md#1-case-study-volkswagens-cars-2024), [26 §11](26-tenants-search-and-quiet-leaks.md#11-check-your-own-app) |
| 232 | Development environment exposure | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers), [28 §4](28-edges-browser-frameworks-and-cdn.md#4-the-cdn-and-the-door-behind-it) |
| 233 | Administrative interface exposure | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |
| 234 | Exposed API documentation and interactive consoles | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |
| 235 | Default application credentials | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers), [22 §4](22-api-keys-internal-secrets-and-webhooks.md#4-internal-keys-part-1-the-default-that-everyone-knows) |
| 236 | Insecure framework defaults | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers), [16 §4](16-concurrency-configuration-and-change.md#4-open-since-the-first-day) |
| 237 | Unintended public endpoints | [16 §4](16-concurrency-configuration-and-change.md#4-open-since-the-first-day), [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file) |
| 238 | Missing security headers | [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 239 | Incorrect HSTS configuration | [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 240 | MIME sniffing protection failures | [25 §5](25-files-and-documents.md#5-download-the-right-file-for-the-right-person-as-a-file), [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 241 | Insecure cookie security attributes | [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 242 | Insecure cross-origin isolation | [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 243 | Misconfigured browser permissions policies | [28 §7](28-edges-browser-frameworks-and-cdn.md#7-headers-a-short-list-with-reasons) |
| 244 | Insecure error pages and stack traces | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests), [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |
| 245 | Publicly exposed application source maps | [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file) |
| 246 | Exposed frontend environment variables | [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file) |
| 247 | Sensitive data in HTML comments and metadata | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |
| 248 | Accidental exposure through robots.txt and sitemap files | [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there), [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |
| 249 | Backup and configuration file exposure | [28 §8](28-edges-browser-frameworks-and-cdn.md#8-defaults-consoles-and-leftovers) |
| 250 | Application-level secrets embedded in static assets | [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file), [04 §4](04-access-control-logic-and-races.md#4-small-leaks-that-complete-the-chain) |

## Multi-tenancy and data isolation

Reference: CWE-639, 668, 488

| # | Topic | Where |
|---|---|---|
| 251 | Cross-tenant database query leakage | [26 §2](26-tenants-search-and-quiet-leaks.md#2-one-building-many-tenants) |
| 252 | Missing tenant filters in ORM queries | [26 §2](26-tenants-search-and-quiet-leaks.md#2-one-building-many-tenants) |
| 253 | Tenant context confusion | [26 §3](26-tenants-search-and-quiet-leaks.md#3-the-shared-connection) |
| 254 | Tenant identifier spoofing | [26 §2](26-tenants-search-and-quiet-leaks.md#2-one-building-many-tenants) |
| 255 | Cross-tenant cache contamination | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request), [19 §4](19-code-that-looks-secure.md#4-caching) |
| 256 | Shared file-storage isolation failures | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 257 | Cross-tenant search-index leakage | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 258 | Cross-tenant background-job execution | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 259 | Tenant isolation failures in exports | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 260 | Tenant isolation failures in analytics | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 261 | Tenant isolation failures in reporting | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 262 | Shared database connection context leakage | [26 §3](26-tenants-search-and-quiet-leaks.md#3-the-shared-connection) |
| 263 | Tenant isolation failures in GraphQL subscriptions | [24 §4](24-apis-graphql-and-live-connections.md#4-graphql-authorization-on-every-field), [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 264 | Cross-tenant notification leakage | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 265 | Tenant boundary failures in delegated administration | [26 §2](26-tenants-search-and-quiet-leaks.md#2-one-building-many-tenants) |

## Search, indexing and content systems

Reference: CWE-200, 612, 862

| # | Topic | Where |
|---|---|---|
| 266 | Search index authorization leakage | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 267 | Search result permission inconsistencies | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 268 | Faceted search metadata leakage | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 269 | Autocomplete information disclosure | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 270 | Search query injection | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking), [23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected) |
| 271 | Search filter bypass | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 272 | Index synchronization authorization failures | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 273 | Deleted document resurrection in search indexes | [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there) |
| 274 | Stale access permissions in search results | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking) |
| 275 | Content preview authorization failures | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking), [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there) |
| 276 | Draft content exposure | [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there) |
| 277 | Private page indexing | [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there) |
| 278 | Search cache cross-user leakage | [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 279 | Content moderation workflow bypass | **Not covered.** The general pattern is in [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 280 | Metadata-based information disclosure | [26 §5](26-tenants-search-and-quiet-leaks.md#5-search-an-index-doesnt-know-whos-asking), [25 §6](25-files-and-documents.md#6-whats-still-in-the-file-metadata-and-hidden-text) |

## Privacy and sensitive data exposure

Reference: CWE-359, 532, 204, 598

| # | Topic | Where |
|---|---|---|
| 281 | PII exposure through API responses | [23 §5](23-injection.md#5-too-many-fields-mass-assignment-and-prototype-pollution), [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 282 | Sensitive information in URL query parameters | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 283 | Sensitive data in browser history | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 284 | Sensitive data in referrer headers | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 285 | Sensitive data in application logs | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 286 | Sensitive data in analytics events | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 287 | Sensitive data in error tracking services | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 288 | Sensitive information in telemetry | [26 §1](26-tenants-search-and-quiet-leaks.md#1-case-study-volkswagens-cars-2024), [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 289 | Excessive retention of uploaded files | [25 §6](25-files-and-documents.md#6-whats-still-in-the-file-metadata-and-hidden-text) |
| 290 | Insecure deletion of customer data | [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there) |
| 291 | Data export authorization failures | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances), [26 §4](26-tenants-search-and-quiet-leaks.md#4-jobs-files-reports-and-other-places-without-a-request) |
| 292 | Privacy violations through bulk APIs | [24 §1](24-apis-graphql-and-live-connections.md#1-case-studies-dell-t-mobile-trello), [26 §8](26-tenants-search-and-quiet-leaks.md#8-does-this-person-have-an-account-here) |
| 293 | Account enumeration through response differences | [26 §8](26-tenants-search-and-quiet-leaks.md#8-does-this-person-have-an-account-here) |
| 294 | User existence disclosure through timing differences | [26 §8](26-tenants-search-and-quiet-leaks.md#8-does-this-person-have-an-account-here), [20 §8](20-checking-passwords.md#8-code-a-check-with-the-rules-built-in) |
| 295 | Sensitive data exposure through browser storage | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |

## Application concurrency and state management

Reference: CWE-362, 367, 841

| # | Topic | Where |
|---|---|---|
| 296 | Time-of-check/time-of-use authorization bugs | [04 §5](04-access-control-logic-and-races.md#5-races-the-check-was-true-a-millisecond-ago) |
| 297 | Race conditions in account ownership changes | *In passing:* [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 298 | Concurrent payment state transitions | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong), [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid) |
| 299 | Duplicate order creation | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong), [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid) |
| 300 | Concurrent inventory allocation | *In passing:* [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 301 | Race conditions in coupon redemption | [04 §6](04-access-control-logic-and-races.md#6-code-a-single-use-coupon-used-twenty-times) |
| 302 | Concurrent password or email change workflows | [17 §3](17-lessons-from-researchers-and-bug-bounties.md#3-reports-about-accounts) |
| 303 | Stale authorization decisions during long-running requests | [24 §6](24-apis-graphql-and-live-connections.md#6-websockets-and-event-streams) |
| 304 | Asynchronous job authorization drift | [24 §2](24-apis-graphql-and-live-connections.md#2-one-object-eleven-entrances) |
| 305 | Race conditions between deletion and data export | [26 §6](26-tenants-search-and-quiet-leaks.md#6-deleted-private-and-still-there) |
| 306 | Partial transaction completion | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |
| 307 | Inconsistent state across microservices | [27 §10](27-abuse-and-exhaustion.md#10-detecting-it) |
| 308 | Duplicate event consumption | [13 §4](13-money-banks-payments-and-crypto.md#4-webhooks-when-anyone-can-say-paid) |
| 309 | Out-of-order application events | [22 §7](22-api-keys-internal-secrets-and-webhooks.md#7-receiving-webhooks-the-check-that-didnt-run) |
| 310 | Idempotency failures across distributed workflows | [27 §5](27-abuse-and-exhaustion.md#5-business-logic-every-step-valid-the-result-wrong) |

## Specialized and emerging web application attack surfaces

Reference: CWE-501, 862, 524

| # | Topic | Where |
|---|---|---|
| 311 | Server-Side Rendering (SSR) security vulnerabilities | [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file), [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance) |
| 312 | Server Components security boundaries | [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file), [05 §2](05-code-execution-and-what-it-leaves-behind.md#2-case-study-react2shell-2025) |
| 313 | Framework middleware authorization inconsistencies | [03 §5](03-http-parsers-and-caches.md#5-case-study-the-nextjs-middleware-bypass) |
| 314 | Edge function security vulnerabilities | [28 §5](28-edges-browser-frameworks-and-cdn.md#5-edge-and-serverless-functions) |
| 315 | Serverless function invocation authorization | [28 §5](28-edges-browser-frameworks-and-cdn.md#5-edge-and-serverless-functions) |
| 316 | Build-time versus runtime environment leakage | [28 §5](28-edges-browser-frameworks-and-cdn.md#5-edge-and-serverless-functions), [28 §1](28-edges-browser-frameworks-and-cdn.md#1-server-or-browser-the-line-in-one-file) |
| 317 | Framework-specific routing bypasses | [28 §5](28-edges-browser-frameworks-and-cdn.md#5-edge-and-serverless-functions), [03 §5](03-http-parsers-and-caches.md#5-case-study-the-nextjs-middleware-bypass) |
| 318 | Static site generation data exposure | [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance) |
| 319 | Incremental Static Regeneration cache leakage | [28 §2](28-edges-browser-frameworks-and-cdn.md#2-for-one-or-for-all-pages-made-in-advance) |
| 320 | Microfrontend trust-boundary failures | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 321 | Browser extension interaction vulnerabilities | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 322 | Service Worker security vulnerabilities | [24 §7](24-apis-graphql-and-live-connections.md#7-which-website-may-talk-to-your-api), [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 323 | Service Worker cache poisoning | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 324 | WebAssembly application security boundaries | *In passing:* [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 325 | WebRTC signaling authorization failures | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 326 | WebRTC peer connection information leakage | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 327 | WebTransport authorization failures | *In passing:* [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 328 | Push notification subscription abuse | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |
| 329 | Browser storage isolation failures | [26 §7](26-tenants-search-and-quiet-leaks.md#7-what-you-send-away-yourself-logs-analytics-error-tools) |
| 330 | Third-party iframe isolation failures | [28 §6](28-edges-browser-frameworks-and-cdn.md#6-extensions-frames-workers-and-other-roommates) |

## API observability, detection and response

Reference: A09; CWE-778, 223

| # | Topic | Where |
|---|---|---|
| 331 | Missing API audit trails | [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it), [12 §4](12-breaking-the-chain.md#4-detection-for-people-without-a-security-team) |
| 332 | Incomplete authorization decision logging | [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it) |
| 333 | Detection of abnormal object enumeration | [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it), [04 §9](04-access-control-logic-and-races.md#9-detecting-it) |
| 334 | Detection of cross-tenant access attempts | [26 §10](26-tenants-search-and-quiet-leaks.md#10-detecting-it) |
| 335 | Detection of mass data extraction | [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it), [26 §10](26-tenants-search-and-quiet-leaks.md#10-detecting-it) |
| 336 | Detection of API scraping | [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it), [27 §7](27-abuse-and-exhaustion.md#7-bots) |
| 337 | Detection of credential stuffing against APIs | [08 §13](08-passkeys-otp-and-login-flows.md#13-detecting-it), [27 §7](27-abuse-and-exhaustion.md#7-bots) |
| 338 | Detection of automated business logic abuse | [27 §10](27-abuse-and-exhaustion.md#10-detecting-it) |
| 339 | Detection of abnormal GraphQL query patterns | [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it) |
| 340 | Detection of suspicious webhook activity | [22 §11](22-api-keys-internal-secrets-and-webhooks.md#11-detecting-it) |
| 341 | API inventory drift detection | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests), [24 §11](24-apis-graphql-and-live-connections.md#11-check-your-own-app) |
| 342 | Shadow API monitoring | [24 §3](24-apis-graphql-and-live-connections.md#3-old-versions-forgotten-endpoints-and-strange-requests), [24 §10](24-apis-graphql-and-live-connections.md#10-detecting-it) |
| 343 | Sensitive response data discovery | [26 §10](26-tenants-search-and-quiet-leaks.md#10-detecting-it) |
| 344 | Security event correlation across API gateways | *In passing:* [12 §4](12-breaking-the-chain.md#4-detection-for-people-without-a-security-team) |
| 345 | API abuse investigation and evidence preservation | *In passing:* [12 §6](12-breaking-the-chain.md#6-response-the-order-matters) |

---

## Beyond this list

The list is about web applications and APIs. The track also covers what surrounds them: pipelines and packages ([06](06-ci-cd-and-package-supply-chain.md)), containers ([07](07-container-to-cluster-to-cloud.md)), login ([08](08-passkeys-otp-and-login-flows.md)), identity and vendors ([09](09-identity-and-saas-chains.md)), AI agents ([10](10-ai-agents-and-developer-machines.md)), cloud ([11](11-cloud-control-plane-and-names.md)), money ([13](13-money-banks-payments-and-crypto.md)), secret stores ([14](14-password-managers-and-secret-stores.md)), kernels and libraries ([15](15-kernel-runtimes-and-libraries.md)), passwords ([20](20-checking-passwords.md)) and MCP ([21](21-mcp-security.md)).
