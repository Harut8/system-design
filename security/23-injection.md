# 23 — Injection: When Data Becomes Instructions

> **Prerequisites:** none
> **Feeds into:** [`05-code-execution-and-what-it-leaves-behind.md`](05-code-execution-and-what-it-leaves-behind.md) (what attackers do next), [`24-apis-graphql-and-live-connections.md`](24-apis-graphql-and-live-connections.md)
> **THESIS:** placeholders solved SQL injection for *values*. What remains is everything a placeholder can't hold: column names, sort order, filter keys, operators, field names, templates, file formats. **Modern injection is an outsider choosing the structure, not the value**, and it passes through frameworks that everyone believes are safe.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Case study: MOVEit, 2023](#1-case-study-moveit-2023)
2. [SQL: what a placeholder can't hold](#2-sql-what-a-placeholder-cant-hold)
3. [ORMs: the caller picks the column](#3-orms-the-caller-picks-the-column)
4. [NoSQL and search: an object where text was expected](#4-nosql-and-search-an-object-where-text-was-expected)
5. [Too many fields: mass assignment and prototype pollution](#5-too-many-fields-mass-assignment-and-prototype-pollution)
6. [Templates and expressions](#6-templates-and-expressions)
7. [XML that opens files](#7-xml-that-opens-files)
8. [Spreadsheets, logs, headers and commands](#8-spreadsheets-logs-headers-and-commands)
9. [Breaking the chain](#9-breaking-the-chain)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

You dictate a letter to an assistant: *"Dear Mr. Smith, new line, thank you."* The assistant knows "new line" is an instruction and "thank you" is text. How? By guessing. If a customer's name is "New Line Ltd.", the letter goes wrong.

**Injection is that mix-up, on purpose.** Someone supplies a name that sounds like an instruction, and the program can't tell the two apart because both travel in one sentence.

The good solution isn't to look for suspicious words. It's **a form with separate boxes**: instructions here, data there. In databases that's called a *prepared statement*, and it works.

But a form only has boxes for *values*. If customers may also decide *which box* gets filled, *how the list is sorted* or *how the form looks*, you're dictating again. So the rule for all of it: **let outsiders choose from a list that you wrote. Never let them write on the list.**

---

## 1. Case study: MOVEit, 2023

MOVEit Transfer is a product for exchanging confidential files. At the end of May 2023, an extortion group exploited a SQL injection that needed no login (CVE-2023-34362).

```
SQL injection, no login ──▶ administrator's API token from the database
   ──▶ several smaller flaws chained ──▶ code runs on the server
   ──▶ web shell ──▶ files of every customer ──▶ extortion
```

Two more injections were found in the same product in the following weeks (CVE-2023-35036, CVE-2023-36934).

What we can take from it:

- **The injection wasn't the damage.** It was the first of several links. The token in the database was the second: a *readable* administrator token. If only a hash had been stored, reading the table would have given little ([chapter 22](22-api-keys-internal-secrets-and-webhooks.md)).
- **One finding means more.** A codebase that builds SQL from text once does it elsewhere. After the first report, search for the *pattern*.
- **It's not history.** In 2026, LiteLLM's key check ([chapter 15](15-kernel-runtimes-and-libraries.md)) and the Roundcube webmail plugin `virtuser_query` (CVE-2026-48842) were attacked, both before login. Roundcube's plugin *tried* to clean the input, with text replacement and backslashes. That's the assistant guessing again.

---

## 2. SQL: what a placeholder can't hold

The runnable versions of all examples are in [`injection.py`](https://github.com/Harut8/system-design/blob/main/security/labs/injection.py).

**Sorting.** This looks harmless, and no placeholder fits there:

```python
def list_users_careless(db, sort):
    return [row[0] for row in db.execute(f"SELECT name FROM users ORDER BY {sort}")]
```

`sort` can be an expression with its own subquery. *Nothing secret is displayed*, but the **order of the list** answers a question such as "does the administrator's token start with k?". Ask often enough, and you have the token. The repair is a list of your own:

```python
SORTS = {"name": "name ASC", "-name": "name DESC", "email": "email ASC"}
```

The same goes for column names, table names, `ASC`/`DESC`, and `LIMIT` in some drivers.

**Second order.** The value was stored *correctly*, with a placeholder. Later, someone reads it from their own database, trusts it, and builds a query with it:

```python
def role_careless(db, email):
    name = db.execute("SELECT name FROM users WHERE email=?", (email,)).fetchone()[0]
    return db.execute(f"SELECT role FROM users WHERE name='{name}'").fetchone()[0]
```

```
2 role of bob, careless:   admin
```

Bob had renamed himself. Reports, exports, nightly jobs and admin tools are where this lives, and scanners rarely find it, as the cause and the effect are on different pages. **"It comes from our database" isn't a reason to trust text.**

**Other leftovers:** `LIKE` patterns where `%` comes from the user, `IN (...)` lists built by joining, stored procedures that build SQL *inside* the database, and "just this one" raw query in a report.

---

## 3. ORMs: the caller picks the column

Object-relational mappers bind values. Then this appears, because it's so short:

```python
User.objects.filter(**request.GET.dict())   # "flexible search"
```

Now the outsider chooses **which column is compared, and how**. Two consequences:

**Reading columns that are never shown.** With `startswith` on a password hash or a reset token, the *number of results* is a yes or no. Our lab does this against a search that only returns names:

```
3 token never displayed:   k7f2
```

Relations make it worse: `created_by__user__password__startswith` walks through the model to other tables. The technique is known as an **ORM leak**, and it affects any library that turns request keys into filters.

**Reaching the library itself.** In November 2025, Django fixed CVE-2025-64459: a dictionary with the internal key `_connector` reached the SQL text. All supported versions were affected, and the condition was precisely the line above. HackerOne's archive has a cousin: script execution in Elasticsearch through a *sort* parameter of a GraphQL query ([3694007](https://hackerone.com/reports/3694007)).

```python
def search(db, filters):
    if set(filters) - {"name", "name__startswith"}:
        raise ValueError("filter not allowed")
    return search_careless(db, filters)
```

Name the filters you permit, one by one. If your framework offers filter classes (`django-filter` with explicit fields), use them, and never `"__all__"`.

---

## 4. NoSQL and search: an object where text was expected

A JSON body can hold more than text. In document databases, an object can be an *operator*:

```json
{"token": {"$ne": ""}}
```

"Find the user whose token isn't empty." That's everyone who recently requested a password reset:

```
4 token is an object:      ['ann']
```

Rocket.Chat had several reports of this kind, up to code execution before login ([1130721](https://hackerone.com/reports/1130721)). One of the clearest titles in the archive is from 2026: *"Unauthenticated RCE in Taskcluster web-server via GraphQL filter argument (sift $where)"* at Mozilla ([3782701](https://hackerone.com/reports/3782701), $12,000). **A filter language with an operator that runs code, offered to strangers.**

The repair is dull and complete: *check the type at the border*.

```python
if not isinstance(body.get("token"), str) or not body["token"]:
    raise ValueError("token must be text")
```

A schema (Pydantic in strict mode, Zod, JSON Schema) does this for all fields at once. Mind query strings too: many web frameworks turn `?token[$ne]=` into an object. The same check helps against *type confusion* in general: arrays where text was expected, `"0"` against `0`, `true` for a number.

---

## 5. Too many fields: mass assignment and prototype pollution

**Mass assignment: more fields than the form had.** In 2012, a researcher added one hidden field to GitHub's form for public keys, `public_key[user_id]`, with the number of the Rails project. GitHub stored the researcher's key on the *project's* account, and a commit in the repository proved it. GitHub's own report names the cause: form parameters weren't checked.

Fourteen years later, it's the most common mistake in APIs that take JSON:

```python
def update_profile_careless(user, body):
    return {**user, **body}
```

```
5 extra field:             {'name': 'bob', 'role': 'admin'}
```

Reports range from free API access ([267781](https://hackerone.com/reports/267781), New Relic) to a membership bought with an altered plan number ([511044](https://hackerone.com/reports/511044), Zomato). The other direction is **excessive data**: `return user` sends every column, including the hash, and the frontend shows three. So **separate types for input, storage and output**. OWASP calls both halves *Broken Object Property Level Authorization*.

**Prototype pollution: fields for all objects.** In JavaScript, a careless recursive merge accepts a key named `__proto__` and writes to the *common ancestor of all objects*. Afterwards, every object in the process has the field, for instance `isAdmin`, or an option for starting programs. **Kibana (CVE-2019-7609)** went from there to code execution, and CISA lists it as exploited. In the browser it turns into script execution, as in GitLab through a diagram library ([1106238](https://hackerone.com/reports/1106238)).

Protect yourself with: schemas that reject unknown keys, `Map` or `Object.create(null)` for keys from outside, current versions of merge libraries, and in Node.js `--disable-proto=delete` as an additional lock.

---

## 6. Templates and expressions

Customers want their own email texts. So a template from the customer goes into the template engine. But an engine is a small programming language:

```python
def greet_careless(template, user):
    return template.format(user=user)
```

```
6 customer's template:     s3cret-signing-key
```

That's *plain Python*, no engine at all. `{user.__init__.__globals__[SECRET_KEY]}` walks from the user object to the module's variables. With Jinja2, Freemarker, Velocity or Twig, the same walk often ends in code execution.

- **Atlassian Confluence, CVE-2023-22527** (10.0): template injection without login. Attacks were observed within days.
- **Uber** (Jinja2, [125980](https://hackerone.com/reports/125980), $10,000), **Shopify's** Return Magic, in *email templates* ([423541](https://hackerone.com/reports/423541)), and **GitHub Enterprise**, from the admin console to root ([2332623](https://hackerone.com/reports/2332623)).

The important difference: *data in a template* is fine, that's its purpose. **Data as a template** is the bug. If customers need templates, give them a language that can only insert fields:

```python
def greet(template, user):
    return Template(template).substitute(name=user.name)
```

`string.Template`, Mustache or Liquid with a fixed list of values. A sandbox around a powerful engine is a second line, never the first: such sandboxes are escaped regularly.

---

## 7. XML that opens files

XML has a function from another time: a document can define abbreviations whose content is loaded **from a file or an address** (XML external entity, *XXE*). Whoever reads a stranger's XML with old defaults lets them read files, and call internal addresses ([chapter 01](01-ssrf-to-cloud-account-takeover.md)).

- **CosmicSting, CVE-2024-34102** (9.8) in Adobe Commerce and Magento: no login needed. Combined with a flaw in the C library, *reading files* turned into *running code*. SecurityWeek reported seven groups and **4,275 hacked shops**.
- **Apache Tika, CVE-2025-66516**, December 2025: the text extractor in countless search and AI pipelines. The XML was *inside a PDF*, in a form. Many who had updated were still open: the first advisory named the PDF module, but **the flaw sat in the core library**.

That second one is the lesson for today. *You accept no XML?* You do: DOCX, XLSX, SVG, PDF forms, SAML, RSS, and photo metadata ([836877](https://hackerone.com/reports/836877): a JPEG).

Switch off document type definitions completely, not only external entities. In Python use `defusedxml`, in Java `disallow-doctype-decl`. And do the parsing where there's nothing to fetch: no internal network, no secrets ([chapter 25](25-files-and-documents.md)).

---

## 8. Spreadsheets, logs, headers and commands

The same mistake at four quieter borders:

| Border | What happens | Rule |
|---|---|---|
| **Spreadsheet** | A name like `=…` in your CSV export is a *formula* on your support team's computer. 1Password has a report from the sharing of passwords ([3042984](https://hackerone.com/reports/3042984)) | Prefix a quote for `= + - @`, tab, line break |
| **Log** | A line break in a user name writes a *second log entry* that never happened | One event, one JSON object |
| **HTTP header, email** | A line break ends the header and starts a new one: a cookie, a `Bcc:` | Library functions that reject line breaks. Never join headers by hand |
| **Command** | `;` starts a second program, `-` turns a value into an option | List of arguments, value pattern, `--` ([chapter 21](21-mcp-security.md)) |

```
7 spreadsheet row:         bob,'=1+1,5
7 log line:                {"event": "login failed", "user": "bob\nlogin ok user=ann"}
```

Log text has readers you may not think of: the dashboard that shows it as HTML, and today the *AI assistant that summarizes it* ([chapter 10](10-ai-agents-and-developer-machines.md)). And the most expensive log line ever was one where the logging library itself interpreted text: Log4Shell, 2021.

---

## 9. Breaking the chain

| Control | Works against |
|---|---|
| Bound values everywhere, enforced by a linter | Classic and second-order SQL |
| Lists of permitted sort orders, columns, filters | §2, §3 |
| **Strict schema at each entrance**: types, no unknown fields, maximum lengths | NoSQL, mass assignment, prototype pollution, type confusion |
| Separate output types | Excessive data |
| Fields inserted into fixed templates | Template injection |
| Parsers without external access, in their own process | XXE |
| Database user with few rights: no file functions, no other schemas, no `ALTER` | Limits the damage of all of them |
| Secrets in the database hashed or encrypted elsewhere | MOVEit's second step |

If you do only one thing, do the third line. It costs a few hours per service and covers most of this chapter.

---

## 10. Detecting it

| Signal | Points to |
|---|---|
| Database syntax errors in production, above all from *one* source | Someone is trying. Normal users don't cause these |
| Many almost identical requests, one letter different | Reading a value by yes/no questions |
| Requests with unknown filter names or keys such as `__proto__`, `$ne`, `_connector` | Probing. Your schema refuses it, so count the refusals |
| Unusually slow queries from a simple page | Time-based questions |
| The database process opens a file or a connection | Second link |
| The document parser makes an outgoing request | XXE |

---

## 11. Check your own app

**SQL built from text:**

```bash
grep -rnE '(execute|query|raw|extra|text)\(\s*(f["'"'"']|["'"'"'`][^"'"'"'`]*["'"'"'`]\s*(\+|%|\.format)|`[^`]*\$\{)' --include='*.py' --include='*.ts' --include='*.js' --include='*.go' --exclude-dir=node_modules .
```

**Filters and updates straight from the request:**

```bash
grep -rnE '(filter|exclude|get|create|update|Q)\(\*\*|Object\.assign\([^,]+,\s*req\.|\.\.\.req\.(body|query)|update_attributes\(params|\.permit!' --include='*.py' --include='*.ts' --include='*.js' --include='*.rb' --exclude-dir=node_modules .
```

**Templates that come from a variable:**

```bash
grep -rnE 'render_template_string|from_string\(|Template\([a-z_]+\)|\.format\(\*\*|new Function\(|ejs\.render\(' --include='*.py' --include='*.ts' --include='*.js' --exclude-dir=node_modules .
```

Then **on staging**, by hand or as tests:

- [ ] Every list: an invented sort order is refused with 400, not 500
- [ ] Each search: a filter on a field that isn't displayed is refused
- [ ] Login, reset and token checks: send an object and a list instead of text
- [ ] Profile and settings: add `role`, `is_admin`, `tenant_id`, `balance`, `email_verified`
- [ ] Each response: compare the fields with what the page shows
- [ ] A user named `O'Brien-%_"` survives export, report, email and admin tool
- [ ] An export with a name beginning with `=` opens as text
- [ ] Upload a DOCX and an SVG: does the parser try to reach your test address?

**Fix in this order:** filters and updates straight from the request (a few lines, large effect) → strict schemas on login and reset → SQL from text → customer templates → XML parsers → exports.

---

## 12. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| Removing "bad characters" or keywords | Roundcube. There's always another spelling | Separate structure and data |
| "We use an ORM, so no injection" | Filters, sort, raw parts | §3 |
| `filter(**request.args)` | Hidden columns, CVE-2025-64459 | Named filters |
| Trusting your own database | Second order | Bind there too |
| `{...user, ...req.body}` | `role: "admin"` | Input type |
| Returning the database object | Hash and token in the response | Output type |
| Customer writes a Jinja template | Code execution | Fields only |
| The web application firewall as the repair | Buys days | Buy the days, then repair |
| Detailed database errors to the user | A guide for the attacker | An ID to the user, details to the log |

---

## 13. Interview questions

**Q1. How do you prevent SQL injection when users choose the sort column?**
Placeholders hold values, not names. Map the user's word to an expression in my own list, refuse everything else. Escaping identifiers is a second choice.

**Q2. What's an ORM leak?**
Request keys become filters, so the caller tests hidden columns, letter by letter, through the number or order of results. No SQL syntax is involved, so firewalls and SQL linters are silent. Permit filters by name.

**Q3. Why is "it's from our database" no defence?**
Data keeps the trust level of the person who wrote it. The name field was written by a customer. Storing doesn't clean it.

**Q4. Customers want to design their own emails. How?**
A language that only inserts values from a list, output escaped as HTML, remote images considered, a preview, sent from a separate domain. No general template engine, with or without a sandbox.

**Q5. You get one report of SQL injection. What next?**
Repair it, then search the pattern in the whole codebase and add a linter rule. Check logs for use since introduction. Look at what this database user could read, and rotate secrets stored there in readable form.

**Q6. Which one control would you introduce first in an old JSON API?**
Schema validation that rejects unknown fields and wrong types, first in log-only mode to see which clients send odd things, then strictly.

---

## Sources

**What this rests on:** advisories and reports read as search summaries. HackerOne reports are quoted by title from a public archive. Lab results are from our own code.

- MOVEit: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2023-34362), [Rapid7 analysis](https://www.rapid7.com/blog/post/ra-cve-2023-34362-analysis/), [Cisco Talos](https://blog.talosintelligence.com/active-exploitation-of-moveit/)
- Roundcube: [The Hacker News](https://thehackernews.com/2026/09/roundcube-pre-auth-sql-injection-flaw.html)
- Django, CVE-2025-64459: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-64459), [announcement](https://openwall.com/lists/oss-security/2025/11/05/12)
- GitHub, 2012: [company report](https://github.blog/news-insights/company-news/public-key-security-vulnerability-and-mitigation/)
- Kibana, CVE-2019-7609: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2019-7609)
- Confluence, CVE-2023-22527: [Tenable](https://www.tenable.com/blog/cve-2023-22527-atlassian-confluence-data-center-and-server-template-injection-exploited-in-the)
- CosmicSting: [Splunk](https://www.splunk.com/en_us/blog/security/cosmicsting-a-critical-xxe-vulnerability-in-adobe-commerce-and-magento.html), [SecurityWeek](https://www.securityweek.com/adobe-commerce-flaw-exploited-to-compromise-thousands-of-sites/)
- Apache Tika, CVE-2025-66516: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-66516), [announcement](https://openwall.com/lists/oss-security/2025/12/04/2)
- OWASP: [Injection Prevention](https://cheatsheetseries.owasp.org/cheatsheets/Injection_Prevention_Cheat_Sheet.html), [Mass Assignment](https://cheatsheetseries.owasp.org/cheatsheets/Mass_Assignment_Cheat_Sheet.html), [Prototype Pollution](https://cheatsheetseries.owasp.org/cheatsheets/Prototype_Pollution_Prevention_Cheat_Sheet.html), [XXE](https://cheatsheetseries.owasp.org/cheatsheets/XML_External_Entity_Prevention_Cheat_Sheet.html)
- Report titles: https://github.com/reddelexc/hackerone-reports
