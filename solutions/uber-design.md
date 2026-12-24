# Ride Hailing (Uber): Design Document

An interview-length design for the [ride hailing task](../tasks/uber.md). Two patterns carry it:
**geospatial search** over millions of moving points, and **contention** when several riders want
the same driver.

---

## 1. Requirements and the numbers that matter

| Number | Value | What it decides |
|---|---|---|
| Location updates | 5M drivers / 4 s = **1.25M writes/s** | The largest write stream by far. It must not go to a disk-based database on the hot path; it goes to an in-memory index, and to a log for history. |
| Ride requests | ~300/s worldwide, a few thousand per second in a spike in one city | Matching is low volume but latency-sensitive and contended. |
| Freshness | Under 10 s | Index entries expire if a driver stops pinging. |
| Locality | A request only needs drivers within a few km | Partition everything by geography; cities are natural shards. |

The point to say early: location data is **soft state** (it is rewritten every 4 s, so losing it
costs seconds), while trips and payments are **hard state** (must be durable and consistent).

---

## 2. API

```text
Driver app
  POST /drivers/me/location        {lat, lng, heading, speed, ts}     every 4 s (or a WebSocket frame)
  PUT  /drivers/me/status          {available | offline}
  POST /offers/{offer_id}/accept | /decline
  POST /rides/{ride_id}/arrived | /start | /end | /cancel
Rider app
  POST /quotes                     {pickup, dropoff}         → {quote_id, price, eta, expires_at}
  POST /rides                      {quote_id} Idempotency-Key → {ride_id, status: matching}
  GET  /rides/{ride_id}            status + driver details
  WS   /rides/{ride_id}/stream     driver location and status updates
  POST /rides/{ride_id}/cancel
Both
  POST /rides/{ride_id}/rating     {stars, comment}
```

Driver pings use a persistent connection where possible (fewer TLS handshakes on mobile), and
the same connection carries offers to the driver.

---

## 3. Data model

```text
Location index (in memory, per city shard):  cell_id → set of (driver_id, lat, lng, status, ts)
Driver state (in memory + durable copy, sharded by driver_id, not city):
                                             driver_id → status: available | offered | on_trip | offline,
                                             trip_id?, offer_id?, offer_expires_at?, version
trips (durable, e.g. Postgres or a distributed SQL store, partitioned by city):
    trip_id, rider_id, driver_id, status, pickup, dropoff, quote, timestamps, version
active_driver_trip (driver_id PK, trip_id)   row inserted with the assignment
active_rider_trip  (rider_id PK, trip_id)    row inserted with the request
    (same database and same transaction as the trip update; not partitioned by city;
     both rows are deleted by the transition to completed, cancelled or expired,
     so payment_failed holds neither the driver nor the rider)
location_history (Kafka → object storage / column store):   every ping, for fares, safety and ML
```

The "one active trip per driver and per rider" rule cannot be a partial unique index on `trips`:
Postgres rejects a unique index on a partitioned table unless it includes the partition key, and
a per-city index would miss a driver with active trips in two cities. The two small
`active_*_trip` tables, keyed by driver and by rider, enforce it with their primary keys; a store
with global unique indexes (some distributed SQL databases) could use indexes on `trips` instead.

---

## 4. High-level design

```text
 Driver app ══▶ ┌────────────┐  ping  ┌───────────────────┐   ┌──────────────────────┐
                │ Edge /     │───────▶│ Location service  │──▶│ Kafka: location log  │──▶ history, fares, ML
                │ gateways   │        │ (in-memory geo    │   └──────────────────────┘
                │ (WebSocket)│        │  index per city)  │
                └─────┬──────┘        └─────────▲─────────┘
                      │ offers                  │ nearby available drivers
 Rider app ──────────▶│                ┌────────┴─────────┐    ETA    ┌─────────────┐
   request ride       └───────────────▶│ Matching service │──────────▶│ ETA/routing │
                                       │ (per city/cell)  │           └─────────────┘
                                       └────────┬─────────┘
                                                │ assign (conditional update)
                                                ▼
                                       ┌──────────────────┐  outbox  ┌───────────────────┐
                                       │ Trip service +   │─────────▶│ Payments, receipts│
                                       │ trips DB         │          │ notifications     │
                                       └──────────────────┘          └───────────────────┘
```

---

## 5. Deep dives

### 5.1 Indexing moving points

The query is "available drivers within R km of (lat, lng)", over points that move every 4 s.

