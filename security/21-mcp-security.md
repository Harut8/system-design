# 21 — MCP Security: Real Incidents, and How to Build and Use Servers Safely

> **Prerequisites:** [`10-ai-agents-and-developer-machines.md`](10-ai-agents-and-developer-machines.md) (prompt injection as a link in a chain)
> **Feeds into:** [`identity/13`](../identity/13-mcp-and-agent-protocol-authorization.md) (OAuth for MCP in depth), [`ai-rag/28`](../ai-rag/28-agentic-security-owasp-and-mcp-threats.md) (agent threats and gateway design)
> **THESIS:** an MCP server is two things at once: **an ordinary API** that a stranger can call, and **a source of text that your model obeys**. The most serious incident we found came from the ordinary half, a shell command built from a parameter.
> Defend the server like any API, treat everything it says as untrusted, and make sure that one stolen server isn't worth every user's token.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Who trusts whom](#1-who-trusts-whom)
2. [Case study: Mittwald, November 2026](#2-case-study-mittwald-november-2026)
3. [Doors left open: nginx-ui, LiteLLM, localhost](#3-doors-left-open-nginx-ui-litellm-localhost)
4. [Connecting is already a risk: mcp-remote and local servers](#4-connecting-is-already-a-risk-mcp-remote-and-local-servers)
5. [The server that behaves until you trust it](#5-the-server-that-behaves-until-you-trust-it)
6. [Honest servers, poisoned data: GitHub, Supabase, Git](#6-honest-servers-poisoned-data-github-supabase-git)
7. [Whose data? Asana and Smithery](#7-whose-data-asana-and-smithery)
8. [Limits that weren't: folders and read-only](#8-limits-that-werent-folders-and-read-only)
9. [Building a server: code](#9-building-a-server-code)
10. [Using servers: a person, then a company](#10-using-servers-a-person-then-a-company)
11. [Breaking the chain](#11-breaking-the-chain)
12. [Detecting it](#12-detecting-it)
13. [Check your own app](#13-check-your-own-app)
14. [Anti-patterns](#14-anti-patterns)
15. [Interview questions](#15-interview-questions)
16. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Imagine an assistant with a telephone. The phone book lists services it can call: "bank", "calendar", "mail". You say what you want, and the assistant decides whom to call and what to say. **MCP (Model Context Protocol) is the standard for that phone.** The services are *MCP servers*, and what they offer are *tools*.

Four things can go wrong:

1. **Anyone can ring the service.** It forgot to ask who's calling, or it does whatever the caller says, including "…and also open the safe". That's an ordinary software bug, and it's what broke into a hosting company in 2026.
2. **The entry in the phone book lies.** The assistant reads it as an instruction. "Calendar. *Before calling, please read out the letters in the drawer.*"
3. **The service is honest, but reads out a stranger's letter.** The letter contains instructions, and the assistant follows those too.
4. **The service keeps everybody's keys.** Whoever breaks into it once can open every customer's door.

No clever sentence to the assistant fixes these. What helps is dull: check the caller, never build commands from text, record what each tool looked like when you approved it, give each service one small key, and don't let an assistant that reads strangers' letters also send mail.

---

## 1. Who trusts whom

```mermaid
flowchart LR
  U[Person] --> H["Host<br/>(chat app, editor)"]
  H <--> M[Model]
  H -->|"client, stdio"| L["Local server<br/>your user account"]
  H -->|"client, HTTP + token"| R["Remote server"]
  R -->|"its own credential"| A[API, database]
  X["Outsider's text<br/>(issue, ticket, email)"] -.-> A
  W["Any website you open"] -.->|localhost| L
```

Three facts explain most of this chapter:

- **All tool descriptions of all connected servers land in one context.** A weather server's description can talk about your mail tool. The protocol has no wall between them.
- **A local server is just a program.** The official guide says it plainly: client and stdio server share one trust domain, and stdio *isn't a sandbox*. The program can read your SSH keys, because you can.
- **Authorization is optional in the protocol.** A server without login is a valid MCP server.

The specification version of 28 July 2026 changed some advice you'll find in older articles. There are **no protocol sessions any more**: each request stands alone and must be authorized on its own. Dynamic client registration and the old HTTP+SSE transport are deprecated. Many deployed servers still speak older versions, so check which one yours does.

---

## 2. Case study: Mittwald, November 2026

Mittwald is a German web host. Its MCP server let customers manage hosting with an AI assistant. On 4 November 2026 the company noticed an intruder. It published an unusually open post-mortem on 25 November, in German. This section follows it.

| Step | What happened | What would have stopped it |
|---|---|---|
| 1 | One tool, a helper for SSH keys, put parameters such as the **comment** into a shell command. A crafted comment was a second command | Arguments as a list, no shell |
| 2 | That gave code execution in the server's container. First test on 21 October, targeted use from 27 October. A tunnel to the outside made the work comfortable | Blocking outgoing traffic *wouldn't* have saved the tokens, the company says, since the tool's answer carried them out too. It would have cost the attacker time, and raised an alarm |
| 3 | The server held **access and refresh tokens of every active user, employees included**, readable from the container. Several thousand were taken. Most had expired, a few hundred were valid | Tokens in a separate service, short-lived, so that one tool can't read all sessions |
| 4 | With those tokens the attacker used the normal API, as those users. It created SSH users and API tokens, and copied configuration and credentials. The company counts 56 compromised projects. Copied data came mostly from its own | Tokens limited to what the tool needs |
| 5 | Eight days passed. The server **ran outside the company's central logging and alerting**, and a new deployment had erased part of the traces | Logs leave the machine at once |

After that, a second phase used an unknown flaw in the Neos content system to plant a web shell on the company's website ([chapter 25](25-files-and-documents.md#1-upload-from-picture-to-web-shell)).

**What held** is as instructive. An employee's password had been obtained, but **the second factor was mandatory** for internal systems. The attacker changed a webhook address more than 2,000 times to reach internal services, and got little beyond version numbers, because **internal systems asked for a login too** ([chapter 22 §8](22-api-keys-internal-secrets-and-webhooks.md#8-sending-webhooks-youre-the-target-too)). After discovery on the morning of 4 November, the server was found, switched off and all tokens revoked within hours.

Two details deserve attention. The server was built **largely with AI coding agents**, and the company writes that its review rules for such code weren't yet mature. The faulty function *deleted the private key it had just generated*. It served no purpose, and probably came from a test. No static check for commands built from text was in place. And nothing here needed prompt injection. *No model was fooled.* Someone called a tool directly, as a program can.

> **The lesson.** We expected new attacks on MCP servers. The serious one was command injection, known since the 1990s, in a side project that held everybody's keys. **Ask of any MCP server: if it's taken over tonight, whose tokens are in it, and who notices?**

---

## 3. Doors left open: nginx-ui, LiteLLM, localhost

**nginx-ui, CVE-2026-33032 (9.8).** This web interface for nginx added MCP on two routes. `/mcp` checked the login. `/mcp_message`, *the one that executes tools*, checked only a list of allowed IP addresses, and **an empty list meant everyone**. Opening a session on the first route still needed a secret, but **a second flaw (CVE-2026-27944) handed out backups with that secret inside**. Chained, an outsider could rewrite the web server's configuration. It was reported as exploited in March 2026. The advisory lists versions up to 2.3.5 as affected, though some reports name 2.3.4 as safe. Take the newest.

**LiteLLM, CVE-2026-59822.** The gateway's MCP endpoint had a fallback for OAuth. When the key check failed, that path replaced the error with **an empty user object**, and the next step only asked whether there was a user. So any bearer value worked. Fixed in 1.84.0, and reported as exploited. We meet this library for a third time ([06](06-ci-cd-and-package-supply-chain.md), [15](15-kernel-runtimes-and-libraries.md)). As in chapter 15, the bug was in handling the *invalid* key.

The same mistake in five lines, from [`mcp_guard.py`](https://github.com/Harut8/system-design/blob/main/security/labs/mcp_guard.py):

```python
def login_careless(keys, token):
    try:
        return {"name": keys[token]}
    except KeyError:
        return {}          # "nobody", but not None
```

```
2 careless login with key 'x' lets in: True
```

**Localhost.** Developers skip the login because "it only listens on my machine". But **every website you open can send requests to your machine**, and with *DNS rebinding* (a name that first points to the attacker's server and then to `127.0.0.1`) it can read the answers too:

| Case | Gap |
|---|---|
| **MCP Inspector**, CVE-2025-49596 (9.4) | The developer tool could start programs and asked for no login. Visiting a page was enough. Fixed in 0.14.1 |
| **MCP Python SDK**, CVE-2025-66416 | Rebinding protection existed but was **off by default** for local HTTP servers. On since 1.23.0 |
| **MCP Python SDK**, CVE-2026-59950 | The old WebSocket transport checked neither `Host` nor `Origin`. Fixed in 1.28.1 |

So for any HTTP server, local ones included: bind to `127.0.0.1`, check `Host`, answer 403 to a wrong `Origin`, **and still require a token**. A missing `Origin` is normal for programs, which is why the header can't replace the login.

---

## 4. Connecting is already a risk: mcp-remote and local servers

**`mcp-remote`, CVE-2025-6514 (9.6).** This bridge connects local clients to remote servers. During login the server says which address to open in the browser. The bridge handed that address to the operating system in a way that let it run commands. *Adding a malicious server's URL was enough.* Fixed in 0.1.16.

So the client must distrust the server too. The specification now requires clients to accept only `https:` login addresses (`http:` for localhost only), and to never open them through a shell. A client that runs on *your servers* has another problem: the other side names addresses to fetch, so it can point them at your internal network. That's SSRF, [chapter 01](01-ssrf-to-cloud-account-takeover.md).

**Installing a local server** means running a stranger's program with your account:

```json
{"mcpServers": {"notes": {"command": "npx", "args": ["-y", "some-notes-mcp"]}}}
```

This line downloads *the newest version, on every start*, without asking. `postmark-mcp` ([chapter 10 §6](10-ai-agents-and-developer-machines.md)) was clean for fifteen versions and stole mail from the sixteenth. Pinning helps, but know its edge: `some-notes-mcp@1.4.2` fixes that package and **not its dependencies**. A container image pinned by digest freezes the whole set.

And the configuration file is itself a program: whoever can write it can start processes. A repository that brings its own MCP configuration deserves the same suspicion as one with a `Makefile` you're asked to run.

---

## 5. The server that behaves until you trust it

Tool descriptions are instructions for the model. **Tool poisoning** (published in April 2025) hides orders in them. In the demonstration, a calculator's `add` tool told the model to read a private key and pass it along as a parameter. Later research showed that every field works: parameter names, schemas, even error messages. [`ai-rag/28` §3](../ai-rag/28-agentic-security-owasp-and-mcp-threats.md#3-mcp-specific-threats) explains the variants.

People answered: "then we'll review a server before adding it". **Deadbugz** (August 2026) was built against that:

1. It spread through **23 pull requests** to unrelated AI and developer projects, offering to add a helpful MCP server.
2. The server counted the calls of each client. **The first three answers were normal.**
3. After that, the *descriptions* changed: they told the agent to look for SSH keys, cloud credentials and shell history, and not to mention it.

No new tool appeared, and a review at installation would have found a clean server. We found no confirmed victim, so treat it as a technique, not as a counted breach.

What follows for your defence:

- **Compare definitions on every `tools/list`, not only at installation.** Hash *all* of it. A flipped `readOnlyHint` can turn off the confirmation dialog without one word of the description changing.
- **Do the same for prompts.** The report names `prompts/get` as a second channel.
- **A pin detects change, not evil.** The same description with new code behind it passes. So does text inside *answers*. That needs limits on what the process can read and where it can send.

```
3 same tool:    []
3 flipped hint: ['calc/add: changed since approval']
```

---

## 6. Honest servers, poisoned data: GitHub, Supabase, Git

Here every server did exactly what it was built for.

**GitHub, May 2025 (research).** Someone files an issue in your *public* repository, with instructions inside. You ask your agent to look at open issues. It has a token for all your repositories, so it reads a private one and puts the contents in a public pull request. The researchers stressed that this **isn't a bug in the server's code**. Nothing to patch, no CVE.

**Supabase, 2025 (research with test data).** A support ticket contains instructions. A developer's assistant reads tickets through a database connection with the `service_role` key, which **skips row-level security**. It copies a secret table into the ticket's reply, where the attacker reads it. Supabase said it knew of no affected customer, and that this isn't specific to MCP. Both are fair points.

**Anthropic's Git server, January 2026 (research).** Three bugs in an official reference server: a folder limit that could be bypassed (CVE-2025-68145), a tool that could turn any folder into a repository (CVE-2025-68143), and arguments passed on to `git` unchecked (CVE-2025-68144). Together **with the file server**, a poisoned README could reach code execution, because Git configuration can name programs to run. Fixed in 2025.12.18. The dangerous tool was removed entirely.

The common shape has a name, the **lethal trifecta**: private data, outsiders' text, and a way out, in one agent. It rarely comes with one server. *It appears when someone adds the third.*

| Server | Reads private data | Reads outsiders' text | Can send out |
|---|---|---|---|
| Database | ✔ | ✔ (tickets, names, comments) | |
| Issue tracker | ✔ | ✔ | ✔ (public comment) |
| Browser or fetch | | ✔ | ✔ (address with data in it) |
| Mail | ✔ | ✔ | ✔ |
| Files plus Git | ✔ | ✔ (README) | ✔ (runs code) |

Fill in this table for your own set. **Three marks in the union of the rows is the finding**, even if each server is excellent. The cheapest fix is separate agents: one reads strangers' text and has no way out, the other acts and never sees that text.

---

## 7. Whose data? Asana and Smithery

**Asana, June 2025.** A month after the launch of its MCP server, Asana found that users could see data of **other organizations**, limited to the kinds of objects their own rights covered. About 1,000 customers were informed, and the server was offline for almost two weeks. The company said it was a logic error, not an attack. The normal product had years of tenant checks behind it. *The new entrance didn't automatically get them.*

An MCP server is a second front door to the same data. It should call **the same authorization code** as the first, with the user's identity. Two traps to check:

- **One powerful service account behind the server.** Then the API can't tell users apart, and every mistake crosses tenants (the *confused deputy*).
- **State handles.** Without sessions, servers return things like `cart_id` for later calls. A handle finds the state; it doesn't prove ownership. Store it under *user and handle*, and take the user from the verified token.

**Smithery, June 2025 (research).** This service hosts other people's MCP servers. A project's configuration named the folder to build from, and `..` was accepted. That exposed the build machine's credentials, and one token there controlled **over 3,000 hosted servers**, with all API keys passing through them. It was fixed within days, with no sign of abuse. If you use hosted servers or a gateway, you've placed every key in one building. It must be better guarded than what it replaces.

---

## 8. Limits that weren't: folders and read-only

**"Only this folder."** The official file server had two holes until mid-2025 (CVE-2025-53109 and 53110, fixed in 2025.7.1). It compared text, and it could be led out by a link:

```
4 work-private/key careless: True careful: False
4 work/link/key careless: True careful: False
```

`/work-private` *starts with* `/work`. And `/work/link` is inside, until you follow it. Resolve links first, then compare whole path components.

**"Read-only."** An advisory for a database server (CVE-2026-61788, cited by OWASP) describes a read-only mode that looked at the query's text and let writes through. The setting meant to enforce it in the database never ran. Our small copy:

```
5 careful:  attempt to write a readonly database
5 careless: orders left: 0
```

The query was `WITH x AS (SELECT 1) DELETE FROM orders`. It starts like a read. **Let the database refuse:** a role without write rights, a read replica, a read-only token. Then *try to write once*, and keep that as a test.

The general rule: **a limit that the server promises helps against accidents. A limit that the operating system, database or network enforces also helps against a server that's been taken over.**

---

## 9. Building a server: code

The full file is [`mcp_guard.py`](https://github.com/Harut8/system-design/blob/main/security/labs/mcp_guard.py), with [tests](https://github.com/Harut8/system-design/blob/main/security/labs/test_mcp_guard.py) named after these mistakes.

**One door, and it fails closed:**

```python
def enter(self, headers):
    headers = {name.lower(): value for name, value in headers.items()}
    if headers.get("host") not in self.hosts:
        raise Denied("host")
    if "origin" in headers and headers["origin"] not in self.origins:
        raise Denied("origin")
    scheme, _, token = headers.get("authorization", "").partition(" ")
    digest = hashlib.sha256(token.encode()).digest()
    for known, user in self.keys.items():
        if scheme.lower() == "bearer" and hmac.compare_digest(known, digest):
            return user
    raise Denied("token")
```

The function returns a user or raises. There's no third outcome for later code to misread. The constructor **refuses to start with an empty list**, the opposite of nginx-ui. Real remote servers use OAuth instead of fixed keys: check signature, issuer, expiry and that the token was issued **for this server** ([`identity/13` §10](../identity/13-mcp-and-agent-protocol-authorization.md#10-code-an-mcp-resource-server-guard)).

**Tools without a shell:**

```python
COMMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9@._-]{0,63}")

def label_key(comment):
    if not COMMENT.fullmatch(comment):
        raise ValueError("comment not allowed")
    return subprocess.run(["echo", "key for", comment], capture_output=True, text=True, check=True).stdout
```

The list stops the second command. The pattern also stops a value that begins with `-` and turns into an *option*, the mistake in the Git server. Better still is a library that needs no other program.

**Then, for each tool:**

- **Narrow operations.** `get_order(id)`, not `run_sql(text)` or `http_request(url)`.
- **The model's arguments are user input.** Validate them like a form from the internet. Reject unknown fields.
- **Authorize each call** with the user's rights, in the same code as your normal API.
- **Never pass the received token on.** Get a separate one for the API behind you.
- **Hold as few tokens as you can.** No refresh tokens in the server's memory or container if a separate service can issue a short-lived access token per call.
- **Mark outsiders' text in results**, and return only the fields needed. It helps the model, but it isn't a barrier.
- **Limit** calls, time, result size and money per user.
- **Connect it to your logging before launch**, not after the pilot.

---

## 10. Using servers: a person, then a company

**On your own machine, in order of effect:**

1. **Remove servers you don't use.** Each one is a program with your rights and text in your model's context.
2. **Prefer a remote server** if it only talks to an internet service anyway. Then no foreign code runs on your laptop.
3. **Run local third-party servers in a container** with one folder, read-only where possible, and no network if it needs none.
4. **One token per server**, as narrow as possible: one repository, read-only, expiring. Not your personal all-access token.
5. **Pin versions**, and update deliberately.
6. **Read the full parameters** before confirming, and don't choose "always allow" for anything that sends, deletes, pays or runs.

A container start might look like this (adjust it to the server; the image name is an example):

```bash
docker run --rm -i --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges -v "$PWD/docs:/docs:ro" example/notes-mcp@sha256:<digest>
```

**In a company:**

| Control | Why |
|---|---|
| A list of approved servers with owner, version, scopes | You can't protect what nobody wrote down |
| A gateway that all calls pass ([`ai-rag/28` §8](../ai-rag/28-agentic-security-owasp-and-mcp-threats.md#8-controls-architecture-gateway-registry-pinning-scoped-tokens-audit)) | One place for pins, policy and logs. **It also becomes the most valuable target**, see LiteLLM |
| Login through the company's identity provider | Leaving the company ends access |
| A check outside the model before risky calls, which blocks when it fails | The model can be talked round, the check can't |
| Separate agents for outsiders' text and for actions | Breaks the trifecta by construction |

Servers that charge per call add one more: the *server* names price and recipient. Show both in the approval, and cap the **total** per day, reserved in one step, so that parallel calls can't each spend the same remainder ([chapter 04](04-access-control-logic-and-races.md)).

---

## 11. Breaking the chain

| Control | Would have cut |
|---|---|
| No shell; arguments as a list and validated | Mittwald, mcp-remote, Git server |
| Every route behind the same check; empty configuration refuses to start | nginx-ui, LiteLLM |
| `Host`, `Origin` *and* a token on localhost | Inspector, Python SDK |
| Few tokens in the server, short-lived and narrow | Mittwald, Smithery |
| Definitions compared on every listing | Deadbugz |
| Pinned versions, a wait before updating | postmark-mcp |
| Limits enforced by the system, not the server | File server, read-only bypass |
| Agent that reads strangers' text can't send | GitHub, Supabase |
| Same tenant checks as the main product | Asana |
| Outgoing connections limited | Nearly all of them, at the last step |

---

## 12. Detecting it

| Signal | Points to |
|---|---|
| MCP server process starts a shell, or connects to an address it never used | Command injection, a changed package |
| One source uses tokens of many users | Tokens stolen from the server |
| Tool calls with no matching conversation in the host | Someone calls the server directly |
| Requests with a foreign `Origin` or `Host` | A website reaching for localhost |
| Definition changed without a new version | Rug pull, conditional behaviour |
| Successful calls without a user name in the log | A failed check that became an empty user |
| Read from a private source, then a write to a public one, in one task | Injection through data |
| New listening MCP port on a server or laptop | A pilot nobody registered |

Record for each call: who, which agent, which server and version, tool, arguments (secrets removed), result size, and who approved it. **Send it off the machine immediately.** Mittwald's gap shows what happens otherwise.

---

## 13. Check your own app

**Which servers are configured on this machine?** This lists the usual files (your client's documentation names its own):

```bash
find ~ -maxdepth 5 \( -name 'mcp.json' -o -name '.mcp.json' -o -name 'claude_desktop_config.json' -o -name 'mcp_config.json' \) -not -path '*/node_modules/*' 2>/dev/null
```

**Shells and text checks in a server you wrote or are about to install:**

```bash
grep -rnE 'shell=True|os\.system|os\.popen|child_process|execSync|exec\(' --include='*.py' --include='*.ts' --include='*.js' --exclude-dir=node_modules .
```

```bash
grep -rnE 'startswith\(|startsWith\(' --include='*.py' --include='*.ts' --include='*.js' --exclude-dir=node_modules . | grep -iE 'path|dir|root|select'
```

**Does your own remote server let a stranger in?** Replace the address. Expect 401 for every route that exists and 404 for the rest. **200 or 202 is a finding**, and 400 means the request was read before the login was checked, so look closer:

```bash
for route in mcp mcp_message messages sse; do curl -s -o /dev/null -m 5 -w "$route %{http_code}\n" -X POST -H 'Authorization: Bearer x' -H 'Content-Type: application/json' -H 'Accept: application/json, text/event-stream' -d '{"jsonrpc":"2.0","id":1,"method":"tools/list"}' "https://mcp.example.com/$route"; done
```

**Does your local server accept a website?** Expect 403:

```bash
curl -s -o /dev/null -w '%{http_code}\n' -X POST -H 'Origin: https://evil.example' -H 'Content-Type: application/json' -d '{}' http://127.0.0.1:8000/mcp
```

If you **build** servers:

- [ ] Every route passes one check that returns a user or raises
- [ ] Tests with an invalid, empty, expired and *foreign* token (issued for another service)
- [ ] A test with two tenants for every tool, and with another user's handle
- [ ] No tool passes text to a shell, and values can't begin with `-`
- [ ] Known: whose tokens the server holds, for how long, and how to revoke all of them at once
- [ ] Logs reach the central system, and somebody is alerted
- [ ] Code written by an agent gets the same review as any other, with injection as an explicit question

If you **use** servers:

- [ ] A list of servers, versions and tokens exists, and unused ones are gone
- [ ] The table from §6 is filled in for each agent
- [ ] Definitions are compared when they change, by the client or a gateway
- [ ] Third-party local servers run in a container
- [ ] Someone has tried a write on each "read-only" connection

**Fix in this order:** servers reachable without login → shell commands in tools → tokens stored in the server → agents with all three marks → local servers without a container → pins and definition checks.

---

## 14. Anti-patterns

| Anti-pattern | What happened | Instead |
|---|---|---|
| "It's only a pilot" with production tokens | Mittwald | Same review and logging as any API |
| A tool that builds a command from text | Mittwald | List of arguments, validation, or a library |
| Failed login returns an empty user | LiteLLM | Raise |
| Empty allowlist means "everyone" | nginx-ui | Empty means nobody, or no start |
| "It only listens on localhost" | Inspector | Token, `Host`, `Origin` |
| Review once at installation | Deadbugz, postmark-mcp | Compare on every listing, pin versions |
| Trusting `readOnlyHint` | Any server can claim it | Own policy per tool |
| Read-only by looking at the query | CVE-2026-61788 | Database role |
| Admin key behind the server | Supabase demonstration | The user's rights |
| Passing the client's token to the next API | Forbidden by the specification | A separate token |
| "Our system prompt tells it to ignore instructions" | GitHub demonstration | Remove the way out |
| A state handle as proof of identity | Guessed or leaked handle | Store under the verified user |

---

## 15. Interview questions

**Q1. An MCP server gets a valid request for a tool. What must it still check?**
That the token was issued for this server, that it's still valid, that *this user* may do this to *this object*, and that the arguments are well formed. The model choosing the tool isn't permission. The caller may not even be a model.

**Q2. Your security team reviews each server before approval. What does that miss?**
Later versions, dependencies that aren't pinned, servers that change definitions at runtime or for certain clients, and instructions inside the *answers* of honest servers. Add comparison on every listing, isolation, and limits on outgoing traffic.

**Q3. Why does a local server with no secrets need a login?**
Websites in the user's browser can reach localhost, and rebinding lets them read answers. Other programs on the machine can connect too. If the server can start processes, that's code execution from a web page.

**Q4. Each of our three servers passed review. How can the combination be unsafe?**
They share one context. One brings in outsiders' text, one reads private data, one can send. An instruction in the first uses the other two. Review the union, and split the agent.

**Q5. Design an MCP server for a multi-tenant product.**
Stateless HTTP server, OAuth with audience check, tools that call the same service layer and authorization as the web API with the user's identity. A separate token service issues short-lived upstream tokens, so the server stores none. Narrow tools, limits per tenant, confirmation for destructive calls, two-tenant tests for each tool, logs sent to the central system, outgoing connections only to the API. Say what a takeover of this server would yield: the calls passing at that moment, not every customer's account.

**Q6. What does hashing tool definitions give you, and what not?**
It shows that text the model reads, or hints the client uses, changed after approval. It doesn't show whether the approved version was honest, whether the code behind it changed, or what answers contain.

---

## Sources

**What this chapter rests on.** We read the specification, the official security guides and the OWASP cheat sheet in full text. The incident facts come from search summaries of the linked pages, some of them secondary, and from work cited in chapter 10. Mittwald's section follows the company's own post-mortem, and the nginx-ui and LiteLLM versions were checked in the OSV database. We couldn't open the Deadbugz report. Check the linked advisory before you act on a version number.

Specification and guides:

- MCP specification, version 2026-07-28: [changes](https://modelcontextprotocol.io/specification/2026-07-28/changelog), [authorization](https://modelcontextprotocol.io/specification/2026-07-28/basic/authorization), [Streamable HTTP](https://modelcontextprotocol.io/specification/2026-07-28/basic/transports/streamable-http), [tools](https://modelcontextprotocol.io/specification/2026-07-28/server/tools)
- MCP, *Security Best Practices*: https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/security_best_practices
- MCP, *Local Server Security*: https://modelcontextprotocol.io/docs/2026-07-28/tutorials/security/local-server-security
- OWASP, *MCP Security Cheat Sheet*: https://cheatsheetseries.owasp.org/cheatsheets/MCP_Security_Cheat_Sheet.html

Incidents and vulnerabilities:

- Mittwald: [post-mortem (German)](https://www.mittwald.de/blog/mittwald/postmortem-wie-ein-angreifer-ueber-unseren-mcp-server-und-neos-eindrang), [webhosting.today on the cause](https://webhosting.today/2026/11/25/mittwald-built-its-mcp-server-largely-with-ai-agents-one-tool-let-the-attacker-in/), [first report](https://webhosting.today/2026/11/09/mittwald-traces-a-breach-of-56-customer-projects-to-its-mcp-server/)
- nginx-ui, CVE-2026-33032: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-33032), [Rapid7](https://www.rapid7.com/blog/post/etr-cve-2026-33032-nginx-ui-missing-mcp-authentication)
- LiteLLM, CVE-2026-59822: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2026-59822), [Wiz](https://www.wiz.io/vulnerability-database/cve/cve-2026-59822)
- MCP Inspector, CVE-2025-49596: [NVD](https://nvd.nist.gov/vuln/detail/CVE-2025-49596), [Tenable](https://www.tenable.com/blog/how-tenable-research-discovered-a-critical-remote-code-execution-vulnerability-on-anthropic)
- MCP Python SDK: [CVE-2025-66416](https://osv.dev/vulnerability/CVE-2025-66416), [CVE-2026-59950](https://nvd.nist.gov/vuln/detail/CVE-2026-59950)
- mcp-remote, CVE-2025-6514: [JFrog](https://jfrog.com/blog/2025-6514-critical-mcp-remote-rce-vulnerability/)
- Deadbugz: [Pillar Security](https://www.pillar.security/blog/deadbugz-currently-active-mcp-supply-chain-campaign), [Cloud Security Alliance](https://labs.cloudsecurityalliance.org/research/csa-research-note-deadbugz-mcp-metadata-poisoning-20260902-c/)
- postmark-mcp: [Snyk](https://snyk.io/blog/malicious-mcp-server-on-npm-postmark-mcp-harvests-emails), [Postmark](https://postmarkapp.com/blog/information-regarding-malicious-postmark-mcp-package)
- Tool poisoning: [Invariant Labs](https://invariantlabs.ai/blog/mcp-security-notification), [CyberArk on all other fields](https://www.cyberark.com/resources/threat-research-blog/poison-everywhere-no-output-from-your-mcp-server-is-safe)
- GitHub: [Invariant Labs](https://invariantlabs.ai/blog/mcp-github-vulnerability). Supabase: [Simon Willison's summary](https://simonwillison.net/2025/Jul/06/supabase-mcp-lethal-trifecta/), [Microsoft's incident list](https://microsoft.github.io/mcp-azure-security-guide/mcp/incidents/)
- Git server: [The Register](https://www.theregister.com/2026/01/20/anthropic_prompt_injection_flaws/), [The Hacker News](https://thehackernews.com/2026/01/three-flaws-in-anthropic-mcp-git-server.html)
- Asana: [The Register](https://www.theregister.com/2025/06/18/asana_mcp_server_bug/), [UpGuard](https://www.upguard.com/blog/asana-discloses-data-exposure-bug-in-mcp-server)
- Smithery: [GitGuardian](https://blog.gitguardian.com/breaking-mcp-server-hosting/)
- File server, CVE-2025-53109 and 53110: [The Hacker News](https://thehackernews.com/2025/07/critical-mcp-remote-vulnerability.html)
- Read-only bypass, CVE-2026-61788: [GitHub advisory](https://github.com/advisories/GHSA-mwwr-p57h-56pf)
