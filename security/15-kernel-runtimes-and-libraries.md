# 15 — Kernel, Runtimes and Libraries

> **Prerequisites:** [`05-code-execution-and-what-it-leaves-behind.md`](05-code-execution-and-what-it-leaves-behind.md), [`06-ci-cd-and-package-supply-chain.md`](06-ci-cd-and-package-supply-chain.md)
> **Feeds into:** [`07-container-to-cluster-to-cloud.md`](07-container-to-cluster-to-cloud.md), [`12-breaking-the-chain.md`](12-breaking-the-chain.md)
> **THESIS:** most of the code you run is code you didn't write, and its flaws become yours on somebody else's timetable. Three questions decide how bad it gets: **do you know which copy is really running,
> what does that process hold, and does the safety option you switched on do what its name says?**

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [Your lockfile isn't what runs](#1-your-lockfile-isnt-what-runs)
2. [Case study: Copy Fail and the kernel under your containers](#2-case-study-copy-fail-and-the-kernel-under-your-containers)
3. [Case study: Node2Shell, October 2026](#3-case-study-node2shell-october-2026)
4. [Case study: LiteLLM, one library in one year](#4-case-study-litellm-one-library-in-one-year)
5. [Options that didn't hold: Langflow, vLLM, LangChain and others](#5-options-that-didnt-hold-langflow-vllm-langchain-and-others)
6. [Two things, one cache key: Liquid Network and LiteLLM](#6-two-things-one-cache-key-liquid-network-and-litellm)
7. [Coldcard, and what an audit does and doesn't tell you](#7-coldcard-and-what-an-audit-does-and-doesnt-tell-you)
8. [Breaking the chain](#8-breaking-the-chain)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

You build a house. You check your own work carefully. The pipes, the wiring and the ground it stands on come from others.

One day the news says a certain pipe bursts. Now it matters whether you know *where* that pipe is in your house. It matters what is stored in the room where it bursts. And it matters whether the safety valve you paid for is connected to anything.

You can't check every pipe. You can keep a list, keep valuables out of rooms with pipes, and try the valves once.

---

## 1. Your lockfile isn't what runs

A dependency scanner reads your lockfile. These layers are often missing from it:

| Layer | Example from this chapter | Where to look |
|---|---|---|
| Host kernel | Copy Fail | The node, not the image |
| Language runtime | Brotli **inside** the Node.js binary | `process.versions`, the image tag |
| Libraries of the base image | glibc, OpenSSL | An image scan |
| Native code inside a package | Image libraries in Python wheels | A scanner that reads binaries |
| Vendored or copied code | A file with somebody's header at the top | Only search finds it |
| Tools on laptops and build servers | Vite's development server | Nobody's list, usually |

When a serious advisory appears, the useful measure is **minutes until you can name every place it runs**. With an inventory (SBOM) of *deployed images* it's a query. Without one, it's a week of messages.

---

## 2. Case study: Copy Fail and the kernel under your containers

> **CVE-2026-31431**, published 29 April 2026 and confirmed as exploited by CISA. Any local user on an affected Linux system could become root. The flaw came from an optimization made in 2017.

To save copying, the kernel's crypto interface (`AF_ALG`, module `algif_aead`) encrypted data *in place*: input and output shared the same memory. Under certain conditions that memory was the **page cache**, the kernel's copy of file contents. An ordinary user could change four bytes at a
chosen position of a file they could only *read*.

Four bytes in the cached copy of a program that runs as root are enough. The file on disk stays the same, so **file integrity checks see nothing**.

Now add containers. Containers on one node share one kernel **and one page cache**. A base-image layer used by two containers is the same memory. So "local user" includes *any code in any pod*, and the chain is:

| Link | Needs | Gives |
|---|---|---|
| 1. Code execution in a pod (chapter 05) | One bug in one app | An unprivileged process |
| 2. Kernel flaw | The affected interface is reachable from the container | Root on the **node** |
| 3. Node credentials ([chapter 07](07-container-to-cluster-to-cloud.md) §4) | – | Other pods' secrets, perhaps the cloud |

The fix reverted the optimization: back to separate memory. Until patched, the module could be disabled, except on distributions that build it into the kernel.

**It wasn't alone.** Others marked as exploited or reported so in the same period, with the shared pattern in view:

| CVE | Bug class |
|---|---|
| CVE-2025-39964 | **Race**: two threads write to one `AF_ALG` socket, and the internal state goes wrong. The fix *refuses* the second writer instead of trying to support it |
| CVE-2026-52910 | **Race**: a packet filter program is freed while another processor still uses it. The fix waits one *RCU grace period* before freeing. Sources differ on whether it's exploited; one search result listed it in CISA's catalog, others didn't confirm it |
| CVE-2026-46300 | Memory error in IPsec, reported chained after a web application bug |

Two of these are concurrency bugs, and the two fixes are the two you use yourself: **forbid the simultaneous use, or delay the cleanup until nobody can be looking.** [`python-mastery/03`](../python-mastery/03-lockfree-and-reclamation.md) explains the second.

**What this means for you:** a container is a packaging format with some isolation. For code you don't trust (customers' scripts, AI-generated code, build jobs of forks) use a boundary that doesn't share the kernel, such as a small VM or gVisor. For everything else: patch nodes fast, and shrink what a container can ask of the kernel with seccomp.

---

## 3. Case study: Node2Shell, October 2026

> **CVE-2026-111497**: a write outside the buffer in the **Brotli decompression library**. Node.js contains a copy, and so do Bun, .NET and several Python packages. Fixed in Node.js 22.23.4, 24.22.1 and 26.12.1 (21 October 2026). CISA listed it as exploited on 27 October.

Brotli compresses web traffic. Any service that decompresses data from outside was exposed: request bodies, and also **responses** to your own outgoing calls. A webhook sender or link preview service decompresses whatever the other side returns.

Three points from the response:

- **`npm audit` had nothing to say.** The faulty code sits in the `node` program. Teams that asked "do we use Brotli?" and searched their packages answered "no".
- **Old major versions got no fix.** A service on an unsupported release had to do a major upgrade *that week*. Being on a supported version is itself a security control, and one you can't obtain on the day.
- **Experts disagreed about the impact.** Imperva demonstrated code execution; Sysdig doubted that it was practical in typical setups. If you wait until that debate is settled, you wait past the first attacks. Patch by *exposure*, not by the outcome of the argument.

---

## 4. Case study: LiteLLM, one library in one year

LiteLLM is a popular Python gateway in front of AI model providers. We use it because its advisories are detailed and public, not because it's unusually bad. What matters is **its position: it holds the API keys of every provider, and all your services talk to it.**

| When (2026) | What happened | Class |
|---|---|---|
| March | Malicious versions on PyPI, after a stolen publishing token ([chapter 06](06-ci-cd-and-package-supply-chain.md) §5) | Supply chain |
| April, CVE-2026-35030 | With JWT login on, cached user info was stored under **the first 20 characters** of the token. Those are the same for all tokens with the same header, so a forged one could receive another user's identity (§6) | Cache key |
| April, CVE-2026-42208 | The **API key check itself** put the caller's key into the SQL text. No login needed. Reported as attacked within about 36 hours; attackers went for the tables with provider keys | SQL injection |
| December | A new series, including another unauthenticated injection in the *logging of failed logins*, a check bypassed by changing the case of a header, and several requests to internal hosts | All of the above, again |

**What to learn, whatever you use:**

1. **The code before authentication is the most exposed code there is.** Both injections were in the *handling of invalid keys*: the lookup and the error log. Tests cover the valid key. Test the invalid one: strange characters, 10,000 characters, wrong type.
2. **SQL injection isn't dead.** ORMs cover the ordinary queries. It survives in hand-written "fast" ones, and authentication is where people optimize.
3. **Updating wasn't sufficient.** If the database was readable, the provider keys in it need changing: patch *and* rotate, as in chapter 05.
4. **A gateway concentrates.** One key per provider in one place is convenient for you and for a thief. Give each provider key a spending limit and the narrowest scope, and don't put the gateway on the internet.

---

## 5. Options that didn't hold: Langflow, vLLM, LangChain and others

These differ in detail and share a shape: something looked safe by name or default, and wasn't.

| Library | What people believed | What was true | Fixed in |
|---|---|---|---|
| **Langflow**, CVE-2026-33017 | A *public* flow lets visitors run **my** flow | The request could contain its **own** flow definition, which the server ran as code, without login. Attacked within about 20 hours, listed by CISA | 1.9.0 |
| **vLLM**, CVE-2026-22807, -4944, -90553 | `trust_remote_code=False` means no code from the model repository runs | Three separate loading paths ignored the setting | See each advisory |
| **vLLM**, CVE-2026-41523 | A security check guards the loader | It was written as an `assert`. Python **removes asserts** when run with `-O` | 0.22.0 |
| **LangChain**, CVE-2025-68664 | `dumps()` then `loads()` returns my data | User data containing the internal marker key came back as a *LangChain object*. With an old default this could read secrets from the environment. The usual source of such data: **fields in a model's answer** | 0.3.81, 1.2.5 |
| **simple-git**, CVE-2026-134815 | `allowUnsafePack` blocks dangerous options | The block didn't cover all operations that accept the option | 4.1.0 |
| **fastcore**, CVE-2026-65320 | `untar_dir()` extracts *into a directory* | Entries with `../` could write elsewhere on Python before 3.14. Reported unfixed in mid-December 2026 | Check |
| **Vite**, CVE-2026-140097 | It's only a development server | With `--host` it's a network service, and a URL could lead to code execution | 6.4.6, 7.3.8, 8.1.7, 8.2.5, 8.3.7 |

Lessons for the code you write:

- **A public endpoint should accept an identifier, not a definition.** Langflow's recommended fix was simply to drop the parameter.
- **Put a security check at the single point all paths go through.** A flag that each loader must remember to respect will be forgotten by the next loader.
- **Never use `assert` for security.** Use `if ...: raise`.
- **If data can contain your marker, escape it.** SQL, HTML, shell and `{"lc": …}` are the same bug.
- **Extract archives with a filter:** `tar.extractall(path, filter="data")`. It's the default only from Python 3.14.

---

## 6. Two things, one cache key: Liquid Network and LiteLLM

> **6 September 2026.** About 3,998 L-BTC (roughly $320 million) were created from nothing on Bitcoin's Liquid sidechain.

Liquid hides amounts and uses a mathematical proof that no money was invented. Checking a proof is slow, so nodes **remember proofs already checked**. The cache key was a hash over several fields of variable length, joined **without marking where one ends and the next begins**.

`"ab" + "c"` and `"a" + "bc"` give the same text, so they give the same key. An attacker could shape an invalid proof whose joined bytes equal those of a valid, already checked one. The node found the key in the cache and **skipped the check**.

[`mixups.py`](https://github.com/Harut8/system-design/blob/main/security/labs/mixups.py) shows it in a few lines:

```python
def key_joined(*fields):
    return hashlib.sha256(b"".join(fields)).hexdigest()

def key_framed(*fields):
    h = hashlib.sha256()
    for field in fields:
        h.update(len(field).to_bytes(8, "big") + field)  # the length marks where a field ends
    return h.hexdigest()
```

```
joined key accepts an unchecked pair: True
framed key accepts an unchecked pair: False
```

SHA-256 is fine here. The *input* was ambiguous. LiteLLM's version (§4) reached the same result by cutting instead of joining: `token[:20]`. And the Okta case in [chapter 08](08-passkeys-otp-and-login-flows.md) §9 lost the password behind a long username. **Three products, one sentence: two different things had the same key, and the key decided about trust.**

The patch had been merged on 2 September, but the running nodes didn't have it on the 6th. In open source, a merged fix is a public description of the bug. The time between merge and rollout belongs to the attacker, so prepare the release first.

**A rule for your own caches:** when a cached answer skips a security check, the key must contain *everything* the check looked at, in full, with separators or lengths. Permission caches also need the tenant and the user.

---

## 7. Coldcard, and what an audit does and doesn't tell you

Coldcard is a hardware wallet with a strong reputation. Its postmortem says that from March 2021 to July 2026 new wallets were generated with a **software** random generator instead of the hardware one. Estimated strength was around 40 bits on older models and 72 on newer ones, against 128 intended. About 1,779 BTC were reported stolen
(other counts are lower). A firmware update can't repair existing keys: owners had to move their money.

The cause was a build check. The project turned off a component's random generator by setting a flag to `0`, because it had its own. A library asked whether the flag was **defined**, not whether it was **on**:

```c
#define HW_RNG 0

#ifndef HW_RNG          /* wrong: it is defined. The build continues */
#error "no hardware RNG"
#endif

#if !HW_RNG             /* right: this stops the build */
#error "no hardware RNG"
#endif
```

The build then silently linked a fallback generator of the same name. The output looked random, every test passed, and reportedly **at least 15 security reviews** didn't notice. The hotfix makes the build *check which function was actually linked*.

Why didn't the reviews see it? The same question applies to Balancer ([chapter 13](13-money-banks-payments-and-crypto.md) §5), audited repeatedly, and to password managers with years of published audits before the 2026 study ([chapter 14](14-password-managers-and-secret-stores.md) §5).

| An audit typically covers | The bug was |
|---|---|
| The source code | In how the build combined it (Coldcard) |
| Each function against its description | In combining many correct-looking steps (Balancer) |
| The attacker model it was given | In a stronger attacker: a malicious server (password managers) |
| A version on a date | In what changed later |
| The files in scope | In the neighboring component everyone assumed was covered |

**How to read a published audit report**, yours or a vendor's:

1. **Scope and commit.** What was *excluded*? Is the version you use the one examined?
2. **Days spent.** Two people for one week and a million lines means samples.
3. **Attacker model.** Was a hostile server, administrator or dependency considered?
4. **Findings and their status.** "Accepted risk" is the most interesting category. A report without findings says little.
5. **Fixes re-checked?** By whom?
6. **The next question:** what would catch this if the auditors missed it?

Good examples to read in full are curl's [audit page](https://curl.se/docs/audits.html), which lists its reviews over the years, and the Trail of Bits analysis of Balancer in the sources. An audit is a photograph. Properties that must hold every day belong in **automated tests**: that this function is linked, that no sequence creates money, that this setting is refused.

---

## 8. Breaking the chain

| Control | Breaks |
|---|---|
| **Inventory of deployed images and nodes, searchable by component** | Slow response to all of these |
| **Supported versions only**, with an owner for each runtime | Node2Shell |
| **Nodes replaced on a schedule**, so a kernel patch is routine | Copy Fail |
| Seccomp: containers can't open `AF_ALG` and other rarely used interfaces | Copy Fail, CVE-2025-39964 |
| Untrusted code in a VM-level sandbox | All kernel bugs |
| **Egress limits**: the exploited process can't call home | Langflow, Node2Shell, LiteLLM |
| Few secrets in the process, each limited | LiteLLM |
| Gateways, dev servers and flow builders not on the internet | LiteLLM, Langflow, Vite |
| Release age for updates, **with a fast lane** for exploited flaws | Malicious packages, without delaying real fixes |

The last row holds a conflict: chapter 06 says *wait*, and this chapter says *hurry*. The rule that satisfies both: wait by default, and skip the wait when there is an advisory **you have read** for a version you run.

---

## 9. Detecting it

| Signal | For |
|---|---|
| Web server, database or model server starts a shell or a downloader | Node2Shell, Langflow |
| Process in a container opens an `AF_ALG` socket | Copy Fail. Few applications do this |
| Unprivileged process becomes root without `sudo` or a login | Kernel flaws in general |
| Database errors from the *authentication* path | Injection attempts as at LiteLLM |
| Provider API keys used from an unknown address | Stolen gateway |
| Crash loops in a service that parses outside data | Failed exploitation looks like instability |

The last is easily missed. A memory attack that fails crashes the process, and the orchestrator restarts it politely. **Restart counts are a security signal** for services that face the internet.

---

## 10. Check your own app

**1. What really runs?**

```bash
node -p 'process.version + "  brotli " + process.versions.brotli + "  openssl " + process.versions.openssl'
```

```bash
kubectl get nodes -o custom-columns='NODE:.metadata.name,KERNEL:.status.nodeInfo.kernelVersion,OS:.status.nodeInfo.osImage'
```

Run the first *inside* a production container. Your laptop's answer is a different one.

**2. Can your containers reach the crypto interface?** Inside a container:

```bash
python3 -c 'import socket; socket.socket(socket.AF_ALG, socket.SOCK_SEQPACKET); print("reachable")'
```

An error means it's blocked or not loaded. If it says `reachable` and nothing you run needs it (few things do), block it in the seccomp profile.

**3. Search your own code for this chapter's patterns:**

```bash
# Security checks that vanish with python -O
grep -rnE 'assert .*(auth|perm|allow|admin|trust|valid|role)' --include='*.py' --exclude-dir=tests .
```

```bash
# SQL built from strings, archives without a filter, shortened or joined keys
grep -rnE 'execute\(f["'"'"']|extractall\(|unpack_archive\(|token\[:|cache_key *= *f?["'"'"']' --include='*.py' .
```

**4. Ask of each AI or data tool you host** (gateway, flow builder, notebook, model server): is it reachable from the internet? Which keys does it hold? Who gets its advisories?

**5. Checklist**

- [ ] You can list all running copies of a component within an hour
- [ ] No runtime past its end of support
- [ ] Nodes are replaced at least monthly, and within days for an exploited kernel flaw
- [ ] Someone receives the security advisories of your ten most exposed dependencies ("Watch → Security alerts" on GitHub)
- [ ] Invalid credentials are tested as hard as valid ones
- [ ] Keys of security caches contain every input, in full
- [ ] Safety options have a test that proves the unsafe thing is refused
- [ ] Development servers aren't started with `--host` on shared networks
- [ ] After an exploited flaw you rotate as well as patch

**Fix in this order:** internal tools off the internet → unsupported runtimes → inventory → seccomp.

---

## 11. Anti-patterns

| Anti-pattern | Why it fails | Instead |
|---|---|---|
| "The scanner is green" | It reads one layer of six | Scan deployed images, track nodes |
| "It's in a container, so it's isolated" | Same kernel, same page cache | VM boundary for untrusted code |
| Waiting for a public exploit before patching | Langflow took about 20 hours, LiteLLM about 36 | Decide by exposure |
| Trusting an option by its name | vLLM, simple-git | Write a test for it |
| `assert user.is_admin` | Disappears with `-O` | `raise` |
| Fast lookup by the first N characters | Someone else has the same ones | Hash the whole value |
| "We were audited" | Which version, which attacker? | Section 7 |

---

## 12. Interview questions

**Q1. A flaw is announced in a compression library. `npm audit` is clean. Are you safe?**
Unknown. The runtime may contain its own copy. Check `process.versions`, base images and native modules in the deployed image, and see which services decompress outside data, including responses to outgoing calls.

**Q2. Why does a local privilege escalation in the kernel matter if nobody can log in to your servers?**
Because every bug that gives code execution in a container makes the attacker a local user. The kernel is shared, so it's the second link from one app to the whole node.

**Q3. What's wrong with `sha256(user + resource)` as a cache key for permissions?**
Fields of variable length run together, so different pairs give the same input. Add lengths or an unambiguous encoding. Include tenant and action, since the cached answer depends on them.

**Q4. A project had 15 audits and a fatal flaw for five years. Were the audits useless?**
No. They examined source code, and the flaw was in the build. Audits find many things within their scope and attacker model. Permanent properties need automated checks, here on the linked binary.

**Q5. You must wait seven days before installing new versions, and today a critical flaw is announced. What now?**
Use the exception path: read the advisory, confirm that you run an affected version, install exactly the fixed version, and record it. The waiting period protects against unknown malicious releases, and this one has a verifiable reason.

---

## Sources

- Copy Fail: [Microsoft](https://www.microsoft.com/en-us/security/blog/2026/05/01/cve-2026-31431-copy-fail-vulnerability-enables-linux-root-privilege-escalation/), [Ubuntu](https://ubuntu.com/blog/copy-fail-vulnerability-fixes-available)
- Kernel races: [CVE-2025-39964](https://nvd.nist.gov/vuln/detail/CVE-2025-39964), [CVE-2026-52910](https://nvd.nist.gov/vuln/detail/CVE-2026-52910), [Red Hat's notes on it](https://bugzilla.redhat.com/show_bug.cgi?id=2490779). IPsec: [CVE-2026-46300](https://nvd.nist.gov/vuln/detail/CVE-2026-46300)
- Node2Shell: [Akamai](https://www.akamai.com/blog/security-research/inside-node2shell-closer-look-cve-2026-111497), [Sysdig](https://www.sysdig.com/blog/node2shell-cve-2026-111497-detecting-the-node-js-brotli-rce), [Help Net Security](https://www.helpnetsecurity.com/2026/10/27/node2shell-broccoli2shell-vulnerability-cve-2026-111497/)
- LiteLLM: [GHSA-r75f-5x8p-qvmc](https://github.com/advisories/GHSA-r75f-5x8p-qvmc) (SQL injection), [CVE-2026-35030](https://nvd.nist.gov/vuln/detail/CVE-2026-35030) (cache key), [all advisories](https://github.com/BerriAI/litellm/security/advisories), [exploitation](https://thehackernews.com/2026/04/litellm-cve-2026-42208-sql-injection.html)
- Langflow: [GHSA-vwmf-pq79-vjvx](https://github.com/advisories/GHSA-vwmf-pq79-vjvx), [SecurityWeek](https://www.securityweek.com/critical-langflow-vulnerability-exploited-hours-after-public-disclosure/)
- vLLM: [CVE-2026-22807](https://nvd.nist.gov/vuln/detail/CVE-2026-22807), [CVE-2026-4944](https://access.redhat.com/security/cve/CVE-2026-4944), [CVE-2026-90553](https://osv.dev/vulnerability/CVE-2026-90553), [CVE-2026-41523](https://nvd.nist.gov/vuln/detail/CVE-2026-41523)
- LangChain: [GHSA-c67j-w6g6-q2cm](https://github.com/advisories/GHSA-c67j-w6g6-q2cm). simple-git: [GHSA-24pq-g7mp-w876](https://github.com/advisories/GHSA-24pq-g7mp-w876). fastcore: [GHSA-f27m-m9m6-cf77](https://github.com/advisories/GHSA-f27m-m9m6-cf77). Vite: [GHSA-p4f5-76q4-ffq7](https://github.com/advisories/GHSA-p4f5-76q4-ffq7)
- Liquid Network: [incident record](https://postmortem.io/incidents/blockstream--2026-09-06--liquid-network-rangeproof-cache-exploit/), [BlockSec](https://blocksec.com/blog/web3-security-liquid-network-symbiosis-exploits)
- Coldcard: [Coinkite's technical background](https://blog.coinkite.com/entropy-technical-backgrounder), [Block's analysis](https://engineering.block.xyz/blog/predictable-rng-fallback-and-32-bit-reseed-in-coldcard-firmware), [postmortem coverage](https://coinmarketcap.com/academy/article/coldcard-postmortem-software-rng-seeds)