| Index | How it works | Good | Weak |
|---|---|---|---|
| **Geohash** | Interleave lat/lng bits into a string; nearby points share prefixes | Works in any key-value store or sorted set (Redis GEO uses it) | Cells are rectangles that distort with latitude; neighbors can have very different prefixes at cell edges, so you must query the 8 neighbors |
| **Quadtree** | Recursively split a square into four until each leaf has ≤ N points | Adapts to density (fine cells downtown, big cells in the countryside) | A tree in memory that must be rebalanced as points move; awkward to shard |
| **S2 / H3** | Hierarchical cells on a sphere (S2 squares, H3 hexagons) with integer ids | Near-uniform cell sizes (areas vary ~2× within a level, unlike geohash, whose cell width shrinks with latitude); H3 hexagons have equidistant neighbors and a simple "k-ring" of neighbors | Need the library; cells are a fixed grid, so hot cells need a finer resolution |
| PostGIS / R-tree | Spatial index in a database | Rich queries, exact distances | Too slow for 1.25M updates/s on a disk-based primary |

**Choice: H3 cells (resolution ~8, edge ~0.5 km) in an in-memory index sharded by city.**
A ping moves the driver from one cell set to another if the cell changed. A query takes the
pickup cell plus its k-ring, starting at k = 1 and growing k until it has at least N candidates
or hits a max radius (sparse areas need a wider ring), gathers available drivers, and filters by
exact distance.
Redis GEO (geohash in a sorted set) is a fine choice for an MVP or a single city. Sorted-set members
cannot expire one by one, so keep a second sorted set of last-seen timestamps and periodically
`ZREM` drivers not seen for 10 s from both sets.

Why not a database: 1.25M updates/s of data that is stale in 4 s does not belong on a durable
write path. Each update is written to the in-memory index and appended to Kafka for history.

Sharding: by city (or by large region cell). A city fits on one or a few nodes (a big city has
~100K active drivers, tens of MB of state). Hot cities get replicas for reads. A k-ring that
crosses a shard boundary also queries the neighboring shard, so pickups near a city edge see
drivers on both sides.

### 5.2 Matching without double dispatch

1. Get candidate drivers from the k-ring, keep `available` ones, take the nearest ~10 by straight
   line, ask the ETA service for road ETAs, rank by ETA (and acceptance rate, vehicle type).
2. **Reserve the top driver atomically**: compare-and-set on driver state from `available` to
   `offered` with the trip id, a new `offer_id` and `offer_expires_at` (now + 15 s). If another
   matcher reserved them first, the CAS fails and we try the next candidate. This is the contention
   point; it is the same conditional-update idea as a seat hold. A sweeper reverts expired offers to
   `available`, unless the driver has an `active_driver_trip` row (an accept committed just in time).
3. Send the offer. An accept is valid only if the driver is still `offered` with this `offer_id`, the
   offer has not expired, and the trip is still `matching`. The **trip row is the commit point**:
   a conditional update `matching → driver_assigned` (with driver_id) on the trip's version. The
   driver state is then set to `on_trip` unconditionally (the trip row has already committed). A late
   or stale accept is rejected. Decline, timeout or a rejected accept → CAS the driver back to
   `available` (only if still on this offer), try the next candidate.
4. The rider request is idempotent (Idempotency-Key), so a retry does not create a second ride.
5. **Backstop in the trips DB**: driver state is in memory with async replication, so a failover can
   lose a CAS (or an accept can race the sweeper) and offer one driver twice. The primary keys of
   `active_driver_trip` and `active_rider_trip` (§3) make the second assignment fail: one active
   trip per driver, and one per rider (which also stops two requests from two rider devices). The
   losing trip stays `matching` and moves to its next candidate.
6. **Freeing the driver**: when the trip reaches `completed` or `cancelled`, the driver state goes
   back to `available`. A crash between that commit and the in-memory write would leave the driver
   `on_trip` forever, so the sweeper also reconciles driver state with `active_driver_trip`:
   `on_trip` with no row → `available`; a row but not `on_trip` → `on_trip`. It reads the driver's
   version before checking the table and CASes on that version, so a trip that starts or ends
   during the check is not overwritten. Driver status changes
   are CAS too: `offline` from `available` or `offered` (dropping the offer); during a trip it waits
   for the trip to end; `available` never overwrites `offered` or `on_trip`.

Alternative: **one matcher per cell** (single writer) avoids most CAS conflicts, at the cost of a
hot spot in busy cells; neighboring cells' k-rings overlap, so drivers near a border still need the CAS. **Batch matching** (collect requests for 2-5 s, solve a bipartite
assignment minimizing total ETA) gives better city-wide results during spikes; it is the staff-level
extension.

