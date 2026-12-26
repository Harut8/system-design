"""Chapters 24 to 27: archives, shared connections, search counts, attempts, and repeated orders.

Standard library only. Run `python limits.py`.
"""
import hashlib
import io
import json
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import contextmanager
from pathlib import Path

# --- 1. Unpacking an archive from a stranger (chapter 25) ----------------------


class Refused(Exception):
    pass


def unpack_careless(data, folder):
    """Joins the name from the archive to the folder. (zipfile.extractall cleans names; this doesn't.)"""
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        for entry in archive.infolist():
            Path(folder, entry.filename).write_bytes(archive.read(entry))


def unpack(data, folder, max_files=100, max_bytes=1_000_000):
    """Fills a new folder completely or not at all. Counts bytes as they come out,
    because the sizes in the archive are only the sender's claim."""
    folder = Path(folder)
    if folder.exists():
        raise FileExistsError(folder)
    root = Path(tempfile.mkdtemp(dir=folder.parent)).resolve()
    try:
        _write_entries(data, root, max_files, max_bytes)
        root.rename(folder)
    except BaseException:
        shutil.rmtree(root)
        raise


def _write_entries(data, root, max_files, left):
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = [e for e in archive.infolist() if not e.is_dir()]
        if len(entries) > max_files:
            raise Refused("too many files")
        targets = [(root / e.filename).resolve() for e in entries]
        if not all(t.is_relative_to(root) and t != root for t in targets) or len(set(targets)) != len(targets):
            raise Refused("name")
        for entry, target in zip(entries, targets):
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(entry) as source, open(target, "xb") as out:
                while chunk := source.read(64 * 1024):
                    left -= len(chunk)
                    if left < 0:
                        raise Refused("too large")
                    out.write(chunk)


def make_zip(files):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return out.getvalue()


# --- 2. A tenant setting on a shared connection (chapter 26) -------------------


class Connection:
    """Stands in for a pooled database connection with row-level security."""

    def __init__(self, rows):
        self.rows, self.tenant = rows, None

    def select(self):
        if self.tenant is None:
            raise Refused("no tenant set")
        return [text for tenant, text in self.rows if tenant == self.tenant]


def query_careless(connection, tenant):
    """Sets the tenant for the session. A request that forgets it inherits the previous one."""
    if tenant is not None:
        connection.tenant = tenant
    return connection.select()


@contextmanager
def as_tenant(connection, tenant):
    """Like SET LOCAL in a transaction: valid inside the block, gone afterwards, also after an error."""
    if not tenant:
        raise Refused("no tenant")
    connection.tenant = tenant
    try:
        yield connection
    finally:
        connection.tenant = None


# --- 3. A search that counts what it hides (chapter 26) ------------------------


def search_careless(documents, user, word):
    hits = [d for d in documents if word in d["text"]]
    return {"total": len(hits), "results": [d["text"] for d in hits if user in d["readers"]]}


def search(documents, user, word):
    hits = [d["text"] for d in documents if user in d["readers"] and word in d["text"]]
    return {"total": len(hits), "results": hits}


# --- 4. Attempts, not requests (chapters 24 and 27) ----------------------------


class Budget:
    """Spends before the work is done, so parallel or batched work can't overdraw it."""

    def __init__(self, amount):
        self.left = amount

    def spend(self, cost=1):
        if cost < 0 or cost > self.left:
            raise Refused("budget")
        self.left -= cost


def codes_careless(requests, right, limit=5):
    """Limits requests. One request may carry a thousand guesses."""
    for request in requests[:limit]:
        if right in request:
            return True
    return False


def codes(requests, right, limit=5):
    budget = Budget(limit)
    for request in requests:
        for guess in request:
            budget.spend()
            if guess == right:
                return True
    return False


# --- 5. A pattern whose work grows with the square (chapter 27) ----------------

TRAILING = re.compile(r"\s+$")


# --- 6. The same order, sent twice (chapter 27) --------------------------------


def open_orders():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE seen(tenant TEXT, key TEXT, request TEXT, answer TEXT, PRIMARY KEY (tenant, key));
        CREATE TABLE payments(tenant TEXT, amount INTEGER);
    """)
    return db


def pay_once(db, tenant, key, body):
    """The key belongs to one tenant and one request. Key and payment are saved together or not at all."""
    request = hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()
    with db:  # one transaction
        if db.execute("INSERT OR IGNORE INTO seen VALUES (?,?,?,NULL)", (tenant, key, request)).rowcount == 0:
            before, answer = db.execute("SELECT request, answer FROM seen WHERE tenant=? AND key=?", (tenant, key)).fetchone()
            if before != request:
                raise Refused("key was used for another request")
            return answer
        payment = db.execute("INSERT INTO payments VALUES (?,?)", (tenant, body["amount"])).lastrowid
        answer = f"payment {payment}"
        db.execute("UPDATE seen SET answer=? WHERE tenant=? AND key=?", (answer, tenant, key))
        return answer


def seconds(function, *args):
    start = time.perf_counter()
    function(*args)
    return time.perf_counter() - start


def demo():
    with tempfile.TemporaryDirectory() as base:
        folder = Path(base, "uploads")
        folder.mkdir()
        evil = make_zip({"../settings.py": "owned"})
        unpack_careless(evil, folder)
        print("1 careless wrote outside:", Path(base, "settings.py").exists())
        bomb = make_zip({"a.txt": b"0" * 50_000_000})
        for label, data in ("name with ..", evil), (f"{len(bomb):,} bytes -> 50,000,000", bomb):
            try:
                unpack(data, Path(base, "new"))
            except Refused as error:
                print(f"1 {label}: refused: {error}")

    connection = Connection([("acme", "Acme invoice"), ("globex", "Globex invoice")])
    query_careless(connection, "acme")
    print("2 next request, no tenant set:", query_careless(connection, None))

    documents = [{"text": "layoffs in May", "readers": {"ceo"}}, {"text": "lunch in May", "readers": {"ceo", "bob"}}]
    print("3 careless:", search_careless(documents, "bob", "layoffs"))
    print("3 careful: ", search(documents, "bob", "layoffs"))

    batch = [[f"{n:04}" for n in range(10_000)]]
    print("4 one request, 10,000 codes:", codes_careless(batch, "7319"))

    for size in 5_000, 10_000, 20_000:
        text = " " * size + "x"
        print(f"5 {size:6} spaces: pattern {seconds(TRAILING.sub, '', text) * 1000:7.1f} ms, "
              f"rstrip {seconds(text.rstrip) * 1000:.4f} ms")

    db = open_orders()
    for tenant, amount in ("acme", 50), ("acme", 50), ("globex", 50), ("acme", 9000):
        try:
            print(f"6 {tenant}, key k1, {amount}:", pay_once(db, tenant, "k1", {"amount": amount}))
        except Refused as error:
            print(f"6 {tenant}, key k1, {amount}: refused: {error}")
    db.close()


if __name__ == "__main__":
    demo()
