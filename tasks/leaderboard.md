## System Design Task: Game Leaderboard

### Problem Statement

Design the leaderboard for an online game with 100M players. Players see the global top 100,
their own rank among everyone, their rank among friends, and daily and weekly leaderboards that
reset on schedule.

The question tests **ranking at scale**: sorted sets and their limits, sharding something that is
inherently global (a rank), time-boxed boards, and keeping cheaters off the top.

---

### Functional Requirements

1. Submit a score at the end of a match (a player's best score counts, or a running total; pick and say which).
2. Show the global top 100 with names and scores.
3. Show any player's exact global rank and the players just above and below them.
4. Show a player's rank among their friends.
5. Daily and weekly leaderboards that reset at midnight UTC; all-time board.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Players | 100M, 10M daily active |
| Score updates | 50K/s at peak |
| Rank reads | 200K/s at peak |
| Freshness | A new score is reflected in rank within 1 s |
| Durability | Scores are never lost; the leaderboard can be rebuilt |

### Out of Scope

Matchmaking, game servers, rewards payout (mention how the board would feed it).

---

### What You Should Deliver

1. Requirements, numbers, API.
2. Data model and where the source of truth lives.
3. High-level design.
4. Deep dives:
   - Sorted sets: operations, memory, and limits for 100M members
   - Exact rank for any player when the board is sharded
   - Friends leaderboards
   - Time-boxed boards and resets
5. Anti-cheat, failure handling, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/leaderboard-design.md) · [In-memory databases (sorted sets)](../databases/10-in-memory-databases.md) · [Sharding](../distributed-systems/10-sharding-and-consistent-hashing.md) · [Top-K trending](top-k.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. The sorted set no longer fits on one node. *(Shard by score range with per-shard counts, so rank = players in higher shards + rank within the shard.)*
2. Two players have the same score. *(Tie-break by who reached it first: encode time into the score.)*
3. The Redis node holding the board is lost. *(Rebuild from the durable scores table or a replay of the score log.)*
4. Show rank as "top 3%" instead of exact for players outside the top 10,000. *(Score histogram; much cheaper.)*
5. A cheater posts an impossible score. *(Server-authoritative scoring, plausibility checks, review queue before the top 100.)*

**Must answer (security, privacy, operations):**

- How scores are validated (never trust the client)
- Player names on public boards and privacy settings

**Phase it (MVP → Growth → Scale):** MVP: one Redis sorted set per board, scores also in Postgres. Growth: daily/weekly keys with expiry, friends boards computed on read, replicas for reads. Scale: score-range sharding with shard counts, percentile ranks via histograms, anti-cheat review.

Score yourself with the [rubric](README.md#scoring-rubric).