### 5.3 Trip state machine

```text
requested → matching → driver_assigned → driver_arrived → in_progress → completed → paid
            └─▶ expired (no driver found)                               └─▶ payment_failed → paid (retry, new card)
requested … driver_arrived ─▶ cancelled (by rider or driver, with fee rules)
```

- Every transition is a conditional update with a version check, so two events racing (rider
  cancels while driver accepts) resolve to one winner.
- Side effects (charge card, send receipt, notify) go through an outbox so they happen exactly once
  from the business point of view, even if workers retry.
- The trip record is durable and replicated; location is not needed to know what state a trip is in.

### 5.4 Live location to the rider

Rider and driver are subscribed to the trip's channel. The location service forwards the
assigned driver's pings for that trip to the rider's connection (WebSocket or SSE, one-way is
enough). Clients interpolate between pings so the car moves smoothly. Only the matched rider gets
the driver's position, and only for the duration of the trip.

---

## 6. Failure handling

| Failure | What happens |
|---|---|
| Location node for a city dies | Replica takes over, or the index rebuilds from the next 4-8 s of pings; matching briefly sees fewer drivers |
| ETA service slow | Fall back to straight-line distance × city speed factor; quality drops, matching continues |
| Driver app loses connectivity | Trip state is server-side; the app resyncs on reconnect; fare uses the recorded trace filled in with the planned route |
| Matching service crashes mid-offer | The sweeper reverts drivers whose `offer_expires_at` has passed to `available`; trips stuck in `matching` are retried by a sweeper, and move to `expired` (freeing the rider) after a few minutes without a driver |
| Driver-state node fails over | Async replica may miss a recent CAS, so a driver can be offered twice; the `active_driver_trip` primary key in the trips DB rejects the second assignment, and reconciliation (§5.2 step 6) restores `on_trip` from that table |
| Hot cell (stadium) | Finer H3 resolution for that cell, batch matching, surge pricing, and a queue with honest wait times |
| Zone failure | Stateless services across zones; trips DB with synchronous replica in another zone |

---

## 7. Security, privacy and abuse

- Exact driver locations are visible only to the matched rider during the trip; the map of nearby
  cars shown to riders is coarse and lagged so it cannot be used to track individuals.
- GPS spoofing: compare reported speed and jumps to physical limits, cross-check with cell
  towers/Wi-Fi hints, and flag drivers whose traces do not match roads.
- Fake trips and promo abuse: device fingerprints, payment instrument history, graph analysis of
  rider–driver pairs.
- Safety: share-my-trip links, anomaly detection on long stops or route deviations, audit logs of
  who accessed trip data.
- Location history retention limits, and deletion on account closure subject to legal holds.

---

## 8. Evolution

| Phase | Build | Signal to move on |
|---|---|---|
| MVP (one city) | Redis GEO or PostGIS, nearest available driver, CAS on driver status, trips in Postgres | Ping rate overloads the store; ETA ranking needed |
| Growth | In-memory H3 index sharded by city, ETA ranking, offers with timeouts, trip outbox, Kafka location log | Spikes produce bad matches and long waits |
| Scale | Batch matching, surge pricing, hot-cell splitting, per-region deployments | |

What not to build yet: global matching across regions (trips are local), a custom routing engine
before an off-the-shelf one is the bottleneck.

---

## 9. What changes by level

- **Mid:** explains geohash or quadtree, keeps locations in memory, avoids assigning one driver twice.
- **Senior:** compares geohash/quadtree/H3, separates soft from hard state, CAS-based reservation
  with offer timeouts, trip state machine with an outbox.
- **Staff:** sizes the ping stream and shards by geography, handles hot cells, proposes batch
  matching and surge as demand shaping, covers spoofing and location privacy.

---

## 10. Trade-offs at a glance

| Decision | Chosen | Given up | Flips when |
|---|---|---|---|
| Geo index | H3 in memory, sharded by city | Arbitrary polygon queries | Need rich GIS queries (use PostGIS offline) |
| Location durability | Soft state + Kafka log | Exact position after a crash | Never on the hot path |
| Matching | Greedy by ETA with CAS | City-wide optimum | Spikes: switch to batch matching |
| Driver reservation | CAS on driver state | Simplicity of a lock | Single matcher per cell at low scale |
| Trip store | Durable, versioned state machine | Write speed | Never |
