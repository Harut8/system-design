# Game Leaderboard: Design Document

An interview-length design for the [leaderboard task](../tasks/leaderboard.md). The pattern is
**ranking at scale**: an ordered structure that answers "what is my rank?" fast, and how to keep
that answer exact once the structure no longer fits on one machine.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Members per board | 100M (all-time), ~10M (daily) | A Redis sorted set costs roughly 100 bytes per member, so ~10 GB for 100M. It fits on one large node; the question is throughput and safety. |
| Updates | 50K/s | `ZADD` is O(log N); one Redis node handles this with room to spare, but not with replicas lagging and big reads on the same node. |
| Rank reads | 200K/s | Read replicas, and caching of the top 100. |

Decision to state: **the durable score store is the source of truth; the sorted sets are an index
that can be rebuilt.**

---

## 2. API

```text
POST /matches/{match_id}/result      from the game server (not the client): {player_id, score}
GET  /boards/{board}/top?n=100                         board = alltime | daily:2026-12-24 | weekly:2026-W52
GET  /boards/{board}/players/{player_id}               → {rank, score, neighbors: [...]}
GET  /boards/{board}/players/{player_id}/friends       → friends ranked
```

---

## 3. Data model

```text
scores (Postgres or wide-column):  (player_id, board_id) → best_score, achieved_at        source of truth
                                   (running totals: total, achieved_at, last_log_offset)
                                   held results: (player_id, board_id, match_id) → score, status pending | approved
score_log (Kafka):                 every accepted result, for rebuilds and audits
Redis sorted sets:                 lb:{board_id}  member = player_id, score = encoded score
```

**Ties:** encode the time into the score so earlier achievers rank higher, for example
`score * 2^32 + (MAX_TS - achieved_at_seconds)`. Redis scores are doubles, exact only up to 2^53,
so 32 bits of time leave about 21 bits (~2 million) for the score; use fewer time bits (for example
seconds since the season started) if scores are larger. If ties are rare, ordering by member name
is an acceptable fallback.

---

## 4. High-level design

```text
 Game servers ─result─▶ ┌───────────┐ validate ┌───────────┐ append once ┌──────────────────────┐
                        │ Score API │─────────▶│ Anti-cheat│────────────▶│ Kafka: score_log     │
                        └───────────┘          └───────────┘             │ (keyed by player_id) │
                                                                         └───┬──────────────┬───┘
                                       consumer: upsert best score if higher │              │ consumer: ZADD GT (best score); totals are ZADDed by the DB consumer
                                                                             ▼              ▼
                                                                     ┌───────────────┐    ┌──────────────────────────────────────┐
                                                                     │ scores DB     │    │ Redis (primary + replicas)           │
                                                                     └───────────────┘    │ lb:alltime, lb:daily:YYYY-MM-DD,     │
                                                                                          │ lb:weekly:GGGG-Www (EXPIRE … NX on   │
                                                                                          │ each write; all-time has no TTL)     │
                                                                                          └──────────────────┬───────────────────┘
                                                                                                             ▼
 Clients ─▶ Leaderboard API ─▶ top-100 cache (≤ 500 ms) / ZREVRANK + ZRANGE … REV on replicas / friends via ZMSCORE
```

The result is written once, to the log. Writing the DB and Redis directly from the API would be a
dual write that can leave them disagreeing after a crash. Each consumer is idempotent (GT and
upsert-if-higher, or the last applied log offset stored with a running total), so retries and
replays are safe.

---

## 5. Deep dives

### 5.1 Sorted set operations

- Submit best score: `ZADD lb:alltime GT <score> <player>` (GT keeps the higher value, Redis 6.2+).
- Running totals: `ZINCRBY` on a time-encoded score would add into the time bits and never refresh
  the timestamp. With the tie encoding, compute the new total in the scores DB and have that same
  consumer `ZADD GT` the freshly encoded total after its commit (totals only grow, so replays are
  harmless; a separate consumer reading the DB could read it before the commit and leave a stale
  total), or keep the raw total in Redis with a Lua script. `ZINCRBY` works only without the time encoding.
- Top 100: `ZREVRANGE lb:alltime 0 99 WITHSCORES` (since Redis 6.2 written `ZRANGE lb:alltime 0 99 REV WITHSCORES`;
  `ZREVRANGE` is deprecated but still works). Cache it for at most 500 ms, or invalidate the
  cache when a write beats the current 100th score.
- My rank: `ZREVRANK lb:alltime <player>` (O(log N)), neighbors with `ZRANGE … REV` around that rank.
- Writes go to the primary; rank reads to replicas. Replica lag is normally milliseconds. Budget
  for the 1 s freshness target: cache age ≤ 500 ms, log consumer lag plus replica lag under ~500 ms;
  alert on both lags.

