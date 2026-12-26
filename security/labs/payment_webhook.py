"""A payment webhook that fails closed, credits once, and checks what was paid (chapter 13).

The signature scheme is the common "t=<unix time>,v1=<hex HMAC of 't.body'>" shape.
In production use your provider's library for it; the rules around it are yours.
"""

import hashlib
import hmac
import json
import sqlite3
import time

TOLERANCE = 300  # seconds


class Rejected(Exception):
    pass


def sign(secret: str, body: bytes, now: int) -> str:
    mac = hmac.new(secret.encode(), str(now).encode() + b"." + body, hashlib.sha256)
    return f"t={now},v1={mac.hexdigest()}"


def verify(secret: str, header: str | None, body: bytes, now: float) -> None:
    if not secret:  # HMAC with an empty key is something anyone can compute
        raise RuntimeError("webhook secret is not configured")
    if not header:
        raise Rejected("no signature")
    fields = dict(part.split("=", 1) for part in header.split(",") if "=" in part)
    timestamp = fields.get("t", "")
    if not (timestamp.isascii() and timestamp.isdigit()) or abs(now - int(timestamp)) > TOLERANCE:
        raise Rejected("bad timestamp")
    expected = sign(secret, body, int(timestamp)).split("v1=")[1]
    if not hmac.compare_digest(expected.encode(), fields.get("v1", "").encode()):
        raise Rejected("bad signature")


def open_db(path: str = ":memory:") -> sqlite3.Connection:
    db = sqlite3.connect(path, isolation_level=None)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS orders (
            id TEXT PRIMARY KEY, amount INTEGER NOT NULL, currency TEXT NOT NULL,
            state TEXT NOT NULL DEFAULT 'pending');
        CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY);
    """)
    return db


def handle(db: sqlite3.Connection, secret: str, header: str | None, body: bytes, now: float | None = None) -> str:
    verify(secret, header, body, time.time() if now is None else now)
    event = json.loads(body)
    db.execute("BEGIN IMMEDIATE")
    try:
        # The unique key makes a repeated delivery a no-op, also when two arrive together.
        if db.execute("INSERT OR IGNORE INTO events VALUES (?)", (event["id"],)).rowcount == 0:
            db.execute("COMMIT")
            return "duplicate"
        if event["type"] != "payment.succeeded":
            db.execute("COMMIT")
            return "ignored"
        # A valid signature says who sent it, not that this order was paid in full.
        paid = db.execute(
            "UPDATE orders SET state='paid' WHERE id=? AND state='pending' AND amount=? AND currency=?",
            (event["order"], event["amount"], event["currency"]),
        ).rowcount
        # Keep the event either way: a mismatch is for a person to look at, not to retry.
        db.execute("COMMIT")
        return "paid" if paid else "needs review"
    except BaseException:
        db.execute("ROLLBACK")
        raise


if __name__ == "__main__":
    db = open_db()
    db.execute("INSERT INTO orders (id, amount, currency) VALUES ('A1', 5000, 'EUR')")
    event = {"id": "evt_1", "type": "payment.succeeded", "order": "A1", "amount": 5000, "currency": "EUR"}

    def deliver(label, secret="s3cret", header="sign", **change):
        body, now = json.dumps(event | change).encode(), int(time.time())
        try:
            result = handle(db, secret, sign("s3cret", body, now) if header == "sign" else header, body, now)
        except (Rejected, RuntimeError) as e:
            result = f"refused: {e}"
        print(f"{label:22}{result}")

    deliver("no signature", header=None)
    deliver("secret not configured", secret="")
    deliver("paid 1 cent", id="evt_0", amount=1)
    deliver("correct")
    deliver("delivered again")
