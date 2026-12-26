# 26 — Tenants, Search and Quiet Leaks

> **Prerequisites:** [`04-access-control-logic-and-races.md`](04-access-control-logic-and-races.md), [`24-apis-graphql-and-live-connections.md`](24-apis-graphql-and-live-connections.md)
> **Feeds into:** [`16-concurrency-configuration-and-change.md`](16-concurrency-configuration-and-change.md), [`12-breaking-the-chain.md`](12-breaking-the-chain.md)
> **THESIS:** the main database is guarded. The leak happens in a **copy**: the search index, the cache, the export, the log, the analytics tool, the memory dump. Each copy has its own rules, its own readers and its own idea of "deleted". Count the copies before you count the locks.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Case study: Volkswagen's cars, 2024](#1-case-study-volkswagens-cars-2024)
2. [One building, many tenants](#2-one-building-many-tenants)
3. [The shared connection](#3-the-shared-connection)
4. [Jobs, files, reports and other places without a request](#4-jobs-files-reports-and-other-places-without-a-request)
5. [Search: an index doesn't know who's asking](#5-search-an-index-doesnt-know-whos-asking)
6. [Deleted, private, and still there](#6-deleted-private-and-still-there)
7. [What you send away yourself: logs, analytics, error tools](#7-what-you-send-away-yourself-logs-analytics-error-tools)
8. [Does this person have an account here?](#8-does-this-person-have-an-account-here)
9. [Breaking the chain](#9-breaking-the-chain)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

A law firm keeps its files in a locked cabinet. But the index cards with all names stand in the corridor. The copies for the hearing are in the printer tray. The waste paper goes to a company nobody has checked. And two clients share a meeting room, where the last one's notes are still on the board.

*Nobody broke the cabinet open.*

Software makes copies constantly, because copies are fast: a search index, a cache, an export, a log. Each one started as an improvement by someone who had something else in mind. This chapter walks through these copies. For each, three questions: **who may read it, does it respect whose data it is, and does it know when something was deleted?**

---

## 1. Case study: Volkswagen's cars, 2024

Volkswagen's software company Cariad collected data from electric cars, to improve batteries. The Chaos Computer Club received a tip, checked it, and reported it in November 2024. The path:

```
Internal application reachable from outside
  ──▶ debug address of the framework (Spring Boot Actuator) open
  ──▶ memory dump downloadable
  ──▶ cloud keys in readable form in memory
  ──▶ storage with movement data of about 800,000 cars, precise for about 460,000
```

- **A memory dump is a copy of everything**: keys, sessions, customers' data. Whoever may read it needs no further flaw. The archive has the same with account takeover at LY Corporation ([862589](https://hackerone.com/reports/862589), [838635](https://hackerone.com/reports/838635)).
- **The keys opened everything**, rather than what one application needed.
- **The most important mistake was made earlier.** A critic quoted in reports put it this way: *to judge a battery's safety, you don't need location data.* **Data you never collected can't leak**, and coarse data (the district rather than the parking space) is worth far less to others.

Cariad says it found no sign that anyone but the researchers had access.

---

## 2. One building, many tenants

Most products keep all customers in the same tables, with a column `tenant_id`. **One forgotten `WHERE` is a data breach.** Four levels of separation, each more expensive:

| Level | Protects against | Doesn't protect against |
|---|---|---|
| Column, filter in code | Nothing by itself | The forgotten filter |
| Column, **rule in the database** (row-level security) | The forgotten filter | §3; owner and admin accounts |
| Own schema or database per tenant | Most mistakes in queries | Wrong connection chosen |
| Own account or cluster | Nearly all | Shared control plane, support access |

Start with the second. In PostgreSQL, know its gaps: the **owner of a table isn't bound** by its rules unless you say `FORCE ROW LEVEL SECURITY`, superusers and `BYPASSRLS` never are, and *views* run with their owner's rights unless `security_invoker` is set (from version 15). So the application needs its own user, which owns nothing.

**Where does the tenant come from?** From the *session*, on the server. Not from the header `X-Tenant-ID`, not from the body, not from the subdomain alone. Someone with two companies chooses one, *and the choice is checked against membership*, on every request. The most dangerous place is **delegated administration**: agencies, resellers and support accounts that legitimately work across borders. They need an explicit switch, a visible sign, an end, and a log that the customer can see.

**Composite keys help more than they seem to**: `FOREIGN KEY (tenant_id, project_id)` makes it impossible for a task in tenant A to point to a project in tenant B.

---

## 3. The shared connection

Row-level security needs to know who's asking. The application tells the database: `SET app.tenant = 'acme'`. But connections are *reused*. From [`limits.py`](https://github.com/Harut8/system-design/blob/main/security/labs/limits.py):

```
2 next request, no tenant set: ['Acme invoice']
```

The second request forgot to set its tenant, and inherited the previous one. A pooler in transaction mode (PgBouncer) sharpens this: consecutive statements may run on different connections, and it doesn't reset them by default. We found *no confirmed public incident* with exactly this cause, though many engineers describe it. The same shape in caches and web servers did produce public ones: ChatGPT and Lloyds ([chapter 16](16-concurrency-configuration-and-change.md)).

```sql
BEGIN;
SELECT set_config('app.tenant', $1, true);   -- true: only for this transaction
SELECT ... ;
COMMIT;
```

And the rule must refuse when nothing is set. In code, a block that cleans up after errors too:

```python
@contextmanager
def as_tenant(connection, tenant):
    if not tenant:
        raise Refused("no tenant")
    connection.tenant = tenant
    try:
        yield connection
    finally:
        connection.tenant = None
```

**Everything shared has this problem**: global variables in serverless functions that stay warm, thread-local memory in a pool, a data loader that lives too long, a buffer that isn't cleared. In October 2026, Cloudflare reported that **155 answers** from an AI model on its platform contained *data from other customers' requests*. A prompt longer than the memory pool was refused internally, but the open-source engine SGLang still reported "transfer complete", so the next machine read whatever the last customer had left there. Cloudflare knew that the pool was smaller than the advertised maximum, and expected an error. Its test had returned status 200, **and nobody had looked at the content**.

---

## 4. Jobs, files, reports and other places without a request

Middleware that sets the tenant only runs for *requests*. Outside, it's missing:

- **Background jobs.** The message must contain the tenant, and the worker sets it as in §3. If it's missing, the job *fails*, and doesn't run "for everyone".
- **Files.** `exports/2026-12.csv` is overwritten by the next customer. The path begins with the tenant, and rights are checked by path *and* row.
- **Cache keys** contain tenant, *and* user or role when the answer depends on it ([chapter 19 §4](19-code-that-looks-secure.md#4-caching)). There's also a race: a slow request reads the old rights, someone removes them and clears the cache, then the slow request *writes the old ones back*. So give rights a short lifetime, or put a version number that rises with every change into the key.
- **Reports and dashboards** often run with an analyst's access to all tables. Embedded charts at New Relic allowed effects across accounts ([708589](https://hackerone.com/reports/708589)).
- **Notifications.** The email's recipient list was made before the person left. Topics are named `project-7` without a tenant.
- **AI functions.** Embeddings of all customers in one collection, filter as an option. Stripo had access across tenants in its AI area, *through a deleted project* ([3459285](https://hackerone.com/reports/3459285)).

A simple aid: **a type that can't exist without a tenant.** `TenantId` is a required parameter of each function that touches data, cache, files or queues. Then the compiler finds the forgotten place.

---

## 5. Search: an index doesn't know who's asking

The index is a second database, filled with *everything*, and often without rules of its own. Leaks come in several strengths:

| What leaks | Example |
|---|---|
| **The hit** | GitLab: private code and merge requests in the group search ([692252](https://hackerone.com/reports/692252)) |
| **The excerpt** | Title hidden, but the marked text passage is shown |
| **The number** | "0 results shown, 1 found" |
| **The categories** | Filter list "Department: *Project Falcon (3)*" |
| **The suggestion** | Autocomplete completes from others' documents. Nextcloud ([3617729](https://hackerone.com/reports/3617729)) |
| **The order or duration** | Hidden documents influence both |

The number sounds harmless:

```
3 careless: {'total': 1, 'results': []}
3 careful:  {'total': 0, 'results': []}
```

Bob may not see the document. But he may ask "layoffs", "layoffs May", "layoffs May Berlin", and *watch the counter*. So: **the permission is part of the query, not a filter on the result.** Then number, categories and suggestions are right automatically. Filtering afterwards is needed as a *second* check, because the index lags behind.

That lag is its own topic: permission removed at 9:00, index updated at 9:20. Load the hits from the main database before displaying, with a rights check, and you're correct at the cost of one query. Changes of rights should also be *first* in the queue.

**Search as a language.** If users' text goes into a query language (Lucene, Elasticsearch JSON), they can use its fields and operators: `internal_notes:*`. That's injection, see [chapter 23 §4](23-injection.md#4-nosql-and-search-an-object-where-text-was-expected). Use `simple_query_string` with named fields, and give the search user access to *one* alias with a filter.

---

## 6. Deleted, private, and still there

**Copilot and private repositories, February 2025.** The company Lasso found that code from over 20,000 GitHub repositories, *now private*, was still accessible through Microsoft Copilot. The repositories had been public for a while, the search engine Bing had stored them, and the assistant read from there. More than 16,000 organizations and over 300 keys were affected, according to Lasso.

> **"Private" works from now on, not backwards.** What was public for an hour counts as published: change the keys, and don't merely hide the page.

The same inside your own house:

- **The deleted document** is in the index, in the cache, in the CDN, in the thumbnail folder, in the export from last week, in the embeddings.
- **It comes back.** The index is rebuilt from a backup, or an old message is processed late. Keep a *deletion mark with a time*, and let it win over older events.
- **Drafts and previews.** `/preview/123` without a check, a link with a secret that never ends, an RSS feed that contains drafts.
- **Pages for search engines.** `robots.txt` is a *request* to engines, and a table of contents for everyone else. Protect with a login, use `noindex` for the rest.

Privacy law (GDPR) requires deletion *in all copies*. That needs a list: **data type → where it is → how long → who deletes it.** For backups, a common approach: they expire after a fixed time, and after a restore the list of deletions is applied again.

---

## 7. What you send away yourself: logs, analytics, error tools

**Passwords in logs.** Between 2012 and 2019, Facebook wrote passwords into internal logs in readable form. The Irish authority imposed a fine of **€91 million** in 2024. The regulator speaks of tens of millions in the EU, press reports of up to 600 million in total. According to Krebs, some 2,000 engineers made about 9 million queries on data containing them. In 2018, Twitter and GitHub reported similar mistakes. *Hashing was flawless in every case. The copy was made before it* ([chapter 20 §10](20-checking-passwords.md#10-what-a-good-hash-doesnt-solve)).

**Tracking pixels.** GoodRx (medication) and BetterHelp (therapy) sent health data to advertising networks. The US authority FTC acted in 2023: $1.5 million and $7.8 million. No attacker was involved. **The page's address alone** (`/therapy/depression`) plus an advertising ID says enough.

**Screen recordings.** In 2017, Princeton researchers found that tools for session replay sent along what people typed, including medical details and card data. Masking was incomplete.

What helps:

1. **Log from a list of permitted fields**, never whole requests, headers or objects. A type `Secret` whose text form is `***` catches the rest.
2. **Nothing sensitive in URLs.** They end up in histories, logs, the `Referer` and analytics. Tokens in links work once and briefly. Set `Referrer-Policy: strict-origin-when-cross-origin` or stricter, and none on pages with tokens.
3. **Error tools** receive local variables and request bodies. Switch that off, or filter *before* sending.
4. **No foreign scripts** on login, payment, health and account pages.
5. **In the browser:** `localStorage` survives logout, and every script reads it. Clear it on logout (`Clear-Site-Data`), and use `Cache-Control: no-store` for personal pages, or the *back* button shows them on a shared computer.
6. **Logs have readers, a purpose and an end**, like any database.

---

## 8. Does this person have an account here?

For a shop it's harmless. For a clinic, a dating site or a union, it's the secret itself.

**WhatsApp, 2025.** Researchers at the University of Vienna used the function that finds friends by phone number, and asked for *all* numbers: over 7,000 a second, without being stopped. Result: **3.5 billion accounts**, many with photo and status text. Meta has since limited it. **Twitter, 2022**: an endpoint said which account belonged to a phone number or email address. 5.4 million pseudonymous accounts were linked to real people.

**23andMe, 2023** shows the multiplication. Attackers tried passwords known from elsewhere, and got into about 14,000 accounts. Because the "DNA relatives" function shows others' data, that became **around 6.9 million people**. The British regulator imposed £2.31 million in 2025, and among other things criticized the lack of a mandatory second factor. *One account's reach is what you must limit, not only the login.*

Where existence leaks:

| Place | Better |
|---|---|
| "Email unknown" at login | One text for both. Same duration (hash anyway) |
| "We've sent a link" only when known | Always the same answer, email sent in the background |
| "Email already in use" at sign-up | "Check your inbox", and the email explains it |
| 403 for others' objects, 404 for missing ones | 404 for both |
| Friend search, invitations, "find by email" | Permission of the person sought, few new ones per day |

Honestly: complete secrecy is rarely achievable, and costs convenience. Decide per product. **Limits on mass queries are always worthwhile** ([chapter 27](27-abuse-and-exhaustion.md)).

---

## 9. Breaking the chain

| Control | Would have cut |
|---|---|
| Not collecting, or coarser, or shorter | Volkswagen, session replay |
| Debug addresses on a separate internal port | Volkswagen |
| Tenant rule in the database, per transaction | Forgotten filters, shared connections |
| Tenant as a required type for jobs, files, cache | §4 |
| Permission inside the search query | §5 |
| List of copies with owner and end | §6 |
| Log fields from a list, no foreign scripts | Facebook, GoodRx, BetterHelp |
| Mass query limits, reach per account | WhatsApp, Twitter, 23andMe |

---

## 10. Detecting it

| Signal | Points to |
|---|---|
| **Invariant broken:** a response contains an object whose tenant isn't the session's | A real leak. Check in the serializer, sample in production, alert at once |
| Planted customer: a tenant "Canary Ltd." with unique words. They appear in someone else's search, log or export | Also shows unknown copies |
| Jobs without a tenant | A forgotten place |
| Search terms that grow letter by letter from one account | Testing the counter |
| Requests for `/actuator`, `/heapdump`, `/debug`, `/.env` answered with 200 | Close immediately |
| A scan of the logs finds card numbers, tokens, emails | §7 |
| Contact lookups with a low share of hits | Enumeration |

---

## 11. Check your own app

**Debug addresses.** Everything should be 401, 403 or 404:

```bash
for p in actuator actuator/env actuator/heapdump debug/pprof/ metrics server-status phpinfo.php .env .git/config graphql swagger-ui/ openapi.json; do curl -s -o /dev/null -m 5 -w "%{http_code} $p\n" "https://staging.example.com/$p"; done
```

**Tables without protection** (PostgreSQL), including those where the owner is exempt:

```sql
SELECT relname, relrowsecurity, relforcerowsecurity
FROM pg_class JOIN pg_namespace n ON n.oid = relnamespace
WHERE relkind = 'r' AND nspname = 'public' AND NOT (relrowsecurity AND relforcerowsecurity);
```

**Tenant set for the whole session:**

```bash
grep -rnE "SET (SESSION )?app\.|set_config\([^)]*false" --include='*.py' --include='*.ts' --include='*.go' --include='*.sql' .
```

**Sensitive names in log calls:**

```bash
grep -rnEi '(log(ger)?|console)\.(debug|info|warn(ing)?|error|log)\(.*(password|token|secret|authorization|req\.body|headers)' --include='*.py' --include='*.ts' --include='*.js' --exclude-dir=node_modules .
```

- [ ] A test that runs *every* list endpoint as tenant B and looks for a unique word of tenant A
- [ ] A test in which the first request sets tenant A and the second sets none, on *one* connection
- [ ] Search by someone without rights: number, categories, suggestions, excerpt
- [ ] Remove a right, search immediately
- [ ] Delete a document. After an hour: index, cache, CDN, thumbnail, export, embeddings
- [ ] Log in with canary data, then search for it in logs, analytics and the error tool
- [ ] Open the network view on sensitive pages: who receives requests?
- [ ] After logout: back button, `localStorage`

**Fix in this order:** open debug addresses → passwords and tokens in logs → database rules for the tables with the most sensitive data → jobs and exports → search → enumeration.

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| `tenant_id` from the header | Anyone chooses | From the session, membership checked |
| Application connects as table owner | Rules don't apply | Own user, `FORCE` |
| `SET` without `LOCAL` | The next one inherits | Per transaction |
| Filtering search results afterwards *only* | Counter and categories leak | In the query |
| `robots.txt` as protection | A signpost | Login |
| "It was public for only a minute" | Copied | Change keys |
| Logging the whole request "for now" | Seven years | List of fields |
| Collect everything, decide later | Volkswagen | Purpose first |
| Tests with one tenant | Everything looks right | Always two |

---

## 13. Interview questions

**Q1. How do you separate tenants in a shared database?**
Tenant from the session, set per transaction, row-level security with `FORCE`, a user that owns nothing, refusal when unset. Composite foreign keys. Tests with two tenants on one connection. Large or sensitive customers get their own database.

**Q2. Why isn't it enough to filter search results by permission?**
Number, categories, suggestions, page count and time were calculated before. Put rights into the query, then check again when loading, because the index lags.

**Q3. A repository with keys was public for ten minutes. What do you do?**
Revoke the keys first, they've been read by bots. Then private. Check use of the keys. Removing from history is cosmetics, copies exist.

**Q4. How do you delete a user completely?**
Only with a map of all copies. One event "deleted" with a time, each system confirms, a job checks afterwards. The deletion mark beats late events. Backups expire, and restores repeat the deletions.

**Q5. A bug showed customer A data from customer B. First steps?**
Stop it: switch off the function or cache. Preserve logs. Determine who saw whose data, from responses rather than from requests. Inform, with legal deadlines in view (72 hours to the authority under GDPR when there's a risk). Then the invariant as an automatic check.

---

## Sources

**What this rests on:** press, regulators' texts and advisories, read as search summaries, except Cloudflare's report, which we read in full. HackerOne reports are quoted by title. For §3 we found engineering articles, but no confirmed public incident.

- Volkswagen: [heise](https://heise.de/-10220700), [The Register](https://www.theregister.com/2025/01/06/volkswagen_ev_data_exposed/), [Wiz](https://threats.wiz.io/all-incidents/volkswagen-data-leak-through-spring-boot-actuator-misconfiguration)
- PostgreSQL, *Row Security Policies*: https://www.postgresql.org/docs/current/ddl-rowsecurity.html; pooling and RLS: [Bytebase](https://www.bytebase.com/blog/postgres-row-level-security-footguns/)
- Cloudflare Workers AI: [Cloudflare's report](https://blog.cloudflare.com/kv-cache-exposure-remediation/)
- Copilot and GitHub: [Lasso](https://www.lasso.security/resources/lasso-uncovers-sensitive-private-github-repositories-exposed-in-microsoft-copilot), [TechCrunch](https://techcrunch.com/2025/02/26/thousands-of-exposed-github-repositories-now-private-can-still-be-accessed-through-copilot)
- Facebook's passwords: [Irish authority, summary](https://dataprotection.ie/sites/default/files/uploads/2024-12/Meta-Decision-Summary-IN-19-4-1-EN.pdf), [Krebs](https://krebsonsecurity.com/2019/03/facebook-stored-hundreds-of-millions-of-user-passwords-in-plain-text-for-years/)
- Tracking pixels: [FTC](https://www.ftc.gov/policy/advocacy-research/tech-at-ftc/2023/03/lurking-beneath-surface-hidden-impacts-pixel-tracking), [Davis Wright Tremaine](https://www.dwt.com/blogs/privacy--security-law-blog/2023/03/ftc-pixel-tracking-health-goodrx-betterhelp)
- Session replay: [Princeton](https://blog.citp.princeton.edu/2017/11/15/no-boundaries-exfiltration-of-personal-data-by-session-replay-scripts)
- WhatsApp: [University of Vienna](https://www.univie.ac.at/en/news/detail/forscherinnen-entdecken-grosse-sicherheitsluecke-in-whatsapp), [paper](https://arxiv.org/abs/2511.20252). Twitter: [Schneier](https://www.schneier.com/blog/archives/2022/08/twitter-exposes-personal-information-for-5-4-million-accounts.html)
- 23andMe: [ICO](https://ico.org.uk/about-the-ico/media-centre/news-and-blogs/2025/06/23andme-fined-for-failing-to-protect-uk-users-genetic-data), [Lewis Silkin](https://www.lewissilkin.com/insights/2025/07/05/ico-fines-23andme-2-3-million-key-takeaways-on-security-measures-and-data-brea-102krc5)
- OWASP: [Multi-Tenant](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html), [Logging](https://cheatsheetseries.owasp.org/cheatsheets/Logging_Cheat_Sheet.html)
- Report titles: https://github.com/reddelexc/hackerone-reports
