# 04 — Access control, business logic and races

> **Prerequisites:** [`identity/11`](../identity/11-authorization-models-and-policy-engines.md) (models and policy engines),
> [`databases/05`](../databases/05-transactions-and-concurrency.md) (isolation levels).
> **Feeds into:** [payment system design](../solutions/payment-system-design.md), [`12-breaking-the-chain.md`](12-breaking-the-chain.md).
>
> **THESIS:** frameworks give you parameterized queries, escaping and CSRF tokens. They can't give you the rule "this user may see *this*
> invoice" or "a coupon works once", because only you know it. So this is where modern breaches concentrate: no malformed
> input, no exploit code, just **valid requests in an order or with an ID you didn't expect**. No scanner or WAF sees anything wrong.

---

## Contents

0. [Start here — the whole chapter in plain words](#start-here--the-whole-chapter-in-plain-words)
1. [The bug class that looks like normal traffic](#1-the-bug-class-that-looks-like-normal-traffic)
2. [Case studies: First American and Optus](#2-case-studies-first-american-and-optus)
3. [Object-level checks that can't be forgotten](#3-object-level-checks-that-cant-be-forgotten)
4. [Small leaks that complete the chain](#4-small-leaks-that-complete-the-chain)
5. [Races: the check was true a millisecond ago](#5-races-the-check-was-true-a-millisecond-ago)
6. [Code: a single-use coupon used twenty times](#6-code-a-single-use-coupon-used-twenty-times)
7. [Workflow bugs](#7-workflow-bugs)
8. [Breaking the chains](#8-breaking-the-chains)
9. [Detecting it](#9-detecting-it)
10. [Check your own app](#10-check-your-own-app)
11. [Anti-patterns](#11-anti-patterns)
12. [Interview questions](#12-interview-questions)
13. [Sources](#sources)

---

## Start here — the whole chapter in plain words

You open your invoice at `/invoices/1041`. You change the number to 1042 and see somebody else's. Nothing was hacked. The server
checked that you're logged in and forgot to check that the invoice is yours.

Or: you have one gift card with $50 on it. You press "redeem" on twenty devices at the same instant. Each request asks "is there $50 left?", each
gets "yes", and only afterwards do they subtract.

Both are missing *rules*, not technical holes. That's why tools rarely find them and why you need habits that make forgetting difficult.

---

## 1. The bug class that looks like normal traffic

Broken access control is first in the OWASP Top 10:2025, as it was in 2021. Its forms:

| Name | Question the server forgot | Example |
|---|---|---|
| **BOLA / IDOR** (object level) | Is this object yours? | `GET /invoices/1042` |
| **BFLA** (function level) | May your role call this? | A user calling `POST /admin/refunds` |
| **Property level** (mass assignment, over-exposure) | May you set or see this field? | `PATCH /me {"role":"admin"}`; an API returning `password_hash` |
| **Tenant level** | Is this in your organization? | An export job run without a tenant filter |
| **State level** | Is this step allowed now? | Calling "ship order" before "pay" |

They chain with each other. Over-exposure in one endpoint supplies the IDs that a missing check in another requires.

---

## 2. Case studies: First American and Optus

**First American Financial (2019).** A document-sharing link contained a sequential number. Changing the digits showed other people's documents without
any login. About **885 million** records, going back to 2003, were reachable: bank account numbers, Social Security numbers,
driver's licences.

The chain that matters here is organizational. The company's own penetration test had **found the flaw in December 2018**. It
was classified as medium risk and stayed open until a journalist called the following May. The severity label described the bug ("a parameter can be
changed"), not the path ("...to every document we hold"). This is chapter 00 §3 in practice.

**Optus (2022).** Up to 10 million current and former customers of the Australian telecom were affected. The regulator alleges in court filings that a 2018 coding
error weakened the access control on an API; that the company fixed it on its main domain in August 2021; and that it **didn't notice the
same code on a subdomain**, which was attacked a year later.

Two habits come from these. When you fix an authorization bug, **search for its siblings**: the same pattern in other
endpoints, versions and hosts. And keep an inventory of what's exposed, because a dormant host with a live API gets attacked but not
maintained.

---

## 3. Object-level checks that can't be forgotten

"Remember to check ownership in every handler" fails at the 200th handler. Make the unsafe version impossible to write.

**Put the owner in the query.** There is no separate step to forget:

```python
# Easy to forget the second line; and a race if ownership changes between them.
invoice = db.get(Invoice, invoice_id)
if invoice.org_id != user.org_id: raise Forbidden

# One step. Not found and not yours look identical.
invoice = db.scalar(select(Invoice).where(Invoice.id == invoice_id, Invoice.org_id == user.org_id))
if invoice is None: raise NotFound
```

**Give handlers a scoped object, not a raw connection.** If the only thing a handler receives is `repo = InvoiceRepo(db, principal)`, every query is filtered.

**Let the database enforce it too.** PostgreSQL row-level security applies even to the query someone writes in a hurry:

```sql
ALTER TABLE invoice ENABLE ROW LEVEL SECURITY;
ALTER TABLE invoice FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant ON invoice USING (org_id = current_setting('app.org_id')::bigint);
```

Two traps. Table owners bypass RLS without `FORCE`, and superusers always do, so the app must connect as an ordinary role. With a
transaction-mode connection pooler, use `SET LOCAL` inside a transaction, or one tenant's setting stays on the connection for the next.

**Use separate input and output types.** Fields the client may set are listed explicitly (no `User(**request.json)`), and so are fields it may see. Server
functions in modern full-stack frameworks deserve special care: returning a whole database row from a server component or loader
*sends it to the browser*, even if the page displays only the name.

**Unguessable IDs are not access control.** Random UUIDs make enumeration impractical, which helps. But IDs leak through logs, referrers, shared
links and other endpoints (§4), and then nothing else stands in the way.

---

## 4. Small leaks that complete the chain

Findings commonly closed as informational, and what they supply:

| Leak | What it adds to a chain |
|---|---|
| "No account with that email" on login or reset | A list of valid targets |
| Verbose GraphQL errors, open introspection, source maps | Hidden operations and field names |
| Old API version still routed (`/v1/`) | The same data without the new check |
| UUIDs in a public listing | The "unguessable" part of a BOLA |
| Different status for *forbidden* and *not found* | Confirms that an object exists |
| Timing differences | The same, more slowly |
| Presigned URL valid for 7 days | Access that outlives revocation |

**GraphQL** needs the check on each resolver, since one object can be reached by many routes. `node(id:)` lookups and nested relations are the usual gaps. Batching
and aliases let a single HTTP request make 1,000 attempts, so rate limits have to count operations, not requests.

---

## 5. Races: the check was true a millisecond ago

Any code of the form **read, decide, write** has a window between deciding and writing.

People used to dismiss this window as too small to hit over the internet, since network jitter was larger. The **single-packet attack**
(PortSwigger, 2023) removed that excuse. HTTP/2 allows about 20 to 30 requests to be completed by a single TCP packet, so they arrive together regardless of
jitter; the paper shows them landing in under 1 ms, sent from Melbourne to Dublin. Assume any window can be hit.

Where the money is:

- **Limit overruns**: coupons, gift cards, referral bonuses, withdrawal limits, free trials, votes, inventory.
- **Rate-limit overruns**: 30 parallel guesses at a 2FA code when the limit is five, if the counter is read before it is incremented.
- **Hidden sub-states**: an account that exists for a moment before its role is set, a session valid before MFA is recorded, an email change that sends
  the confirmation to one address while storing another.

The third kind needs no "limit" at all, just an object that is briefly in a state nobody designed. GitLab's email race in [chapter 17](17-lessons-from-researchers-and-bug-bounties.md) §4 is the best public example, with code to run.

---

## 6. Code: a single-use coupon used twenty times

[`labs/coupon_race.py`](https://github.com/Harut8/system-design/blob/main/security/labs/coupon_race.py) sends 20 simultaneous redemptions of a coupon with one use.

```python
# Check, then act.
(left,) = db.execute("SELECT uses_left FROM coupon WHERE code='WELCOME'").fetchone()
pause()  # the race window: in production this is network, business logic, a slow query
if left < 1:
    return False
db.execute("UPDATE coupon SET uses_left = ? WHERE code='WELCOME'", (left - 1,))
```

```python
# The condition is part of the write.
changed = db.execute(
    "UPDATE coupon SET uses_left = uses_left - 1 WHERE code='WELCOME' AND uses_left > 0"
).rowcount
```

```
check-then-act: 20 of 20 redeemed a single-use coupon
atomic update:  1 of 20 redeemed a single-use coupon
```

The lab widens the window on purpose with a barrier so the result repeats. Production windows are narrower, and hit less often, not never.

Note what did *not* go wrong: the final `uses_left` is 0 either way. A dashboard looking at the coupon table sees nothing unusual.

**Does wrapping it in a transaction help?** Not by itself. PostgreSQL's default level, `READ COMMITTED`, lets both transactions read
`1`. The options that work:

| Technique | Use when |
|---|---|
| Conditional `UPDATE … WHERE uses_left > 0`, check row count | Counters, balances. PostgreSQL re-evaluates the `WHERE` after waiting for the other writer |
| Unique constraint, e.g. `UNIQUE (user_id, coupon)` | "Once per user" rules. The strongest and simplest |
| `SELECT … FOR UPDATE` | The decision needs several rows or application logic |
| `SERIALIZABLE` with retries | Complex invariants across tables |
| Idempotency key with a unique index | Client retries of payments and other side effects |

A distributed lock in Redis is a performance tool here, not a guarantee: a lock can expire while its holder is paused. Keep the constraint in the database.

---

## 7. Workflow bugs

Multi-step processes assume an order that HTTP doesn't enforce. Questions to ask of each flow:

- What if step 3 is called without step 2? (Ship without paying.)
- What if a step is **repeated**? (Refund twice, or replay a payment webhook.)
- What if values change **between** steps? (Pay for a cart, then add items before confirmation.)
- What if two flows interact? (Buy with a gift card, refund to a credit card.)
- What about **negative, zero, huge or fractional** values, or a different currency?
- Who decides the price: the server, or a hidden form field?

Implement the workflow as an explicit state machine whose transitions are conditional writes: `UPDATE orders SET state='shipped' WHERE id=$1 AND
state='paid'`. That one habit handles ordering, repetition and races together.

---

## 8. Breaking the chains

1. **Deny by default.** A route without a declared policy fails to start, or fails CI. Enumerate routes in a test and assert that each has one.
2. **Scope at the data layer**, with RLS as the second, independent layer (§3).
3. **A two-user test for every endpoint.** Create the object as Alice and request it as Bob: expect 404. Generate these from the route list or OpenAPI
   schema so that new endpoints are covered on the day they're added.
4. **Invariants as constraints**: unique indexes, `CHECK (balance >= 0)`, conditional updates.
5. **Step-up and delay on irreversible value transfers.** A 24-hour hold on a new payout destination gives detection time to work.
6. **Bound the volume.** No normal user reads 10,000 invoices. A per-principal limit on distinct objects turns "everything" into "a few hundred" when the other controls fail.

---

## 9. Detecting it

These requests all return 200, so signature-based tools are blind. Watch behaviour:

- **Distinct object IDs per principal per hour.** The best single signal for enumeration. Sequential access makes it stronger.
- **Ratio of 404s on object routes** for one principal, once "not yours" returns 404.
- **Business invariants checked offline:** redemptions per coupon versus its limit, ledger sums, refunds exceeding payments. A nightly query finds races no request log shows.
- **Cross-tenant assertion:** log and alert whenever a response's `org_id` differs from the principal's. It should never fire.

---

## 10. Check your own app

**Where it appears.** Every endpoint with an ID in it, and every rule containing "only once", "at most" or "if enough balance".

**Find the candidates.** Queries by primary key without an owner, and checks followed by a separate write:

```bash
grep -rnE "\.(get|find|findById|findUnique|find_by_id)\(.*(id|Id)" src/ | grep -viE "tenant|owner|org_|user_id"
```

**Test it.** One generic test covers a lot. Create two tenants, then replay all of A's requests with B's session:

```python
@pytest.mark.parametrize("route", all_routes_with_an_id(app))
def test_other_tenant_gets_404(route, tenant_a_object, client_b):
    response = client_b.request(route.method, route.url_for(tenant_a_object))
    assert response.status_code == 404
```

Generate the list of routes from the framework, so that a new endpoint is covered on the day it's added.

- [ ] Send each "once only" request 20 times in parallel: coupon, refund, invite, vote, withdrawal. Count the effects in the database.
- [ ] Submit fields that the form doesn't show: `role`, `price`, `tenant_id`, `is_verified`.
- [ ] Call the last step of a workflow without the earlier ones.
- [ ] Search for endpoints without authentication, including old versions and the ones on forgotten subdomains (Optus).
- [ ] Download 1,000 records as one user. Did anything slow you down or alert?

**Fix in this order:** the cross-tenant test, since it shows the size of the problem; tenant scoping in the data layer; database constraints for "once only"; volume limits.

---

## 11. Anti-patterns

| Anti-pattern | Consequence | Instead |
|---|---|---|
| Hiding the button instead of checking the action | API still works | Enforce on the server |
| "IDs are UUIDs, nobody can guess" | IDs leak | Check ownership; keep the UUIDs |
| Binding request JSON straight to the model | `role`, `org_id`, `price` become settable | Explicit input types |
| `SELECT` then `UPDATE` for limits | Overrun | Conditional write or constraint |
| `BEGIN … COMMIT` "so it's safe" | `READ COMMITTED` allows the race | One of the techniques in §6 |
| Fixing one endpoint | The sibling on another host remains | Search for the pattern everywhere |
| Rating by technique ("just a changed number") | Medium, open for months | Rate by reachable data |

---

## 12. Interview questions

**Q1. How do you prevent IDOR across 300 endpoints and 20 teams?**
Make the safe path the only path: tenant-scoped repositories, RLS beneath, deny-by-default routing, and generated two-user tests in CI. Review and training help, but they don't scale alone.

**Q2. Two concurrent withdrawals overdraw an account. Both ran in transactions. Why?**
Both read the balance before either wrote. `READ COMMITTED` permits that. Use a conditional update, a row lock, or serializable isolation with retries, and add `CHECK (balance >= 0)`.

**Q3. 403 or 404 for someone else's object?**
404, so existence isn't disclosed. Log the real reason internally, because you want to count these.

**Q4. Would a WAF have stopped the First American exposure?**
Unlikely. Every request was well-formed. Volume limits per client might have slowed it. The fix is an ownership check.

---

## Sources

- OWASP Top 10:2025: https://owasp.org/Top10/2025/0x00_2025-Introduction/
- OWASP API Security Top 10 (2023): https://owasp.org/API-Security/editions/2023/en/0x11-t10/
- Krebs on Security, NYDFS charges First American: https://krebsonsecurity.com/2020/07/ny-charges-first-american-financial-for-massive-data-leak/
- iTnews, *Optus breach allegedly enabled by access control coding error*: https://www.itnews.com.au/news/optus-breach-allegedly-enabled-by-access-control-coding-error-608985
- James Kettle, *Smashing the State Machine* (2023): https://portswigger.net/research/smashing-the-state-machine
- PostgreSQL, Transaction Isolation: https://www.postgresql.org/docs/current/transaction-iso.html
- PostgreSQL, Row Security Policies: https://www.postgresql.org/docs/current/ddl-rowsecurity.html