### 5.2 Exact rank when sharded

If one node is no longer enough (more boards, more members, more throughput), shard by **score
range**, not by player id: shard 1 holds scores above S1, shard 2 between S2 and S1, and so on.
Each shard also keeps its member count. A player's global rank is the sum of member counts in all
higher shards plus their rank within their shard. Choose ranges so shards stay balanced (from the
score distribution) and move boundaries rarely. A player whose score moves across a boundary is
removed from one shard and added to the next: two writes on two nodes, so ranks can be off by a
few during the move. To find a player's shard, keep a player → shard map (or derive it from their
current score in the DB). `GT` only compares within one shard, so a consumer must check the
player's current best before writing: a replayed older, lower score would otherwise land in a lower
shard as a second copy. To move a boundary, pause that board's consumer (results wait in the log),
move the members in the range, update the ranges, then resume. The sum across shards is not a
point-in-time snapshot; for a leaderboard that is acceptable.

Sharding by player id would make every rank query a scatter-gather across all shards, which is
why it is the wrong key here.

**Approximate ranks** for the long tail: keep a histogram of scores (counts per score bucket).
Rank ≈ number of players in higher buckets. Show exact ranks for the top 10,000 and "top 3%" for
everyone else. This is much cheaper and is what most players actually care about.

### 5.3 Friends leaderboards

Friends lists are small (hundreds). On read, fetch the friend ids, get their scores with one
`ZMSCORE` call, sort in the API. No need to precompute per-player friend boards unless friend
lists are huge.

### 5.4 Daily and weekly boards

One key per period (`lb:daily:2026-12-24`, `lb:weekly:2026-W52`), written in parallel with the
all-time board. A result goes to the board of its **match end time**, not its arrival time.
"Reset" is simply starting to write to the next key at midnight UTC; no mass delete. Weekly keys
use the ISO week-year (`%G-W%V`): with `%Y`, 29-31 Dec 2025 would land in 2025-W01 instead of
2026-W01. TTL: a few days for daily keys, longer than 7 days (for example 14) for weekly ones. `ZADD`
creates a key without a TTL, so each write is followed by `EXPIRE <key> <ttl> NX` (Redis 7+; sets the
TTL only if none is set). Results for a period that is already closed (snapshot taken) are not
written to that period's board, which would recreate an expired key; they go to the audit log instead.
When a period ends, wait a grace period (for example 10 minutes) until the consumers' position in
the log is past the cutoff, so in-flight results are counted, then snapshot the final top N into
the database for rewards and history.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Redis primary fails | Replica promoted; a few seconds of `ZADD`s may be lost. Redis holds no log offset, so rewind the Redis consumer to a point safely before the failover and replay; `ZADD GT` makes the replay idempotent. Totals written by the DB consumer replay safely (each write is the committed total); totals kept in Redis by Lua must store their last applied offset with them, or the replay double-counts |
| Total loss of a board | Rebuild from the approved rows of the scores table (bulk `ZADD` in pipelines; minutes for 100M) |
| Score API overload | Queue results in Kafka; leaderboard lags but nothing is lost |
| Hot read on top 100 | Served from a short-lived cache, not Redis |

---

## 7. Anti-cheat and privacy

- Scores come from game servers, never from clients. Results are signed by the server.
- Plausibility checks (score per minute, sudden jumps, impossible combinations); suspicious
  scores go to a quarantine set `lb:{board}:pending`, shown only in the player's own view, so they
  neither appear in the top 100 nor shift anyone's rank. In the scores DB they are held with
  `status = pending` and do not touch the best score or total. An approval is appended to the score
  log as its own event; the consumers then mark the row `approved`, update the best score and
  `ZADD` it to the public board, so a replay after a failover does not lose it. Rebuilds read only approved rows.
- Players can hide their name from public boards; boards show display names only.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP | One Redis sorted set per board, scores in Postgres | Read load, need for periodic boards |
| Growth | Replicas, top-100 cache, daily/weekly keys with TTL, score log for rebuilds | Memory or throughput limit of one primary |
| Scale | Score-range shards with counts, histogram percentiles, anti-cheat review | |

---

## 9. What changes by level

- **Mid:** Redis sorted set with the right commands, a durable copy.
- **Senior:** ties, periodic boards via keys, friends via `ZMSCORE`, rebuild path, replicas.
- **Staff:** why shard by score range and how to compute rank across shards, approximate
  percentiles as a product choice, anti-cheat flow.
