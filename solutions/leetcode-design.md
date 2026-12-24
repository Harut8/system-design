# Online Judge (LeetCode): Design Document

An interview-length design for the [online judge task](../tasks/leetcode.md). The pattern is
**running untrusted code safely, at bursty scale**: a sandbox you trust, a queue that absorbs
contest spikes, and results pushed back to a waiting user.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Contest start | 100K users open the statements at t=0 | A read spike, not a judging spike: statements are published at start time and served from CDN/cache. |
| Contest submissions | 1M in 90 min ≈ 185/s average; peaks of ~1,000/s once the easy problem is solved (first ~10 min) and in the last minutes | The judge fleet is sized for the burst, not the average. |
| Time per submission | ~2 s of CPU across all hidden tests (limits are per test) | At 1,000/s × 2 s, ~2,000 sandboxes busy at once, say ~2,500 cores with headroom. |
| Normal load | 1M/day ≈ 12/s | The fleet scales down ~15× from the contest average (~80× from the peak) between contests; contests are scheduled, so scaling up can happen ahead of time. |
| Results latency | < 15 s in contests | Queue wait must stay short; priority for contest submissions. |

---

## 2. API

```text
GET  /problems/{slug}                               statement, examples, templates
POST /problems/{slug}/run       {lang, code}        → {run_id}        sample tests only
POST /problems/{slug}/submit    {lang, code, contest_id?}  Idempotency-Key → {submission_id}
GET  /submissions/{id}                              status + verdict
GET  /submissions/{id}/events                       SSE: queued → running → test 12/80 → verdict
GET  /contests/{id}/leaderboard?page=
```

---

## 3. Data model

```text
problems     (problem_id, slug, statement, limits per language, test_set_version)
tests        object storage: tests/{problem_id}/{version}/{n}.in, .out  (only runners can read)
submissions  (submission_id PK, user_id, problem_id, contest_id?, lang, code_ref, status, verdict,
              runtime_ms, memory_kb, lease_token, created_at)   created_at = received time
contest_scores Redis sorted set per contest + durable table (user, solved, penalty, last_accepted_at)
```

---

## 4. High-level design

```text
 Browser ─submit─▶ API ─▶ submissions DB (status=queued) ─▶ Queue (priority: contest > submit > run)
    ▲                                                              │ lease
    │ SSE / poll                                                   ▼
    │                                               ┌──────────────────────────────────┐
    └───────── status events ◀── Redis pub/sub ◀────│ Judge workers (autoscaled)       │
                                                    │  pull job → pick warm sandbox    │
                                                    │  compile in sandbox → stream     │
                                                    │  each input in → check outside   │
                                                    └──────────────┬───────────────────┘
                                                                   │ verdict
                                                                   ▼
                                       submissions DB ──▶ contest scorer ──▶ Redis leaderboard
```

---

## 5. Deep dives

### 5.1 Sandboxing

Treat every submission as hostile. Layers:

| Layer | What it gives | Gaps |
|---|---|---|
| Plain container (namespaces + cgroups) | Separate filesystem view, process tree, resource limits | Shares the host kernel; a kernel bug is a host escape |
| + seccomp, no capabilities, read-only rootfs, no network | Cuts most of the syscall surface | Still the host kernel |
| **gVisor** | A user-space kernel intercepts syscalls; host kernel exposure is small | Some syscall overhead; a few runtimes behave differently |
| **MicroVM (Firecracker)** | Hardware virtualization boundary per sandbox, boots in ~100-200 ms | More memory per sandbox; needs pooling |

**Choice:** gVisor or Firecracker microVMs, with seccomp, an empty network namespace (loopback
only; for Firecracker, no virtio-net device at all), read-only base image per language, a small writable tmpfs, and these limits per test:

- **CPU time** (measured, not wall clock) and a wall-clock backstop,
- **memory** (cgroup memory limit; OOM is a memory-limit verdict),
- **process count** (cgroup pids limit stops fork bombs; set inside the sandbox, since gVisor's
  Sentry and a microVM's guest kernel run their own cgroups and a host cgroup sees only the
  sandbox as a whole),
- **output size** and file size.

**Compile is untrusted too** (macros, template bombs, huge outputs): it runs inside the sandbox
with its own CPU, memory and output limits.

The runner and checker run **outside** the sandbox. The runner streams each hidden input into the
sandbox through stdin and captures stdout; expected outputs never enter the sandbox, so user code
cannot read them even by attacking the runner. The checker compares outside, with trusted special
checkers for float tolerance or problems with several valid answers.

