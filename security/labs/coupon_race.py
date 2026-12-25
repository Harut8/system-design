"""Check-then-act versus an atomic conditional update, on a real database file (security/04)."""

import sqlite3
import sys
import tempfile
import threading
from pathlib import Path


def setup(path: str) -> None:
    db = sqlite3.connect(path)
    db.executescript(
        "PRAGMA journal_mode=WAL;"
        "CREATE TABLE coupon(code TEXT PRIMARY KEY, uses_left INTEGER NOT NULL);"
        "CREATE TABLE redemption(user_id INTEGER, code TEXT);"
        "INSERT INTO coupon VALUES ('WELCOME', 1);"
    )
    db.close()


def redeem_racy(db: sqlite3.Connection, user: int, pause) -> bool:
    (left,) = db.execute("SELECT uses_left FROM coupon WHERE code='WELCOME'").fetchone()
    pause()  # the race window: in production this is network, business logic, a slow query
    if left < 1:
        return False
    db.execute("UPDATE coupon SET uses_left = ? WHERE code='WELCOME'", (left - 1,))
    db.execute("INSERT INTO redemption VALUES (?, 'WELCOME')", (user,))
    return True


def redeem_atomic(db: sqlite3.Connection, user: int, pause) -> bool:
    pause()
    db.execute("BEGIN IMMEDIATE")
    changed = db.execute(
        "UPDATE coupon SET uses_left = uses_left - 1 WHERE code='WELCOME' AND uses_left > 0"
    ).rowcount
    if changed:
        db.execute("INSERT INTO redemption VALUES (?, 'WELCOME')", (user,))
    db.execute("COMMIT")
    return changed == 1


def run(redeem, attempts: int = 20) -> int:
    """Fire `attempts` simultaneous redemptions of a single-use coupon; return how many succeeded."""
    with tempfile.TemporaryDirectory() as tmp:
        path = str(Path(tmp) / "shop.db")
        setup(path)
        barrier = threading.Barrier(attempts)
        results: list[bool] = []

        def worker(user: int) -> None:
            db = sqlite3.connect(path, timeout=10, isolation_level=None)
            try:
                results.append(redeem(db, user, barrier.wait))
            finally:
                db.close()

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(attempts)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        if len(results) != attempts:
            sys.exit("a worker failed")
        return sum(results)


if __name__ == "__main__":
    print("check-then-act:", run(redeem_racy), "of 20 redeemed a single-use coupon")
    print("atomic update: ", run(redeem_atomic), "of 20 redeemed a single-use coupon")
