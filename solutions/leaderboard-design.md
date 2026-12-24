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
 Game servers ─result─▶ ┌──────────────┐ validate ┌──────────┐ write best score ┌───────────────┐
                        │ Score API    │─────────▶│ Anti-    │─────────────────▶│ scores DB     │
                        └──────────────┘          │ cheat    │                  └───────────────┘
                                                  └────┬─────┘
                                                       │ ZADD GT to each active board
                                                       ▼
                                   ┌──────────────────────────────────────────┐
                                   │ Redis (primary + replicas)               │
                                   │ lb:alltime, lb:daily:YYYY-MM-DD (TTL),   │
                                   │ lb:weekly:YYYY-Www (TTL)                 │
                                   └───────────────┬──────────────────────────┘
                                                   ▼
 Clients ─▶ Leaderboard API ─▶ top-100 cache (1-2 s) / ZREVRANK + ZREVRANGE on replicas / friends via ZMSCORE
```

---

## 5. Deep dives

### 5.1 Sorted set operations

- Submit best score: `ZADD lb:alltime GT <score> <player>` (GT keeps the higher value, Redis 6.2+).
  For running totals use `ZINCRBY`.
- Top 100: `ZREVRANGE lb:alltime 0 99 WITHSCORES`, cached for a second or two.
- My rank: `ZREVRANK lb:alltime <player>` (O(log N)), neighbors with `ZREVRANGE` around that rank.
- Writes go to the primary; rank reads to replicas (a second of lag is within the freshness target).

### 5.2 Exact rank when sharded

If one node is no longer enough (more boards, more members, more throughput), shard by **score
range**, not by player id: shard 1 holds scores above S1, shard 2 between S2 and S1, and so on.
Each shard also keeps its member count. A player's global rank is the sum of member counts in all
higher shards plus their rank within their shard. Choose ranges so shards stay balanced (from the
score distribution) and move boundaries rarely. A player whose score moves across a boundary is
removed from one shard and added to the next.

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

One key per period (`lb:daily:2026-12-24`), written in parallel with the all-time board, with a
TTL of a few days. "Reset" is simply starting to write to the next key at midnight UTC; no mass
delete. When a period ends, snapshot the final top N into the database for rewards and history.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Redis primary fails | Replica promoted; a few seconds of `ZADD`s may be lost, so replay the score log from the last known offset |
| Total loss of a board | Rebuild from the scores table (bulk `ZADD` in pipelines; minutes for 100M) |
| Score API overload | Queue results in Kafka; leaderboard lags but nothing is lost |
| Hot read on top 100 | Served from a short-lived cache, not Redis |

---

## 7. Anti-cheat and privacy

- Scores come from game servers, never from clients. Results are signed by the server.
- Plausibility checks (score per minute, sudden jumps, impossible combinations); suspicious
  scores are accepted into the player's own view but held from the public top until reviewed.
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