Each sandbox is destroyed (or reset from a snapshot) after one submission. Restore only from
snapshots taken before any user code ran, and reseed entropy after restore (Firecracker VMGenID):
VMs restored from one snapshot otherwise share RNG state.

**Fair timing:** pin each run to dedicated CPU cores, disable turbo-boost variance if possible,
and set per-language multipliers (Python gets a longer limit than C++), calibrated with reference
solutions.

### 5.2 Queue and contest bursts

- A priority queue (or separate queues): contest submissions first, then normal submissions,
  then "Run" requests (which only use sample tests and can be capped per user).
- Jobs are leased, and the worker renews the lease while judging (a slow job with 80 tests can run
  well past a fixed lease). A worker that dies loses its lease and the job is retried. The retry is safe
  because the verdict write is idempotent: a conditional update keyed by `submission_id` and the
  lease token, so a late write from the old worker is rejected. After two worker crashes on the
  same job, mark it "internal error" (it may be what kills workers).
- **Warm pools** per language: keep sandboxes booted with the runtime loaded so a job does not pay
  JVM or container start-up cost.
- **Scheduled scaling:** contests start at a known time, so scale the fleet up 15 minutes before,
  instead of waiting for queue depth to trigger autoscaling.
- Under overload, show honest queue positions; drop or delay "Run" requests before contest submits.

### 5.3 Returning results

The user is staring at the screen, and results arrive once, in a few steps. **SSE** (or simple
polling every second as a fallback) fits: one-way, plain HTTP. Workers publish progress to Redis
pub/sub keyed by submission id; the SSE endpoint relays it. Pub/sub is fire-and-forget, so the SSE
handler **subscribes first, then reads the status from the DB** and emits it; a verdict published
before the client connected is not missed. The final verdict is always served from the DB.
WebSocket would add state for no benefit.

### 5.4 Contest leaderboard

Score = (problems solved, penalty time). Encode both into one sortable number, for example
`solved * 10^7 - penalty_seconds`, and keep a Redis sorted set per contest updated when a verdict
is accepted. Verdicts arrive out of order, so the scorer works from submission time, not verdict
time:

- Time is when the API **received** the submission; one received before the end counts even if it
  is judged after it.
- Per user and problem, only the first accepted counts, plus penalty for the wrong submissions
  received before it; compile errors do not count.
- Processing is idempotent, keyed by `submission_id` and the verdict's lease token: a re-delivered
  verdict changes nothing, while a rejudge's new verdict is applied. The scorer recomputes the
  user's row for that problem from all their verdicts in received order, so a late wrong answer
  received before the accepted one still adds penalty. The durable table is the source of truth; the sorted set is rebuilt if lost. See the
[leaderboard design](leaderboard-design.md) for ranks and ties.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Worker dies mid-judging | Lease expires; job re-queued and re-run; idempotent verdict write; "internal error" after two crashes |
| Sandbox escape attempt | Detected by seccomp/gVisor denials; the run fails; alert security; workers are disposable and isolated from internal networks |
| Test data store slow | Workers cache test sets locally per problem version |
| Queue backlog in a contest | Priority ordering; contest timer extensions if the platform caused the delay |
| Bad test case discovered after the contest | Rejudge all submissions for the problem from stored code. Verdicts are mostly deterministic: re-run TLEs near the limit once, and review the rejudge diff before changing contest rankings |

---

## 7. Cheating and privacy

- Plagiarism: compare normalized token streams or AST fingerprints between contest submissions
  (similar to MOSS); flag pairs above a threshold for review. Index the fingerprints per problem
  and compare only pairs that share many: all pairs of 100K solutions is ~5·10^9.
- Rate limits on submissions per user per problem.
- Code is private to the author (and to reviewers in plagiarism cases); logs store verdicts and
  metrics, not code.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | Queue + worker VMs running locked-down containers, polling for results | First contest that overloads it; security review |
| Growth | gVisor or microVM sandboxes, warm pools per language, SSE results, Redis contest board | Bursty cost |
| Scale | Scheduled pre-scaling, priority queues, multi-region pools, plagiarism checks | |

---

## 9. What changes by level

- **Mid:** queue + workers + containers, verdict types, polling.
- **Senior:** why containers alone are not enough, the limits you set, warm pools, priority
  queues, SSE, leaderboard encoding.
- **Staff:** isolation trade-offs with costs, fair timing, scheduled capacity for known bursts,
  rejudging, and connecting the same sandbox design to AI agents running generated code.
