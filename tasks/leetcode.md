## System Design Task: Online Judge (LeetCode)

### Problem Statement

Design an online coding judge like LeetCode. Users read a problem, write code in one of 20
languages, run it against sample tests, submit it against hidden tests, and see the verdict.
Weekly contests bring 100,000 people who all submit in the same 90 minutes, with a live
leaderboard.

The question tests **running untrusted code safely at scale**: sandboxing, a job queue with
bursty load, resource limits, and returning results to a waiting browser. The same pattern now
appears in AI agent platforms that execute model-written code.

---

### Functional Requirements

1. Browse problems; view statement, examples and a code template per language.
2. "Run" code against sample tests and "Submit" against hidden tests.
3. Get a verdict: accepted, wrong answer, time limit, memory limit, runtime error, compile error.
4. Contests: timed, with a live leaderboard ranked by solved count and penalty time.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Normal load | 1M submissions/day |
| Contest load | 100K participants, ~1M submissions in 90 minutes; statement reads spike at the start, submissions peak after the easy problem and near the end |
| Verdict latency | p95 under 5 s outside contests, under 15 s during contests |
| Isolation | User code can never read other users' code, hidden tests, or reach the network or host |
| Fairness | Time limits are measured the same way for every run |

### Out of Scope

Problem authoring tools, discussion forums, paid course content.

---

### What You Should Deliver

1. Requirements, numbers (including sandbox capacity), API.
2. Data model for problems, tests and submissions.
3. High-level design.
4. Deep dives:
   - Sandboxing: containers vs gVisor vs microVMs, and the limits you enforce
   - The judging queue and autoscaling for contest bursts
   - Returning results to the browser (polling vs SSE vs WebSocket)
   - Contest leaderboard
5. Failure handling, cheating, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/leetcode-design.md) · [Job scheduler](job-scheduler.md) · [Leaderboard](leaderboard.md) · [Tool platform (sandboxes)](tool-platform.md) · [Linux primitives for containers](../kubernetes/00-linux-primitives-for-containers.md) · [Load control](../distributed-systems/34-adaptive-load-control-and-backpressure.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. Someone submits `while(true) fork()`. *(Process count limits via cgroups pids controller; wall-clock and CPU time limits; kill the sandbox.)*
2. Traffic jumps 20× at contest start. *(Statements served from CDN/cache and released at start time; pre-warmed sandbox pool and priority queue for the submission waves that follow; autoscale ahead of the scheduled start.)*
3. The same solution passes on one run and times out on the next. *(Dedicated CPU per run, CPU time instead of wall time, calibrated limits per language.)*
4. Users try to read hidden test files from inside the sandbox. *(Tests are piped through stdin by the runner, never mounted where user code can list them.)*
5. Run code produced by an AI agent instead of a person. *(Same sandbox, plus network egress control and longer-lived sessions.)*

**Must answer (security, privacy, operations):**

- Why a plain Docker container is not enough isolation for hostile code, and what you add
- Plagiarism detection in contests
- What you log about user code, and who can see it

**Phase it (MVP → Growth → Scale):** MVP: a queue and worker VMs that run each submission in a locked-down container. Growth: gVisor or microVM sandboxes, per-language warm pools, result push via SSE, contest leaderboard in Redis. Scale: scheduled pre-scaling for contests, priority queues, multi-region judge pools, plagiarism checks.

Score yourself with the [rubric](README.md#scoring-rubric).
