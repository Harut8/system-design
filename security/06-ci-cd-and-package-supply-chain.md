# 06 — CI/CD and package supply-chain chains

> **Prerequisites:** [`00-thinking-in-attack-chains.md`](00-thinking-in-attack-chains.md),
> [`identity/12`](../identity/12-workload-and-service-identity.md) §5 (OIDC from CI to cloud).
> **Feeds into:** [`kubernetes/27`](../kubernetes/27-supply-chain-security.md) (signing, SBOMs and SLSA in depth),
> [`10-ai-agents-and-developer-machines.md`](10-ai-agents-and-developer-machines.md).
>
> **THESIS:** your build system runs other people's code, on purpose, while holding the credentials to ship yours. That makes it
> the best-placed machine in the company to attack. From 2025 the attacks became **self-propagating**: one stolen token publishes a package,
> whose install steals the next token. Signatures and provenance don't stop this when the genuine pipeline is what was hijacked. What
> does is keeping untrusted code and publishing credentials from ever sharing a run.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [What a CI job holds](#1-what-a-ci-job-holds)
2. [Four ways in](#2-four-ways-in)
3. [Case study: SpotBugs to tj-actions, 2024–2025](#3-case-study-spotbugs-to-tj-actions-20242025)
4. [Case study: TanStack, May 2026](#4-case-study-tanstack-may-2026)
5. [Case study: Trivy to LiteLLM, March 2026](#5-case-study-trivy-to-litellm-march-2026)
6. [Worms: Shai-Hulud and after](#6-worms-shai-hulud-and-after)
7. [What provenance does and doesn't prove](#7-what-provenance-does-and-doesnt-prove)
8. [Breaking the chain: as a consumer](#8-breaking-the-chain-as-a-consumer)
9. [Breaking the chain: as a publisher](#9-breaking-the-chain-as-a-publisher)
10. [Detecting it](#10-detecting-it)
11. [Check your own app](#11-check-your-own-app)
12. [Anti-patterns](#12-anti-patterns)
13. [Interview questions](#13-interview-questions)
14. [Sources](#sources)

---

## Start here — the whole chapter in plain words

Your code is built by a robot. The robot downloads hundreds of parts made by strangers and runs many of them during assembly. It also carries the keys to your
shop, because it delivers the finished product.

If one stranger is malicious, or was robbed last night, their part runs next to your keys. It takes them and puts something in *your* product, and now
you are the stranger who infects the next shop.

The defenses follow from the picture. Don't accept parts that were made an hour ago. Don't let parts run during unpacking. And have one robot do assembly with no
keys, and another deliver while running nobody else's code.

---

## 1. What a CI job holds

| Held by the job | Reachable by |
|---|---|
| Repository token (`GITHUB_TOKEN`), sometimes with write access | Any step in the job |
| Secrets passed to the job | Any step, through the environment or **the runner's memory** |
| The ability to request an OIDC token, if `id-token: write` | Any step in the job |
| Build cache, shared across workflows | Later runs, including the release |
| The artifact being built | Every step before signing |

"Any step" includes each third-party action and each package's install script. Log masking is no defense: both tj-actions and TanStack payloads read credentials **from the runner
process's memory**.

---

## 2. Four ways in

**1. Untrusted code in a trusted context ("pwn request").** A workflow triggered by `pull_request_target` runs in the base repository's context, with its secrets. If it checks out and builds
the pull request's code, any stranger with a GitHub account runs code next to those secrets.

**2. Untrusted text in a script.** Expressions are pasted into the shell script before the shell sees it:

```yaml
- run: echo "Checking ${{ github.event.pull_request.title }}"   # a title can contain shell syntax
```

```yaml
- env:
    TITLE: ${{ github.event.pull_request.title }}               # data stays data
  run: echo "Checking $TITLE"
```

This was the entry point in the August 2025 Nx compromise: a workflow that validated pull request *titles*.

**3. A dependency that changed underneath you.** `uses: some/action@v4` is a movable tag. Whoever controls that repository decides what `v4` means today. The same goes for any version range in a package manifest without a lockfile.

**4. A name that isn't what you think.** Typosquatting, dependency confusion (a public package with your private package's name), and a recent variant: **names invented by AI models**. A USENIX Security 2025 study of 576,000 generated
code samples found that about 20% of recommended packages didn't exist, and 43% of the invented names came back every time the same prompt was repeated. That is predictable enough to register in advance.

---

## 3. Case study: SpotBugs to tj-actions, 2024–2025

As reconstructed by Palo Alto Networks' Unit 42:

```
late Nov 2024   a SpotBugs maintainer adds a personal access token to a workflow
6 Dec 2024      a malicious PR abuses a pull_request_target workflow and takes that token
Mar 2025        the token is used to invite an account into SpotBugs, which obtains
                a reviewdog maintainer's token
11 Mar 2025     reviewdog/action-setup@v1 is repointed to a malicious commit
                └─ used by tj-actions/eslint-changed-files
                       └─ used by tj-actions/changed-files: its bot token is stolen
14 Mar 2025     tags of tj-actions/changed-files, used by over 23,000 repositories,
                are repointed; the payload prints secrets into build logs
```

The apparent original target was one repository, `coinbase/agentkit`. Coinbase said that attempt didn't succeed. The mass compromise came after.

- **Five projects, one path.** No victim could see the whole chain, and the first token had been stolen three months earlier.
- **Transitive actions.** Repositories that used `changed-files` had never heard of `reviewdog`. Pinning the action you call doesn't pin the actions *it* calls, unless it pins them too.
- **Public logs were the exfiltration channel.** No connection to an attacker's server was needed for public repositories.
- **SHA-pinned users weren't affected** by the retargeted tags, unless they updated their pin during the window (14–15 March).

---

## 4. Case study: TanStack, May 2026

> **On 11 May 2026, between 19:20 and 19:26 UTC, 84 malicious versions of 42 `@tanstack/*` packages were published to npm.** No npm token was stolen. The publish workflow itself wasn't modified. The malicious
> versions carried **valid provenance**.

According to the project's postmortem, three individually known weaknesses were joined:

| Link | Weakness | Capability gained |
|---|---|---|
| 1 | A `pull_request_target` workflow ran code from a fork | Execution in the base repository's context |
| 2 | The GitHub Actions **cache is shared** between that context and the main branch | A poisoned entry that a *later, trusted* run would restore |
| 3 | The release workflow restored the cache while able to request an OIDC token | Attacker's code read the token from runner memory and published as the project |

The first workflow may have looked safe: it had no publishing secrets. **The cache was the bridge** between the untrusted run and the trusted one. When you review a workflow, ask what it can *write* that something else will *read*: caches, artifacts, container layers,
branches.

An outside researcher noticed the bad versions in roughly 20 to 26 minutes. Deprecation of the full set took about 1 h 43 min, and removal of the last ones about 4 h 35 min. These numbers are the case for a **cooldown** (§8): anyone who waited one day before
installing new versions wasn't affected.

GitHub has since closed part of this path. Since June 2026, untrusted triggers get read-only cache tokens, and it announced that public repositories would block `pull_request_target` by default from 2 December 2026 unless a policy allows it. Self-hosted runners, other
CI systems and workflows that opt out still need the reasoning above.

---

## 5. Case study: Trivy to LiteLLM, March 2026

> A **vulnerability scanner** was the carrier.

Attackers got into Aqua Security's GitHub environment around the end of February 2026. Aqua rotated credentials, but not all of them at one time. On 19 March the attackers used what still worked to repoint 76 of 77 version tags of `trivy-action` (reports vary by one) to a credential stealer.
Projects that ran the scanner in CI ran the stealer. One was LiteLLM, a widely used LLM gateway: malicious versions 1.82.7 and 1.82.8 appeared on PyPI days later, published with a token exposed through that Trivy step. The exposure was short: about three hours for the malicious Trivy binary and twelve for the action's tags. Aqua's advisory lists `trivy-action` 0.35.0 and `setup-trivy` 0.2.6 as safe.

- **Security tools need the least privilege, not the most.** A scanner needs to read files. It was running in jobs that held publishing tokens.
- **Partial rotation is no rotation.** If the intruder keeps one credential, they can watch you replace the rest. Aqua said its first rotation wasn't atomic. Order and completeness are covered in [chapter 12](12-breaking-the-chain.md) §6.
- **What held:** releases protected by GitHub's *immutable releases* couldn't be altered.

---

## 6. Worms: Shai-Hulud and after

From September 2025 the pattern was automated. A **worm** in an npm package runs on install, collects npm, GitHub and cloud credentials, and uses any npm token it finds to publish infected versions of *that* maintainer's packages.

| Wave | Notable change |
|---|---|
| Shai-Hulud, September 2025 | Self-replication through stolen npm tokens |
| Shai-Hulud 2.0, November 2025 | Moved to `preinstall`, so it runs even when the installation later fails. 796 packages by Datadog's count. Registered victims' machines as **self-hosted runners** to keep access |
| "Mini Shai-Hulud", 2026 (including TanStack) | Stopped needing stored tokens: used OIDC from inside the pipeline |

The same credentials also travel by other vehicles. Three from 2026:

| Case | Vehicle | What it shows |
|---|---|---|
| **axios**, 31 March | The maintainer was invited to a fake Slack workspace and installed a "fix" that was a remote-control tool. Versions 1.14.1 and 0.30.4 then pulled in a new dependency with an install script | Live for only two to three hours: a release delay skips it. A **new transitive dependency in a patch release** deserves an alert |
| **Bitwarden CLI**, 22 April | The npm publishing path of a security tool | [Chapter 14](14-password-managers-and-secret-stores.md) §4 |
| **GitHub itself**, 18 May | A poisoned **Nx Console editor extension** took one employee's command-line token. About 4,300 internal repositories were copied within hours, and secrets extracted from 11 of them | Editor extensions update themselves and belong on the same list as packages. One person's token could read everything |

Each wave adapted to the previous defense. Removing long-lived tokens is right, and it moved the attack to the place where short-lived ones are issued.

---

## 7. What provenance does and doesn't prove

Provenance (SLSA attestations, `npm` provenance, Sigstore) proves **which workflow in which repository built this artifact from which commit**. That defeats an attacker who stole a publishing token and publishes from a laptop.

It doesn't prove the build was benign. In the TanStack case the statement was *true*: the real workflow did build it, after its inputs had been poisoned. Read provenance as an answer to "where", never "is it safe".

It's still worth having. A package that always had provenance and suddenly lacks it is a strong alarm, and pnpm can enforce exactly that by refusing a drop in trust level.

---

## 8. Breaking the chain: as a consumer

**1. Cooldown.** Don't install versions published in the last day or more. Most malicious releases are found within hours. pnpm 11 defaults to one day:

```yaml
# pnpm-workspace.yaml: three days, in minutes
minimumReleaseAge: 4320
```

`uv` has `exclude-newer`, and Renovate has `minimumReleaseAge`. Allow an exception path for urgent security fixes, or the cooldown works against you in the week of a React2Shell.

**2. No install scripts by default.** pnpm requires approval per package, and npm 12 moves to default-deny. On older npm: `npm ci --ignore-scripts`. This removes the easiest trigger. Code can still run when the package is *imported*, in tests or in production.

**3. Lockfiles, installed strictly:** `npm ci`, `pnpm install --frozen-lockfile`, `uv sync --locked`.

**4. Pin actions to a full commit SHA**, with a bot to update them:

```yaml
- uses: actions/checkout@<40-character commit SHA>  # v6.0.0
```

**5. Separate jobs by trust.** Installing and testing happens in a job without secrets. Deploying happens in another that runs no third-party code beyond the deployment tool.

**6. Restrict runner egress.** StepSecurity noticed the tj-actions attack because a runner connected to an unexpected host.

---

## 9. Breaking the chain: as a publisher

A release workflow with a clean trust boundary:

```yaml
name: release
on:
  push:
    tags: ["v*"]
permissions: {}                       # nothing by default
jobs:
  build:
    runs-on: ubuntu-latest
    permissions: { contents: read }
    steps:
      - uses: actions/checkout@<sha>
        with: { persist-credentials: false }
      - run: npm ci --ignore-scripts  # no cache restored in a release build
      - run: npm test && npm pack
      - uses: actions/upload-artifact@<sha>
        with: { name: pkg, path: "*.tgz" }
  publish:
    needs: build
    runs-on: ubuntu-latest
    environment: npm                  # requires a human approval
    permissions: { id-token: write }  # only this job can mint a publishing token
    steps:
      - uses: actions/download-artifact@<sha>
        with: { name: pkg }
      - run: npm publish ./*.tgz
```

- **The job that can publish runs none of your dependencies.** It downloads one file and uploads it.
- **No cache in the release path.** It costs a minute and removes the bridge from §4.
- **Trusted publishing (OIDC)** instead of stored tokens. Then disable token publishing for the package entirely, or the old path stays open.
- **A human approval** on the environment, or npm's staged publishing, where CI stages a release and a maintainer approves it with 2FA.
- The build job can still be poisoned through dependencies. This design limits that to *this package's contents*, and leaves the attacker without a credential to spread with.

Also: read-only default `GITHUB_TOKEN`; no personal access tokens in workflows; ephemeral self-hosted runners, never on public repositories; `CODEOWNERS` on `.github/`. The linter [zizmor](https://github.com/zizmorcore/zizmor) finds most of the issues in this chapter automatically.

---

## 10. Detecting it

- **Publication without a matching release.** Compare registry versions with git tags on a schedule. It's easy and rarely done.
- **New self-hosted runners, deploy keys, or repositories** in your organization's audit log.
- **Runner connecting to a new destination.**
- **OIDC tokens exchanged outside release times**, or from an unexpected workflow.
- **Who installed it?** Be able to answer "which builds and laptops installed version X between 19:20 and 22:00?" from lockfile history, registry proxy logs or EDR. A registry proxy makes this a single query.

---

## 11. Check your own app

**Where it appears.** Any repository with CI and dependencies.

```bash
# Actions that aren't pinned to a commit
grep -rnE "uses: *[^ ]+@" .github/workflows/ | grep -vE "@[0-9a-f]{40}|uses: *\./"
# Workflows that run with secrets on input from strangers
grep -rlE "pull_request_target|workflow_run|issue_comment|issues:" .github/workflows/
# Outside text placed directly in a script
grep -rnE "\$\{\{ *github\.(event\.(issue|pull_request|comment|review|head_commit)|head_ref)" .github/workflows/
```

[`zizmor`](https://github.com/zizmorcore/zizmor) checks these and much more, and runs in seconds.

- [ ] For each workflow: which secrets can *any step* read? Would you give them to the authors of every action in that job?
- [ ] Do CI installs use the lockfile (`npm ci`, `uv sync --locked`)? Are install scripts off by default?
- [ ] Is there a minimum release age, and is there a way around it for urgent fixes?
- [ ] Which long-lived publishing tokens exist? Can OIDC replace them?
- [ ] Is the default `GITHUB_TOKEN` read-only for the organization?
- [ ] Exercise: "package X version Y was malicious yesterday, 14:00–17:00." How long until you know which builds and laptops installed it?

**Fix in this order:** release age, read-only token, pinning, scripts off, OIDC, then separate jobs so that tests never share a runner with publishing rights.

---

## 12. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| `pull_request_target` + checkout of PR code | Strangers run code beside your secrets | `pull_request`; label or comment in a separate job with no code |
| `${{ github.event.* }}` inside `run:` | Shell injection from a title or branch name | Pass through `env:` |
| One workflow that installs, tests and publishes | Any dependency can publish as you | Separate jobs, artifact handoff |
| Shared cache in release builds | Poisoned by a less trusted run | Clean release builds |
| Auto-merge of dependency updates with no delay | You're in the first hour's victims | Cooldown, then auto-merge |
| "It has provenance, so it's safe" | True statement about a poisoned build | Combine with cooldown and diff review |
| Rotating only the credential you know leaked | They come back with another | Rotate everything the job could read |

---

## 13. Interview questions

**Q1. Why is `pull_request_target` dangerous and `pull_request` not?**
For forks, `pull_request` runs with a read-only token and no secrets. `pull_request_target` runs in the base repository's context, with secrets. It is meant for labelling and commenting, and becomes dangerous as soon as it executes anything from the PR.

**Q2. You adopted trusted publishing and have no npm tokens. Are you safe from worms?**
Safer: there's no token on laptops to steal. But any code in a job with `id-token: write` can mint one. Isolate that job from dependencies and caches, and require approval.

**Q3. Is pinning to a SHA enough?**
It stops retargeted tags. It doesn't cover actions called by that action, code downloaded at run time, or a SHA that was already malicious when you pinned it.

**Q4. How would you limit the harm from a malicious version published right now?**
A cooldown means we don't install it. Without install scripts it doesn't run at install. If it runs in CI, that job has no secrets and limited egress. Each layer is independent.

---

## Sources

- Aqua Security, *Trivy ecosystem supply chain compromise*, GHSA-69fq-xp46-6x23: https://github.com/aquasecurity/trivy/security/advisories/GHSA-69fq-xp46-6x23
- TanStack, *Postmortem: npm supply-chain compromise*: https://tanstack.com/blog/npm-supply-chain-compromise-postmortem
- Unit 42, *GitHub Actions Supply Chain Attack*: https://unit42.paloaltonetworks.com/github-actions-supply-chain-attack/
- GitHub Advisory GHSA-mrrh-fwg8-r2c3 (CVE-2025-30066): https://github.com/advisories/GHSA-mrrh-fwg8-r2c3
- Nx, *S1ngularity postmortem*: https://nx.dev/blog/s1ngularity-postmortem
- LiteLLM incident timeline: https://github.com/BerriAI/litellm/issues/24518
- axios: https://openwall.com/lists/oss-security/2026/04/08/5 and https://securitylabs.datadoghq.com/articles/axios-npm-supply-chain-compromise
- GitHub, May 2026: https://www.bleepingcomputer.com/news/security/github-says-hackers-breached-4-300-internal-repos-in-may-incident/
- Datadog Security Labs, *Shai-Hulud 2.0*: https://securitylabs.datadoghq.com/articles/shai-hulud-2.0-npm-worm/
- GitHub Docs, *Securely using pull_request_target*: https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target
- GitHub Changelog, *Read-only Actions cache for untrusted triggers*: https://github.blog/changelog/2026-06-26-read-only-actions-cache-for-untrusted-triggers/
- GitHub Changelog, *pull_request_target blocked by default December 2*: https://github.blog/changelog/2026-11-02-pull_request_target-blocked-by-default-december-2/
- npm, *Trusted publishing*: https://docs.npmjs.com/trusted-publishers/
- pnpm, *Mitigating supply chain attacks*: https://pnpm.io/supply-chain-security
- Spracklen et al., *We Have a Package for You!* (USENIX Security 2025): https://www.usenix.org/publications/loginonline/we-have-package-you-comprehensive-analysis-package-hallucinations-code
