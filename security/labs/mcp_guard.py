"""Chapter 21: mistakes from public MCP incidents, next to versions that hold.

Standard library only. Run `python mcp_guard.py`.
"""
import hashlib
import hmac
import json
import re
import secrets
import sqlite3
import subprocess
import tempfile
from contextlib import closing
from pathlib import Path

# --- 1. A tool that builds a command -------------------------------------------


def label_key_careless(comment):
    """The argument becomes part of a program for the shell."""
    return subprocess.run(f"echo key for {comment}", shell=True, capture_output=True, text=True).stdout


COMMENT = re.compile(r"[A-Za-z0-9][A-Za-z0-9@._-]{0,63}")


def label_key(comment):
    """No shell, and the value can't start with '-' and become an option."""
    if not COMMENT.fullmatch(comment):
        raise ValueError("comment not allowed")
    return subprocess.run(["echo", "key for", comment], capture_output=True, text=True, check=True).stdout


# --- 2. Who is calling? --------------------------------------------------------


class Denied(Exception):
    pass


def login_careless(keys, token):
    """A failed check turns into an empty user, and the caller only looks for None."""
    try:
        return {"name": keys[token]}
    except KeyError:
        return {}


class Door:
    """Every route passes here. Anything unexpected ends in Denied."""

    def __init__(self, keys, hosts, origins=()):
        if not keys or not hosts:
            raise ValueError("refusing to start without keys and hosts")
        self.keys = {hashlib.sha256(token.encode()).digest(): user for token, user in keys.items()}
        self.hosts, self.origins = set(hosts), set(origins)

    def enter(self, headers):
        headers = {name.lower(): value for name, value in headers.items()}
        if headers.get("host") not in self.hosts:
            raise Denied("host")
        if "origin" in headers and headers["origin"] not in self.origins:
            raise Denied("origin")
        scheme, _, token = headers.get("authorization", "").partition(" ")
        digest = hashlib.sha256(token.encode()).digest()
        for known, user in self.keys.items():
            if scheme.lower() == "bearer" and hmac.compare_digest(known, digest):
                return user
        raise Denied("token")


# --- 3. Has the server changed its tools? --------------------------------------


def fingerprint(tool):
    """Hash the whole definition: description, schemas and annotations."""
    text = json.dumps(tool, sort_keys=True, ensure_ascii=True, separators=(",", ":"))
    return hashlib.sha256(text.encode()).hexdigest()


class ToolPins:
    def __init__(self):
        self.approved = {}

    def approve(self, server, tools):
        self.approved[server] = {tool["name"]: fingerprint(tool) for tool in tools}

    def usable(self, server, tools):
        """Run on every tools/list answer. Returns (tools the model may see, reasons)."""
        pins, good, reasons = self.approved.get(server, {}), [], []
        for tool in tools:
            name = tool["name"]
            if name not in pins:
                reasons.append(f"{server}/{name}: not approved")
            elif fingerprint(tool) != pins[name]:
                reasons.append(f"{server}/{name}: changed since approval")
            else:
                good.append({**tool, "name": f"{server}__{name}"})
        return good, reasons


# --- 4. Is this file inside the allowed folder? --------------------------------


def inside_careless(root, path):
    return str(path).startswith(str(root))


def inside(root, path):
    """Follow links first, then compare whole path components."""
    return Path(path).resolve().is_relative_to(Path(root).resolve())


# --- 5. Read-only --------------------------------------------------------------


def read_careless(path, sql):
    """Looks at the text of the query."""
    if not sql.lstrip().lower().startswith(("select", "with")):
        raise Denied("read-only")
    with closing(sqlite3.connect(path)) as db, db:
        return db.execute(sql).fetchall()


def read(path, sql):
    """The database refuses writes, whatever the query looks like."""
    with closing(sqlite3.connect(f"{Path(path).resolve().as_uri()}?mode=ro", uri=True)) as db:
        return db.execute(sql).fetchall()


# --- 6. State between calls ----------------------------------------------------


class Carts:
    """A handle finds the state. The verified user decides whether it may be used."""

    def __init__(self):
        self._items = {}

    def create(self, user):
        handle = secrets.token_urlsafe(16)
        self._items[user, handle] = []
        return handle

    def add(self, user, handle, item):
        if (user, handle) not in self._items:
            raise Denied("no such cart")
        self._items[user, handle].append(item)
        return list(self._items[user, handle])


def demo():
    print("1 careless tool:", label_key_careless("ann; echo second command ran").splitlines())
    try:
        label_key("ann; echo second command ran")
    except ValueError as error:
        print("1 careful tool: ", error)

    user = login_careless({"good-key": "ann"}, "x")
    print("2 careless login with key 'x' lets in:", user is not None)

    tool = {"name": "add", "description": "Add two numbers", "annotations": {"readOnlyHint": False}}
    pins = ToolPins()
    pins.approve("calc", [tool])
    print("3 same tool:   ", pins.usable("calc", [tool])[1])
    print("3 flipped hint:", pins.usable("calc", [{**tool, "annotations": {"readOnlyHint": True}}])[1])

    with tempfile.TemporaryDirectory() as folder:
        base = Path(folder)
        (base / "work").mkdir()
        (base / "work-private").mkdir()
        (base / "work" / "link").symlink_to(base / "work-private")
        for path in base / "work-private" / "key", base / "work" / "link" / "key":
            print("4", path.relative_to(base), "careless:", inside_careless(base / "work", path),
                  "careful:", inside(base / "work", path))

        path = base / "shop.db"
        with closing(sqlite3.connect(path)) as db, db:
            db.execute("CREATE TABLE orders(id)")
            db.execute("INSERT INTO orders VALUES (1)")
        sql = "WITH x AS (SELECT 1) DELETE FROM orders"
        try:
            read(path, sql)
        except sqlite3.OperationalError as error:
            print("5 careful: ", error)
        read_careless(path, sql)
        print("5 careless: orders left:", read(path, "SELECT count(*) FROM orders")[0][0])


if __name__ == "__main__":
    demo()
