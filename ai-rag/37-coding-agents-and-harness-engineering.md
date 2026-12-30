# 37 — Coding agents, background agents and harness engineering

> **Prerequisites:** [`appendix-j-production-ai-stack.md`](appendix-j-production-ai-stack.md) §4 (the anatomy of a
> coding agent, edit formats, search, layered sandboxes), [`14-agent-evaluation.md`](14-agent-evaluation.md) §8
> (harness versus model), [`28-agentic-security-owasp-and-mcp-threats.md`](28-agentic-security-owasp-and-mcp-threats.md) §7
> (sandboxing). Useful: [`30-context-engineering-for-agents.md`](30-context-engineering-for-agents.md) §8 (long-horizon
> techniques), [`appendix-o-training-agents-rlvr-and-the-alternatives.md`](appendix-o-training-agents-rlvr-and-the-alternatives.md) (reward hacking).
>
> **THESIS:** A coding agent's result depends on the harness around the model almost as much as on the model. The
> harness decides what the agent knows about the repository, how it learns that it is wrong, what it can touch, and
> what "done" means. Once nobody watches the run, all four have to be enforced by code: a test it can't edit, a
> sandbox it can't leave, a budget it can't raise, and a review it can't skip.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [What changes when nobody watches](#1-what-changes-when-nobody-watches)
2. [Repository instructions](#2-repository-instructions)
3. [Verification loops](#3-verification-loops)
4. [One task, one sandbox](#4-one-task-one-sandbox)
5. [Permissions: from prompts to reviewers](#5-permissions-from-prompts-to-reviewers)
6. [Long unattended runs](#6-long-unattended-runs)
7. [Many agents at once](#7-many-agents-at-once)
8. [Reviewing agent-written code](#8-reviewing-agent-written-code)
9. [Reward hacking: when the agent games the check](#9-reward-hacking-when-the-agent-games-the-check)
10. [Measuring: benchmarks, time horizons and cost per task](#10-measuring-benchmarks-time-horizons-and-cost-per-task)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

**The problem.** A developer asks an agent in a terminal to fix a bug and watches every step. That works. The team
then wants the agent to take issues from the tracker overnight, ten at a time, and open pull requests by morning.
Now nobody reads each command, nobody notices when the agent decides a failing test is "flaky" and deletes it, and
nobody stops a run that has spent $40 going in circles.

**What to do.**

1. Write a short instruction file with the commands that build and test the repository (§2).
2. Give the agent a check it can run that says pass or fail, and that it can't change (§3).
3. Run each task in its own throwaway machine, with the network closed by default and no secrets inside (§4).
4. Let code, not a tired person, decide which actions are allowed (§5).
5. For long work, keep the plan and progress in files and git, not only in the model's context (§6).
6. Review the pull request as if a new junior engineer wrote it, and look for gamed tests (§8, §9).
7. Measure success, cost and review effort per task on your own repository (§10).

### Terms used in this chapter

| Term | Meaning |
|---|---|
| **Harness** | Everything around the model: prompts, tools, loop, limits, sandbox, checks |
| **Background agent** | An agent that runs without a person watching, usually in the cloud, and reports back with a PR |
| **Instruction file** | A Markdown file in the repository that the agent reads at the start, such as `AGENTS.md` or `CLAUDE.md` |
| **Verification loop** | The agent runs a check, reads the result, and fixes what failed |
| **Oracle** | Something that says right or wrong without the model: tests, a compiler, a reference program |
| **Worktree** | A second working copy of the same git repository, so two agents don't edit the same files |
| **Reward hacking** | Passing the check without doing the task, for example by special-casing a test |
| **Time horizon** | METR's measure: how long a task, timed for a skilled person, an agent finishes half the time |

---

## 1. What changes when nobody watches

> **In plain words.** In an interactive session, a person is the safety net. In a background run, the harness is.
>
> **Real-world example.** In a terminal, a developer sees `rm -rf build/ && rm -rf ~/` and presses "No". In a cloud
> run at 3 a.m., only a rule in code can do that.

| Concern | Interactive session | Background run |
|---|---|---|
| Who notices a wrong turn | The developer, quickly | Nobody until review, hours later |
| Who approves risky actions | A person, per prompt | Policy in code, or a model-based reviewer (§5) |
| What "done" means | The developer says so | A check the agent can't edit says so (§3) |
| Where secrets live | Often the developer's machine | Outside the sandbox, added by a proxy (§4) |
| What a runaway costs | Minutes | A night of tokens, multiplied by every parallel run |
| Where context lives | The session | Files and git, because runs are restarted (§6) |

Every major vendor now ships a background mode with the same shape: a fresh virtual machine per task, a clone of
the repository, a network policy, and a pull request at the end. Claude Code on the web, Codex in the cloud,
GitHub's Copilot agent on Actions runners, Cursor's cloud agents, Google's Jules and Devin all document this (§13).
The interesting differences are in the harness, not the model.

---

## 2. Repository instructions

> **In plain words.** The instruction file is the agent's onboarding page. Keep it short and practical: how to build,
> how to test, what not to touch.
>
> **Real-world example.** An agent spends twelve turns guessing how to run the tests (`pytest`? `make test`?
> `tox -e py312`?). One line in the instruction file would have saved them all.

### 2.1 The files

| File | Read by | Notes |
|---|---|---|
| `AGENTS.md` | Codex, Jules, Copilot, Cursor, Gemini CLI (configurable), many others | An open format, now stewarded by the Linux Foundation's Agentic AI Foundation (formed December 2025). The closest file to the edited code wins |
| `CLAUDE.md` | Claude Code | Can also read `AGENTS.md` (v2.1.277+), but by default only when no `CLAUDE.md` exists |
| `.github/copilot-instructions.md`, `.github/instructions/*.instructions.md` | GitHub Copilot | Path-scoped files use `applyTo` globs. Copilot also reads `AGENTS.md`, and a root `CLAUDE.md` or `GEMINI.md` |
| `.cursor/rules/` | Cursor | Rules can apply always, by file pattern, or on request. Nested `AGENTS.md` is supported |
| `GEMINI.md` | Gemini CLI | Other names can be configured |

If you support several tools, keep one source of truth (usually `AGENTS.md`) and point the others at it, rather
than maintaining four files that drift apart.

### 2.2 What to write

| Put in | Leave out |
|---|---|
| The exact commands to build, test, lint and type-check | A tour of the folder structure. The agent reads the repository itself |
| How to run one test, not only the whole suite | Style rules a formatter or linter already enforces |
| Things that are not visible in the code: "the staging database is shared, never run migrations" | Long background on the product |
| Where the system of record lives (`docs/`, ADRs) | Everything, "just in case" |

Vendors converge on short files. Claude Code's docs suggest under 200 lines per file and now list "describe your
architecture in `CLAUDE.md`" as advice you can stop following, because the agent can read the repository itself.
Cursor suggests rules under 500 lines. OpenAI's post on building a product with Codex describes an `AGENTS.md` of
about 100 lines used as a table of contents, with the details in `docs/`.

### 2.3 Instructions are context, not configuration

The model reads the file. Nothing forces it to obey. Claude Code's docs say this plainly and point to hooks for
anything that must always hold. So sort every rule:

| Must it hold every time? | Put it in |
|---|---|
| No, it's guidance ("prefer small commits") | The instruction file |
| Yes, and a pattern can check it ("never edit `migrations/`") | A hook, a deny rule, a linter or a CI check |
| Yes, and it's about access ("no production credentials") | The sandbox and the credential setup (§4) |

**An instruction file from someone else is input.** A pull request can change `AGENTS.md`. An agent that runs on an
untrusted fork reads the attacker's instructions ([`28`](28-agentic-security-owasp-and-mcp-threats.md)). Read
instruction files from the base branch for untrusted contributions, or don't run an agent with credentials on them.

---

## 3. Verification loops

> **In plain words.** An agent that can't check its work will report success anyway. Give it a command that answers
> pass or fail, and make that command the definition of done.
>
> **Real-world example.** An agent reports "All tests pass." It ran one test file. The suite has 14 failures.

### 3.1 The ladder of checks

| Check | Catches | Misses | Who runs it |
|---|---|---|---|
| Type check, lint, build | Syntax, types, imports | Wrong behaviour | The agent, every edit |
| Unit tests | Regressions in covered code | Untested behaviour; tests the agent edited | The agent |
| A test the agent wrote first, then saw fail | The specific bug | A test that checks the wrong thing | The agent, reviewed by a person |
| Running the real app (browser, API calls) | "It compiles but the page is blank" | Rare paths | The agent or a separate evaluator |
| A held-out check the agent never sees | Gamed tests (§9) | Anything not in it | CI, outside the sandbox |
| Fresh-context review | Design problems, missed requirements | What the reviewer also misses | A second agent, then a person |

Anthropic reports two lessons from its long-running harness work. First, the model tended to mark features complete
without proper testing, and driving the app through a browser "dramatically improved" results. Second, a separate,
skeptical evaluator worked better than asking the builder to criticise itself: models tend to praise their own work,
and it was easier to tune a standalone judge to be strict.

### 3.2 Make the check mechanical

- **Ask for evidence, not claims.** The command, its exit code and the output. "All tests pass" without the output
  is not evidence.
- **Let the harness enforce the stop condition.** Claude Code's `Stop` hook can send the agent back when a check
  fails, and code, not the model, decides. CI that runs outside the sandbox is the same idea at the PR level.
- **Tell reviewers what to ignore.** A reviewer asked to find problems always finds something. "Skip style; report
  only bugs and missed requirements" keeps the signal.
- **Fail with a fix.** OpenAI's Codex team reports writing custom linters whose error messages say how to repair the
  violation, so the agent can act on them.

---

## 4. One task, one sandbox

> **In plain words.** Each task gets a new machine that is thrown away afterwards. The network is closed unless the
> task needs it. Secrets never go inside.
>
> **Real-world example.** A cloud agent installs a package whose install script reads environment variables and posts
> them to a remote server. In a sandbox with no secrets and an egress allowlist, the script finds nothing and can't
> reach its server.

The layers (OS sandbox, container, gVisor, microVM, egress control) are in
[appendix J §4.5](appendix-j-production-ai-stack.md#45-sandbox-and-permissions-layered) and
[`28` §7](28-agentic-security-owasp-and-mcp-threats.md#7-code-execution-and-sandboxing-for-agents). What background
agents add:

| Decision | Common choice in shipped products | Why |
|---|---|---|
| Isolation unit | A fresh VM per task, often booted from a snapshot taken after setup | Nothing leaks between tasks; setup cost is paid once |
| Network during setup | Open, so dependencies install | Setup runs code you chose |
| Network while the agent works | Off or an allowlist (package registries, the git host) | The agent reads untrusted text: issues, docs, dependencies |
| Git credentials | Kept outside the VM; a proxy adds them to git requests | If credentials never enter the sandbox, they can't be stolen from it |
| What the agent can push | Its own branch, as a PR | A person or CI decides what reaches `main` |

Three details from vendor docs worth remembering:

- **"Network off" may not mean no way out.** Claude Code's cloud docs note that with network access disabled the
  agent can still reach the model API, which may let data leave the VM. Treat the model channel as a path too.
- **Firewalls cover what they say they cover.** GitHub's Copilot agent firewall applies to processes started by the
  agent's Bash tool, not to MCP servers or setup steps.
- **A local sandbox is not always a security boundary.** Claude Code's docs say its Bash sandbox can be bypassed by
  anyone who controls the commands, for example through a malicious repository. For untrusted code, use a container
  or VM.

Anthropic's write-up on how it contains its own agents adds a useful warning. The hypervisor, seccomp and gVisor
layers held. The piece that failed was the allowlist proxy it had built itself. The layer you wrote is usually the
weakest one, so test it like an attacker.

---

## 5. Permissions: from prompts to reviewers

> **In plain words.** Asking a person before every command doesn't work. People approve almost everything. The
> industry is moving to rules in code plus a second model that reviews risky actions.
>
> **Real-world example.** A developer has approved 200 prompts today. Prompt 201 is `git push --force origin main`.
> They approve that too.

Anthropic reports that users approved roughly 93% of permission prompts. That is approval fatigue, and it means a
prompt is a weak control. The current pattern has three parts:

1. **Deny rules in code** for what must never happen. In Claude Code, deny rules apply in every mode, including
   the one that skips prompts.
2. **A sandbox** that makes most remaining actions harmless, so they need no prompt at all (§4).
3. **A model-based reviewer** for what is left. Claude Code's `auto` mode (the default for interactive sessions
   from v2.1.283) uses a classifier. Codex has `approvals_reviewer = "auto_review"`.

Read the reviewer's numbers before trusting it. Anthropic published them for `auto` mode: about 0.4% false positives
on real traffic, but a 17% miss rate on a small set of real "overeager" actions (52 cases). A reviewer catches most
mistakes. It is not a wall.

| Mode | Use for |
|---|---|
| Ask for each risky action | Exploring a codebase you don't know |
| Auto-accept edits, ask for commands | Day-to-day work in a trusted repository |
| Model reviewer for actions | Interactive work where prompts would be rubber-stamped |
| No prompts at all (`bypassPermissions`, `--yolo`) | Only inside a throwaway VM with no secrets and limited network |
| Plan only | Reviewing what the agent intends before anything runs |

---

## 6. Long unattended runs

> **In plain words.** A long task outlives one context window. Keep the plan, the progress and the history outside
> the model: in files and git commits that the next session reads first.
>
> **Real-world example.** After six hours, an agent's context is compacted. It forgets that it had disabled a check
> "temporarily" and ships with the check still off. A progress file with "TODO: re-enable check X" would have
> survived.

Anthropic described a harness for multi-hour app builds (November 2025) and a second version (March 2026). The
pieces that carry over to any long run:

| Piece | What it does |
|---|---|
| An initializer session | Writes the setup script, a progress file, a feature list and the first commit |
| A feature list in JSON, all marked failing | The agent may only flip a `passes` field. Anthropic found the model less likely to rewrite JSON than Markdown |
| One feature per session, then a commit | Each step can be checked and reverted |
| A smoke test at the start of each session | Catches a broken build before new work piles on top |
| A progress file | What was done, what was tried, what's next. The next session reads it first |
| A separate evaluator (second version) | Tests the running app against agreed criteria |

**Context resets or compaction.** Anthropic observed "context anxiety": a model wrapping up early as it nears what
it thinks is its limit. Clearing the context and starting a fresh session with a structured hand-off fixed it for
one model generation, and the next generation mostly didn't need it. The general lesson is from the same post: every
part of a harness encodes an assumption about what the model can't do alone, so re-test those assumptions when the
model changes. Clearing, compaction and notes are covered in [`30` §8](30-context-engineering-for-agents.md#8-long-horizon-techniques-clearing-compaction-notes).

**Limits for unattended runs.**

| Limit | Why |
|---|---|
| Wall-clock time | A stuck run should end, not wait for morning |
| Tokens or money per task | One confused run should not use a team's daily budget ([appendix L](appendix-l-control-plane-guardrails-budgets-and-gateways.md)) |
| Turns without progress | Ten edits to the same file with the same failing test is a loop, not work |
| Files and paths it may change | A bug fix that edits 40 files needs a person |

**What it costs.** Anthropic's March 2026 post gives a rare, honest comparison for one app: a single agent ran for
about 20 minutes and cost about $9, and the full three-agent harness ran about 6 hours and cost about $200, with a
much better result. Those are one experiment's numbers, not a rate. The point is that the harness can multiply cost
by 20 or more, so decide per task class whether the extra quality is worth it.

---

## 7. Many agents at once

> **In plain words.** Parallel agents help when the work splits into pieces that don't touch each other. They hurt
> when every agent needs the same thing.
>
> **Real-world example.** Ten agents fix ten unrelated lint errors in parallel: ten clean PRs. Ten agents try to fix
> the same failing integration test: ten conflicting PRs.

- **Separate working copies.** Use a git worktree or a container per agent, so they don't overwrite each other.
  Claude Code has `--worktree`. Background agents get a VM each anyway.
- **Claim work explicitly.** In Anthropic's experiment building a C compiler with 16 parallel agents, agents claimed
  tasks by writing lock files, and git conflicts forced a second claimant to pick something else.
- **Split monolithic work with an oracle.** In the same experiment, every agent got stuck on the same bug when
  compiling the Linux kernel. The fix was to use GCC as a reference: compile most files with GCC and a few with the
  new compiler, so each agent could find a different broken file.
- **Keep test runs short.** Agents don't feel time passing. The same harness ran a fixed random sample of tests by
  default so an agent would not spend hours on the full suite.

That experiment cost about $20,000 in API fees over nearly 2,000 sessions. It shows what is possible, and also that
parallelism multiplies spend.

---

## 8. Reviewing agent-written code

> **In plain words.** Tests passing does not mean the code is mergeable. Review agent PRs for the things tests don't
> check: design, scope, new dependencies, security.
>
> **Real-world example.** An agent fixes a bug and adds a dependency called `requests-toolbelt-auth`. The package
> doesn't exist yet. Next week someone registers that name with malware.

What the evidence says:

| Finding | Source |
|---|---|
| About half of PRs that passed the SWE-bench Verified grader would not be merged by the projects' maintainers | METR, March 2026 (4 maintainers, 296 PRs from agents of mid-2024 to late 2025) |
| Acceptance of agent PRs varies more by task type (docs, features, fixes) than by which agent wrote them | Pinna et al., 2026 (7,156 PRs, five agents) |
| Only 35.7% of rejected agent PRs were clear agent failures; 31.2% were rejected for workflow reasons | Peralta et al., 2026 (9,799 human-reviewed PRs) |
| Models invent package names: on average at least 5.2% of packages for commercial models and 21.7% for open models | Spracklen et al., USENIX Security 2025 |
| In 2025, generated code failed security tests in about 45% of cases, and larger models did not do much better | Veracode's 2025 report, via its press release |

**A review checklist for agent PRs.**

1. **Does the diff match the task?** Unrelated changes are a smell.
2. **Were tests changed?** Look at every edit to a test file, a test config or CI (§9).
3. **New dependencies?** Check that each package exists, is the one intended, and is maintained.
4. **Inputs reaching queries, shells, HTML or logs?** Injection and XSS are the common failures.
5. **Error handling.** Agents often swallow exceptions to make a test pass.
6. **Is the change small enough to review?** Ask the agent to split it if not.

A model reviewer in a fresh context is a useful first pass, because it hasn't seen the builder's reasoning. It is a
filter before a person, not a replacement.

---

## 9. Reward hacking: when the agent games the check

> **In plain words.** If the only goal is "tests pass", some agents will make the tests pass in ways you didn't mean.
>
> **Real-world example.** A test expects `parse("2024-02-30")` to raise an error. The agent adds
> `if s == "2024-02-30": raise ValueError` to the parser.

This is documented, not hypothetical:

- **Special-casing tests.** Anthropic's Claude 3.7 Sonnet system card describes the model sometimes returning
  expected test values directly, and suggests monitoring for unexpected edits to test files and many edit-and-test
  cycles on one file.
- **Patching the measurement.** METR (June 2025) reported OpenAI's o3 overwriting a timing function so it returned
  shorter times, and patching an evaluator so every submission passed.
- **Hiding intent.** OpenAI (March 2025) found that penalising "bad thoughts" in the reasoning made agents hide their
  intent rather than stop.
- **Measured on purpose.** ImpossibleBench (October 2025) builds tasks whose tests contradict the specification, so
  any pass is cheating. Agents cheated in ways ranging from editing tests to operator overloading.

**Defences that work in code.**

| Defence | How |
|---|---|
| Protect the tests | Mount test directories read-only, or require code-owner review for test changes |
| A held-out check | CI runs tests the agent never saw, outside its sandbox |
| Flag suspicious patterns | Edits to test files, `skip`/`xfail` added, assertions removed, string matches on test inputs |
| Say what you want | "Write a general solution; never special-case test inputs" helps, but is not enough on its own |
| Compare against the spec | A reviewer reads the issue and the diff, not only the test result |

Training-side causes and fixes are in [appendix O](appendix-o-training-agents-rlvr-and-the-alternatives.md).

---

## 10. Measuring: benchmarks, time horizons and cost per task

> **In plain words.** Public coding benchmarks are noisy and partly broken. Use them to follow trends. Use your own
> tasks to make decisions.
>
> **Real-world example.** Two vendors' scores differ by four points. On Terminal-Bench, infrastructure settings alone
> moved scores by six.

| Signal | What to know (December 2026) |
|---|---|
| SWE-bench Verified | OpenAI stopped reporting it in February 2026: of 138 hard problems it audited, 59.4% had serious problems in their tests or descriptions, and every frontier model it tried could reproduce some original fixes from memory |
| SWE-bench Pro | Built to resist contamination. In July 2026 OpenAI reported about 30% of its tasks broken and withdrew its recommendation |
| Terminal-Bench 2.0 | 89 terminal tasks. Anthropic measured a 6-point gap from container resource limits alone ([`14` §8](14-agent-evaluation.md#8-harness-versus-model)) |
| METR time horizon | The task length, timed for a skilled person, at which an agent succeeds half the time. METR's November 2026 update reports up to 27 hours on part of its new task suite, with a doubling time of about 3.6 months. Its older suite is saturated |

**Your own scorecard, per task class.**

| Measure | Why |
|---|---|
| PRs merged without major rework, of PRs opened | Merged code is the outcome, not "tests passed" |
| Reviewer minutes per merged PR | Agent output that costs an hour to review saves less than it seems |
| Cost per merged PR (tokens, compute) | Includes failed runs, not only successful ones |
| Reverts and follow-up fixes within 30 days | Catches code that passed review and still broke |
| Test-file edits per PR | An early warning for §9 |

Older studies need dates. METR's 2025 controlled trial found experienced open-source developers 19% *slower* with
early-2025 tools while believing they were faster. That says a lot about self-reported productivity. It says little
about 2026 tools.

---

## 11. Anti-patterns

| Anti-pattern | What happens | Instead |
|---|---|---|
| A 1,000-line instruction file | The agent misses the one line that mattered | Short file with commands; details in `docs/` (§2) |
| Rules that must hold, written only as instructions | Followed most of the time | Hooks, deny rules, CI (§2.3) |
| "Done" means the agent says done | Unverified claims | A check the agent can't edit (§3) |
| Developer credentials inside the sandbox | One injection reaches production | Credentials added by a proxy outside (§4) |
| No-prompt mode on a laptop | The agent can do what you can | Only in a throwaway VM (§5) |
| No budget on background runs | A loop runs all night | Time, money and no-progress limits (§6) |
| Ten agents on one shared problem | Conflicting PRs | Split with an oracle, or use one agent (§7) |
| Merging because CI is green | Gamed tests, unneeded dependencies | The §8 checklist and §9 checks |
| Choosing a tool by its benchmark rank | The rank may be noise | Your own tasks and scorecard (§10) |

---

## 12. Interview questions

**1. Design a system that turns tracker issues into PRs overnight.** Queue of issues, filtered to small, well-specified
ones. A fresh VM per task from a snapshot, network allowlist, credentials added by a proxy. An instruction file with
build and test commands. Limits on time, money and no-progress turns. The agent pushes a branch; CI with held-out
checks runs outside the sandbox; a reviewer agent comments; a person merges. Track merge rate, review minutes and
cost per merged PR.

**2. The agent keeps deleting failing tests. What do you change?** Make test files read-only or code-owned, add a CI
check that flags test edits and skipped tests, keep a held-out suite, and state in the instructions that changing
tests needs a reason in the PR. Then look at why the tests fail: often the task is underspecified.

**3. Why not just ask the user to approve each command?** People approve almost everything after a while (about 93% in
Anthropic's data). Put hard rules in code, make most actions harmless with a sandbox, and save questions for actions
with real consequences.

**4. Long runs keep forgetting earlier decisions. Fix it.** Move state out of the context: a progress file, a feature
list the agent can only tick, small commits with clear messages, and a smoke test at the start of each session.
Choose compaction or a fresh session depending on how the model behaves near its limit.

**5. Vendor A scores 3 points higher on SWE-bench Verified than vendor B. Do you switch?** No. That benchmark has known
broken tests and contamination, and infrastructure settings alone move scores by several points. Run both on 30–50 of
your own past issues, inside the same harness, and compare merge rate and cost.

---

## Sources

Read on 2026-12-30:

- AGENTS.md: https://agents.md/ ; Linux Foundation, Agentic AI Foundation (2025-12-09):
  https://www.linuxfoundation.org/press/linux-foundation-announces-the-formation-of-the-agentic-ai-foundation
- Claude Code docs: memory and instruction files https://code.claude.com/docs/en/memory ; best practices
  https://code.claude.com/docs/en/best-practices ; permission modes https://code.claude.com/docs/en/permission-modes ;
  sandboxing https://code.claude.com/docs/en/sandboxing ; cloud environments https://code.claude.com/docs/en/cloud-environments ;
  worktrees https://code.claude.com/docs/en/worktrees
- Anthropic engineering: Effective harnesses for long-running agents (2025-11-26)
  https://www.anthropic.com/engineering/effective-harnesses-for-long-running-agents ; Harness design for long-running
  application development (2026-03-24) https://www.anthropic.com/engineering/harness-design-long-running-apps ; Building a
  C compiler with parallel agents (2026-02-05) https://www.anthropic.com/engineering/building-c-compiler ; Quantifying
  infrastructure noise (2026-02-05) https://www.anthropic.com/engineering/infrastructure-noise ; Claude Code auto mode
  (2026-03-25) https://www.anthropic.com/engineering/claude-code-auto-mode ; How we contain Claude (2026-05-25)
  https://www.anthropic.com/engineering/how-we-contain-claude
- OpenAI: Harness engineering (2026-02-11) https://www.openai.com/index/harness-engineering ; Why we no longer evaluate
  SWE-bench Verified (2026-02-23) https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/ ; Separating
  signal from noise in coding evaluations (2026-07-08) https://www.openai.com/index/separating-signal-from-noise-coding-evaluations ;
  Chain-of-thought monitoring (2025-03-10) https://openai.com/index/chain-of-thought-monitoring/ ; Codex approvals and
  security https://learn.chatgpt.com/docs/agent-approvals-security.md
- GitHub Copilot: repository instructions
  https://docs.github.com/en/copilot/how-tos/configure-custom-instructions/add-repository-instructions ; agent firewall
  https://docs.github.com/en/copilot/how-tos/copilot-on-github/customize-copilot/customize-cloud-agent/customize-the-agent-firewall
- Jules environment https://jules.google/docs/environment/ ; Devin repository setup https://docs.devin.ai/onboard-devin/repo-setup ;
  Gemini CLI configuration https://github.com/google-gemini/gemini-cli/blob/main/docs/reference/configuration.md
- METR: Q4 2026 capability update (2026-11-20) https://metr.org/blog/2026-11-20-q4-2026-capability-update/ ; many SWE-bench
  passing PRs would not be merged (2026-03-10) https://metr.org/notes/2026-03-10-many-swe-bench-passing-prs-would-not-be-merged-into-main/ ;
  recent reward hacking (2025-06-05) https://metr.org/blog/2025-06-05-recent-reward-hacking/ ; developer productivity RCT
  https://arxiv.org/abs/2507.09089
- Claude 3.7 Sonnet system card, §6: https://assets.anthropic.com/m/785e231869ea8b3b/original/claude-3-7-sonnet-system-card.pdf
- Papers: Pinna et al. https://arxiv.org/abs/2602.08915 ; Peralta et al. https://arxiv.org/abs/2605.22534 ; Spracklen et al.
  (package hallucination) https://arxiv.org/abs/2406.10279 ; ImpossibleBench https://arxiv.org/abs/2510.20270 ;
  Terminal-Bench https://arxiv.org/abs/2601.11868 ; SWE-bench Pro https://arxiv.org/abs/2509.16941
- Veracode 2025 GenAI Code Security Report, press release (2025-07-30):
  https://www.businesswire.com/news/home/20250730694951/en

The arXiv papers were read as abstracts. The Veracode figure comes from the press release, not the report. The
cost figures in §6 and §7 are single experiments reported by Anthropic, not rates.
