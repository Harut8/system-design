# 18 — What the Public Archives Show

> **Prerequisites:** [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md). Any other chapter helps
> **Feeds into:** [`12-breaking-the-chain.md`](12-breaking-the-chain.md) (what to do first)
> **THESIS:** volunteers have collected hundreds of real breaches and thousands of bug reports in public repositories. Counted together, they correct our intuition: **most cloud breaches begin with a valid key and not with a clever exploit**, and
> access mistakes grow while classic web bugs shrink. This chapter counts, shows the repeating shapes, and tells you which archive answers which question.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [102 cloud breaches, sorted by cause](#1-102-cloud-breaches-sorted-by-cause)
2. [What happened after the first step](#2-what-happened-after-the-first-step)
3. [15,000 bug reports, sorted by kind](#3-15000-bug-reports-sorted-by-kind)
4. [Shapes that repeat: second factor, invitations, fetchers, webhooks](#4-shapes-that-repeat-second-factor-invitations-fetchers-webhooks)
5. [A framework audit, read for its lessons](#5-a-framework-audit-read-for-its-lessons)
6. [Which archive answers which question](#6-which-archive-answers-which-question)
7. [Breaking the chain](#7-breaking-the-chain)
8. [Detecting it](#8-detecting-it)
9. [Check your own app](#9-check-your-own-app)
10. [Anti-patterns](#10-anti-patterns)
11. [Interview questions](#11-interview-questions)
12. [Sources](#sources)

---

## Start here — the whole chapter in plain words

After a flight accident, investigators write a report, and all airlines read it. Software has no such authority. But volunteers do something similar: they collect public breach notices, bug reports and audits in open lists.

One story teaches you *how* something can happen. A hundred stories teach you *what usually* happens. This matters, because the memorable stories are rarely the common ones. We remember the brilliant attack, while the typical case is a key in a public file.

So this chapter counts. Then it looks at the shapes that appear again and again, and turns them into tests you can run.

---

## 1. 102 cloud breaches, sorted by cause

The repository [aws-customer-security-incidents](https://github.com/ramimac/aws-customer-security-incidents) lists publicly disclosed incidents of AWS customers, with their root cause. We took the main table on December 26, 2026, and sorted its 102 entries into groups:

| First cause | Entries | Examples |
|---|---|---|
| **A key lying where it can be read**: code, repository, app, website, chat, CI | 26 (25%) | Uber 2014 and 2016, Drizly, Football Australia, Pearson, Beacon 2026 |
| **A stolen or reused login or key** by phishing, malware or an unknown way | 22 (22%) | Code Spaces, Timehop, BitoPro, Porter 2026 |
| **A hole in software, or a service open by mistake** | 14 (14%) | Capital One, Tesla, LexisNexis 2026 |
| **A former employee or contractor** | 10 (10%) | Cisco 2020, Illuminate Education, KiranaPro 2025 |
| **A supplier or the build pipeline** | 8 (8%) | npm 2022, European Commission 2026 (Trivy) |
| **Storage that everyone could write to** | 3 (3%) | Twilio 2020, LA Times |
| Something else | 4 (4%) | A hijacked domain (Kodex) |
| Not known or not published | 15 (15%) | |

**57% start with somebody using valid access**: a found key, a stolen login, or an account that should have been closed. For these, no patch and no web firewall helps. Holes in software cause about one in seven.

**Read these numbers with care:**

- The groups are our own judgment. Many cases fit two of them.
- The list excludes databases and storage that were simply open to read, because others collect those.
- Only published cases appear, and only from AWS customers. A company that never noticed isn't in any list.
- 15% published no cause. That's a finding too: whoever has no logs can't write a cause ([chapter 12](12-breaking-the-chain.md)).

Even if a third of our decisions were different, the order at the top would hold: access first, holes later.

---

## 2. What happened after the first step

The second column of that catalog, *escalation*, is the more useful one. The same few moves return:

| Move | Entries | What would have stopped it |
|---|---|---|
| **Create a new user or key** to stay | Code Spaces 2014, BrowserStack 2014, Sendtech 2021, and many vendor reports up to 2026 | An organization-wide rule against new IAM users, and an alarm for `CreateAccessKey` |
| **Read the machine's role** from the metadata service | Capital One 2019, Hugging Face 2026 | IMDSv2, a hop limit, a small role ([chapter 01](01-ssrf-to-cloud-account-takeover.md)) |
| **From the repository to the cloud** | npm 2022, Pearson 2025, Kiln 2025 | No long-lived keys in code or CI |
| **Copy a snapshot or backup** into another account | DNC 2016, Beacon 2026 (backups) | Rules on sharing, and separate accounts for backups |
| **Use AI models** at your expense | Zeabur 2026 (attempted), several vendor reports | Block model services where you don't use them. Budget alarms |

Three cases from 2026 that deserve ten minutes of your team's time:

**Beacon (July 2026).** An AWS key was in the **public JavaScript** of the build. With it, the attackers copied the entire customer database from backups. The chain has two links: a key reached the browser, and this key could read backups. For the first, know how your bundler decides what is public (§9).

**Zeabur (October 2026).** A *private* configuration repository contained cloud keys and cluster administrator tokens in clear text. By the company's account, access probably came from a GitHub App key that leaked in August. One key could read all storage, and one administrator token was used across nine regions. "The repository is private" is a single lock on everything.

**The poisoned customer record (reported by IONSec, October 2026).** Somebody wrote a text into a **support form**. Later, this field was handed to a GitHub Actions workflow as input, and the workflow inserted it into a shell command. The command ran with the pipeline's cloud role, whose policies then allowed administrator rights. About three terabytes left.

```mermaid
flowchart LR
    A["Text in a<br/>support form"] --> B["Workflow input"]
    B --> C["Shell command<br/>in CI"]
    C --> D["Deploy role<br/>by OIDC"]
    D --> E["Administrator"]
    E --> F["Databases<br/>exported"]
```

Each part belongs to a different team, and each team would say that its part is internal. This is [chapter 06](06-ci-cd-and-package-supply-chain.md) §2 with the entrance in the *support portal*. OIDC replaced the stored key, as recommended, and still the role was too large.

---

## 3. 15,000 bug reports, sorted by kind

The repository [hackerone-reports](https://github.com/reddelexc/hackerone-reports) keeps a table of more than 15,000 disclosed HackerOne reports, with title, program, payment and type. We ordered the 13,589 entries that have a type by report number, which roughly follows time, and cut them into three equal parts:

| Type | Oldest third | Middle | Newest third |
|---|---|---|---|
| Script injection (XSS) | 21.6% | 18.7% | 14.5% |
| Cross-site request forgery (CSRF) | 6.1% | 3.2% | 2.1% |
| **Access control, IDOR, privileges** | **5.3%** | **14.2%** | **18.1%** |
| **Business logic** | **0.8%** | **3.6%** | **4.3%** |

Frameworks escape output, and browsers send fewer cookies across sites, so the first two shrink. **The mistakes no framework can know grow**: whose object is this, and is this order of steps permitted?

The same care applies: only disclosed reports, dominated by programs that like to disclose, and the names of the types changed over time. But HackerOne's own yearly figures point the same way ([chapter 17](17-lessons-from-researchers-and-bug-bounties.md) §1).

For your planning: if your last security training was about injection, make the next one about authorization ([chapter 04](04-access-control-logic-and-races.md)).

---

## 4. Shapes that repeat: second factor, invitations, fetchers, webhooks

Sorted by subject, the titles alone read like a test plan. For four features that nearly every product has:

### Second factor

| Reported | The missing rule |
|---|---|
| [A blank code was accepted](https://hackerone.com/reports/897385) (Glassdoor) | Empty isn't equal to correct. Reject before comparing |
| [Sessions from before activation stayed valid](https://hackerone.com/reports/667739) (Grammarly) | End other sessions when the factor changes |
| [It could be switched off without the password](https://hackerone.com/reports/587910) (HackerOne) | Removing protection needs *more* proof than using it |
| [A race around the check](https://hackerone.com/reports/2598548) (HackerOne) | Verify and record in one transaction |
| [Mandatory factor avoided through an invitation](https://hackerone.com/reports/3356149) (Omise) | Enforce at the resource, not at one entrance |

The last is the general one. Count the ways into an account: password, SSO, invitation, mobile app, old API, support. **The second factor is as strong as the entrance that forgot it.**

### Invitations

Reports describe pending invitations that [stay valid after the inviter was removed](https://hackerone.com/reports/3303136), partner invitations [accepted without a verified email](https://hackerone.com/reports/2885269), and tokens with [too little randomness](https://hackerone.com/reports/2197801).

An invitation is a **password that you send by email**. It needs an expiry, one use, one address, and it should end together with the rights of whoever sent it.

### Things that fetch an address for you

Of about 380 SSRF reports, the titles that name a feature mostly name these: **imports and uploads by URL, previews, screenshots and PDF creation, integrations, webhooks**. [HackerOne's own report export](https://hackerone.com/reports/2262382) was among them and paid $25,000. [Webhooks at Omise](https://hackerone.com/reports/508459) and [an endpoint at Dropbox's HelloSign](https://hackerone.com/reports/923132) reached cloud keys.

When you add a feature from this list, start with the safe fetcher from [chapter 01](01-ssrf-to-cloud-account-takeover.md) and don't write a new one. HTML-to-PDF converters are *browsers*: they fetch whatever the document names.

### Webhooks you receive

Two recent reports are about *example code and plugins*: [Shopify's Django template](https://hackerone.com/reports/3697491) lacked signature validation on one webhook, and a [WordPress payment plugin](https://hackerone.com/reports/3941626) failed open and credited a payment without tying it to the order. Copied samples carry such holes into many products. The full list of checks is in [chapter 13](13-money-banks-payments-and-crypto.md).

---

## 5. A framework audit, read for its lessons

The repository [public-pentesting-reports](https://github.com/juliocesarfort/public-pentesting-reports) holds nearly 400 reports from security companies. One is especially useful for web developers: **Ruby on Rails**, audited by X41 for OSTIF from December 2024 to March 2025, with GitLab's researchers. Fifty person-days, seven findings: one high and six low, plus six notes.

First, that's a *good* result for such a large code base, and the auditors say so. Now the findings, translated into questions for any language:

| Finding | Ask your own code |
|---|---|
| **High:** image processing could run commands if users choose the *operation*. One of two backends had an allow-list. An earlier fix blocked private methods, but the public method `send` calls anything | Do all backends have the same check? Do we block bad names, or allow good ones? |
| **Logout doesn't close WebSockets.** The generated code checked the session only when connecting | What happens to open connections, tokens and running jobs at logout? |
| **Mail encryption was optional by default**: used if offered, clear text if somebody in the middle removes the offer | Is TLS *required* for mail, database and cache? |
| **Cached objects are deserialized**: whoever can write to Redis can run code | Is the cache trusted more than it's protected? ([chapter 05](05-code-execution-and-what-it-leaves-behind.md)) |
| **Note: parameters can be lists or objects** where you expect text | Is the *type* of each input checked? |

The WebSocket finding is worth testing today, because it isn't special to Rails. Most applications check at connection time only. Log in on two tabs, end the session in one, and see whether the other still receives messages. A fix: keep the session ID with the connection, close it when the session ends, and check again every few minutes.

How to read an audit in general, including what "no critical findings" doesn't mean, is in [chapter 15](15-kernel-runtimes-and-libraries.md) §7.

---

## 6. Which archive answers which question

| Question | Archive |
|---|---|
| How do cloud customers get breached? | [ramimac/aws-customer-security-incidents](https://github.com/ramimac/aws-customer-security-incidents): root causes, plus separate lists of key leaks and SSRF cases |
| We build feature X. What was reported for it elsewhere? | [reddelexc/hackerone-reports](https://github.com/reddelexc/hackerone-reports): top lists by type and program, and `data.csv` to search |
| Was this product or library audited, and what was found? | [juliocesarfort/public-pentesting-reports](https://github.com/juliocesarfort/public-pentesting-reports): among others curl, Kubernetes, 1Password, Bitwarden, several VPNs |
| How do I build this *correctly*? | [OWASP Cheat Sheet Series](https://github.com/OWASP/CheatSheetSeries): more than 140 short guides |
| What do the yearly industry reports say? | [jacobdjwilson/awesome-annual-security-reports](https://github.com/jacobdjwilson/awesome-annual-security-reports): the PDFs without a form |
| How do systems fail without an attacker? | [danluu/post-mortems](https://github.com/danluu/post-mortems) (not evaluated for this chapter) |
| How does a specialist company review code? | [trailofbits/publications](https://github.com/trailofbits/publications) (not evaluated for this chapter) |

**From this track to the cheat sheets.** The OWASP series gained many modern topics. Read the chapter for the *why* and the sheet for the *how*:

| Chapter | OWASP cheat sheets |
|---|---|
| 01 | [SSRF prevention](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) |
| 02 | [Content Security Policy](https://cheatsheetseries.owasp.org/cheatsheets/Content_Security_Policy_Cheat_Sheet.html), [Third-party JavaScript](https://cheatsheetseries.owasp.org/cheatsheets/Third_Party_Javascript_Management_Cheat_Sheet.html) |
| 03 | [HTTP request smuggling](https://cheatsheetseries.owasp.org/cheatsheets/HTTP_Request_Smuggling_Prevention_Cheat_Sheet.html), [Web cache security](https://cheatsheetseries.owasp.org/cheatsheets/Web_Cache_Security_Cheat_Sheet.html) |
| 04 | [Authorization regression testing](https://cheatsheetseries.owasp.org/cheatsheets/Authorization_Regression_Testing_Cheat_Sheet.html), [Multi-tenant security](https://cheatsheetseries.owasp.org/cheatsheets/Multi_Tenant_Security_Cheat_Sheet.html) |
| 06 | [GitHub Actions](https://cheatsheetseries.owasp.org/cheatsheets/GitHub_Actions_Security_Cheat_Sheet.html), [Workload identity federation](https://cheatsheetseries.owasp.org/cheatsheets/Workload_Identity_Federation_Cheat_Sheet.html) |
| 08 | [Passkeys](https://cheatsheetseries.owasp.org/cheatsheets/Passkey_Security_Cheat_Sheet.html), [Cookie theft](https://cheatsheetseries.owasp.org/cheatsheets/Cookie_Theft_Mitigation_Cheat_Sheet.html) |
| 10 | [Prompt injection](https://cheatsheetseries.owasp.org/cheatsheets/LLM_Prompt_Injection_Prevention_Cheat_Sheet.html), [MCP](https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html) |
| 13 | [Webhooks](https://cheatsheetseries.owasp.org/cheatsheets/Webhook_Security_Cheat_Sheet.html), [Transaction authorization](https://cheatsheetseries.owasp.org/cheatsheets/Transaction_Authorization_Cheat_Sheet.html) |

**A warning about "awesome" lists.** They're written by strangers, and some contain working attack code. Read them, but don't run scripts from them on a machine with keys ([chapter 10](10-ai-agents-and-developer-machines.md)). Follow the link to the original before you quote a number.

---

## 7. Breaking the chain

Ordered by how many of the counted cases each would have touched:

| Control | Against |
|---|---|
| **No long-lived cloud keys**: roles for machines, SSO for people | Found and stolen keys, former employees |
| **Scan code, build output, images and apps for secrets**, and block the push | Found keys |
| **Offboarding from one list**, including shared accounts, keys and vendor tools | Former employees: Illuminate's accounts were 3.5 years old |
| **Small roles**: the key for uploads can't read backups | Everything after the first step |
| **An organization rule** that forbids new IAM users and turning off logs | Staying and hiding |
| **User text never becomes part of a command**, in CI either: pass it as an environment variable | The poisoned record |
| Fast patching of whatever faces the internet | Holes in software |

The first three need no new product. They'd have touched more than half of the 102 cases.

---

## 8. Detecting it

| Signal | For |
|---|---|
| `CreateUser`, `CreateAccessKey`, `CreateLoginProfile` by anything except your infrastructure code | Staying |
| A key used from a new network or for a new service | Stolen keys |
| `GetCallerIdentity` from an unknown address | The usual first command with a found key |
| Snapshots or keys shared with a foreign account, and exports of databases | Copying out |
| First use of an AI model service, or in a region you don't use | Paid by you |
| Any activity by an account whose owner has left | Former employees |

---

## 9. Check your own app

**1. Look for keys in what you *publish*,** not only in your code:

```bash
# after the build; adjust the folder
grep -rnoE '(AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[A-Za-z0-9]{36}|-----BEGIN [A-Z ]*PRIVATE KEY' dist/ build/ .next/static/ 2>/dev/null
```

Also check which variables go to the browser: names starting with `NEXT_PUBLIC_`, `VITE_`, `REACT_APP_` or `EXPO_PUBLIC_` are **public**.

**2. Find old keys** (AWS):

```bash
aws iam generate-credential-report >/dev/null; sleep 5
aws iam get-credential-report --query Content --output text | base64 -d | cut -d, -f1,9,10,11 | column -s, -t
```

It shows each user with key status, last rotation and last use. Unused for 90 days: disable it, wait a week, delete it.

**3. Find user text in workflow commands:**

```bash
grep -rnE '\$\{\{ *(inputs|github\.event)\.' .github/workflows/
```

Every hit inside a `run:` block should move to `env:` and be used as `"$NAME"`.

**4. Test the second factor from each entrance:** password, SSO, invitation, reset, mobile, API key. Send an empty code, an old code, and the same code twice at once.

**5. End a session with a WebSocket open.** Does it still receive data after a minute?

**6. Take last month's leavers** and search for each in the cloud, GitHub, the password manager, and three vendor tools.

**7. Search the reports for your next feature** before you build it:

```bash
git clone --depth 1 https://github.com/reddelexc/hackerone-reports
grep -iE 'invitation|invite' hackerone-reports/data.csv | cut -c1-160 | head -30
```

Ten minutes of titles give you a better test list than a blank page.

**Checklist**

- [ ] No long-lived cloud keys for people or CI, and the exceptions have an owner and a date
- [ ] Build output, images and mobile packages are scanned for secrets
- [ ] Leavers lose *all* access on the same day, checked monthly
- [ ] New IAM users raise an alarm
- [ ] No role can read both production data and backups without need
- [ ] The second factor is enforced on every entrance
- [ ] Invitations expire, work once, and end with the inviter
- [ ] Logout closes open connections
- [ ] TLS is required, not optional, for mail and databases

**Fix in this order:** keys in published files (today) → old keys and leavers → workflow inputs → second factor entrances → the rest.

---

## 10. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| Planning by the news | News are rare events | Plan by counts, learn mechanisms from the news |
| "The repository is private" | One leaked token opens it | No secrets in any repository |
| Blocking bad names | `send` was public | Allow good ones |
| Checking permission at connection time only | The world changes meanwhile | Check again, and close |
| Copying sample code for signatures | The sample had the hole | Compare with a checklist, write the negative test |
| Quoting a statistic without its selection | Published isn't the same as happened | Say what the list leaves out |

---

## 11. Interview questions

**Q1. You have one month to reduce breach risk for a cloud startup. What do you do first?**
Follow the counts: remove long-lived keys, scan published artifacts and history for secrets, clean up leavers and unused accounts, alarm on new IAM users. After this, patch what faces the internet and reduce roles. Explain that more than half of the public cases start with valid access.

**Q2. OIDC removed our stored CI keys. Are we safe?**
Safer, because nothing long-lived can leak. But whoever runs code in the workflow *is* the role for that time. So restrict the trust to branch and environment, keep roles small, and never insert outside text into commands.

**Q3. How do you make a second factor truly mandatory?**
Enforce it where the resource is accessed, based on a fact in the session ("verified at time X"), not in one login screen. List all entrances, including invitations, SSO, API tokens and support, and write one test for each.

**Q4. What's wrong with concluding from a bug-bounty table that XSS is dying?**
Selection. Only disclosed reports count, programs pay for certain types, and labels change. The trend is plausible and other sources agree, but the table alone doesn't prove it. And 14% is still a lot.

**Q5. A user logs out but their open WebSocket keeps receiving messages. Why, and how do you fix it?**
Authentication took place only when connecting. Store the session ID with the connection, publish an event at logout that closes it on all servers, and revalidate from time to time in case the event gets lost.

---

## Sources

Counts were made on December 26, 2026 from the repositories' files. The grouping in §1 is ours. We read the catalog entries and report *titles*, not every linked original.

- [ramimac/aws-customer-security-incidents](https://github.com/ramimac/aws-customer-security-incidents), with links to each incident
- [Beacon security incident](https://www.beaconcrm.org/incident), [Zeabur October 2026 incident](https://zeabur.com/blogs/october-2026-security-incident), [IONSec: from a pipeline dispatch to cloud administrator](https://www.ionsec.io/resources/github-actions-input-injection-cloud-takeover/): cited through the catalog
- [reddelexc/hackerone-reports](https://github.com/reddelexc/hackerone-reports)
- [juliocesarfort/public-pentesting-reports](https://github.com/juliocesarfort/public-pentesting-reports), and in it [X41's audit of Ruby on Rails (PDF)](https://github.com/juliocesarfort/public-pentesting-reports/blob/master/X41%20D-Sec/X41-OSTIF-Rails-Audit-2025-Public.pdf)
- [OWASP Cheat Sheet Series](https://cheatsheetseries.owasp.org/)
