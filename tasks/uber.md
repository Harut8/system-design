## System Design Task: Ride Hailing (Uber)

### Problem Statement

Design a ride-hailing service like Uber or Lyft. Riders request a ride from where they are;
the system finds a nearby available driver, the driver accepts, and both see each other's live
location until the trip ends and the rider pays.

The question tests **geospatial search** (find drivers near a point among millions of moving
ones) and **contention** (one driver must never be dispatched to two riders at once).

---

### Functional Requirements

1. Riders enter pickup and destination and see a price estimate and ETA.
2. Riders request a ride; the system matches a nearby available driver within seconds.
3. The driver gets an offer and accepts or declines within 15 seconds.
4. Rider and driver see each other's live location during pickup and the trip.
5. The trip ends, the fare is charged, and both rate each other.

### Non-Functional Requirements

| Requirement | Target |
|---|---|
| Active drivers at peak | 5M worldwide, each sending location every 4 s |
| Ride requests | 1M/hour at peak worldwide (~300/s), concentrated in big cities |
| Matching latency | Driver offer sent within 2 s of the request, p99 |
| Location freshness | Driver positions used for matching are under 10 s old |
| Consistency | A driver is never assigned two concurrent trips; a rider never gets two drivers |
| Availability | Matching keeps working if one zone of a region fails |

### Out of Scope

Routing engine internals (assume an ETA service exists), driver onboarding, pooled rides,
food delivery.

---

### What You Should Deliver

1. Requirements, the numbers that matter, and the API.
2. Data model for drivers, trips and locations.
3. High-level architecture.
4. Deep dives:
   - Indexing millions of moving points: geohash vs quadtree vs H3/S2, and where the index lives
   - Matching: finding candidates, ranking by ETA, and offering without double dispatch
   - The trip state machine and its durability
   - Live location streaming to the rider
5. Failure handling, fraud and safety, and an MVP → Scale plan.

---

### Interview Kit

**Read first:** [Solution](../solutions/uber-design.md) · [In-memory databases (Redis GEO)](../databases/10-in-memory-databases.md) · [Indexing internals](../databases/06-indexing-internals.md) · [Sharding](../distributed-systems/10-sharding-and-consistent-hashing.md) · [Locks and fencing](../distributed-systems/03-consensus-raft-and-distributed-locking.md)

**Curveballs.** The interviewer changes one thing mid-design. The hint in italics is what a strong answer reaches for:

1. A stadium empties: 50,000 requests in one square kilometre within 10 minutes. *(Hot cells: split cells finer, batch matching every few seconds, surge pricing to shape demand.)*
2. Two ride requests pick the same best driver at the same moment. *(Conditional update on driver status; one matcher per cell cuts conflicts, but drivers near cell borders still need it.)*
3. The location service loses a node holding a city's index. *(Rebuild from the next round of pings within 4-8 s; it is soft state.)*
4. The driver's phone goes into a tunnel mid-trip. *(Trip state is durable server-side; location gaps are filled from the route; fare uses the GPS trace plus map matching.)*
5. Matching should optimize the whole city, not each request alone. *(Batch matching over a short window as an assignment problem.)*

**Must answer (security, privacy, operations):**

- Who can see a driver's location, and for how long after the trip
- GPS spoofing and fake trips
- Rider and driver safety features that depend on the backend (trip sharing, anomaly detection)

**Phase it (MVP → Growth → Scale):** MVP: Postgres + PostGIS or Redis GEO for one city, nearest driver wins. Growth: in-memory location index sharded by city, ETA-ranked offers with timeouts, trip state machine in a durable store. Scale: H3 cells with hot-cell splitting, batch matching, per-region deployment, surge pricing.

Score yourself with the [rubric](README.md#scoring-rubric).
