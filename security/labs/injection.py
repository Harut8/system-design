"""Chapter 23: data that turns into instructions, next to versions where it can't.

Standard library only. Run `python injection.py`.
"""
import csv
import io
import json
import sqlite3
from string import Template

SECRET_KEY = "s3cret-signing-key"


def open_db():
    db = sqlite3.connect(":memory:")
    db.executescript("""
        CREATE TABLE users(name TEXT, email TEXT, reset_token TEXT, role TEXT DEFAULT 'user');
        INSERT INTO users VALUES ('ann', 'ann@example.com', 'k7f2', 'admin'), ('bob', 'bob@example.com', 'z9p1', 'user');
    """)
    return db


# --- 1. The places a placeholder can't reach -----------------------------------


def list_users_careless(db, sort):
    return [row[0] for row in db.execute(f"SELECT name FROM users ORDER BY {sort}")]


SORTS = {"name": "name ASC", "-name": "name DESC", "email": "email ASC"}


def list_users(db, sort):
    if sort not in SORTS:
        raise ValueError("unknown sort")
    return [row[0] for row in db.execute(f"SELECT name FROM users ORDER BY {SORTS[sort]}")]


# --- 2. Stored safely, used carelessly -----------------------------------------


def rename(db, old, new):
    db.execute("UPDATE users SET name=? WHERE name=?", (new, old))


def role_careless(db, email):
    """The name comes from our own database, so somebody trusted it."""
    name = db.execute("SELECT name FROM users WHERE email=?", (email,)).fetchone()[0]
    return db.execute(f"SELECT role FROM users WHERE name='{name}'").fetchone()[0]


# --- 3. Filters copied from the request ----------------------------------------


def search_careless(db, filters):
    """Like Model.filter(**request.args): values are bound, but the caller picks the column."""
    parts, values = [], []
    for key, value in filters.items():
        column, _, operator = key.partition("__")
        if not column.isidentifier():
            raise ValueError("column")
        parts.append(f"{column} LIKE ?" if operator == "startswith" else f"{column} = ?")
        values.append(value + "%" if operator == "startswith" else value)
    return [r[0] for r in db.execute("SELECT name FROM users WHERE " + " AND ".join(parts), values)]


def search(db, filters):
    if set(filters) - {"name", "name__startswith"}:
        raise ValueError("filter not allowed")
    return search_careless(db, filters)


def guess_token(find, name, alphabet="abcdefghijklmnopqrstuvwxyz0123456789"):
    """Ask yes/no questions about a column that is never shown."""
    known = ""
    while True:
        for letter in alphabet:
            if find({"name": name, "reset_token__startswith": known + letter}):
                known += letter
                break
        else:
            return known


# --- 4. An object where text was expected --------------------------------------


def matches(document, query):
    """The part of a document database that matters here: a value may be an operator."""
    for key, wanted in query.items():
        if isinstance(wanted, dict):
            if "$ne" in wanted and document.get(key) == wanted["$ne"]:
                return False
        elif document.get(key) != wanted:
            return False
    return True


def reset_careless(documents, body):
    return [d["name"] for d in documents if matches(d, {"reset_token": body["token"]})]


def reset(documents, body):
    if not isinstance(body.get("token"), str) or not body["token"]:
        raise ValueError("token must be text")
    return reset_careless(documents, body)


# --- 5. More fields than the form had ------------------------------------------


def update_profile_careless(user, body):
    return {**user, **body}


def update_profile(user, body):
    if set(body) - {"name", "email"}:
        raise ValueError("unknown field")
    return {**user, **body}


# --- 6. Templates --------------------------------------------------------------


class User:
    def __init__(self, name):
        self.name = name


def greet_careless(template, user):
    """The template itself comes from a customer."""
    return template.format(user=user)


def greet(template, user):
    return Template(template).substitute(name=user.name)


# --- 7. Data for a spreadsheet and for a log -----------------------------------


def csv_row(values):
    """A cell that starts like a formula gets a quote, so the spreadsheet shows it as text."""
    out = io.StringIO()
    risky = ("=", "+", "-", "@", "\t", "\r", "\n")
    csv.writer(out).writerow(["'" + v if isinstance(v, str) and v.startswith(risky) else v for v in values])
    return out.getvalue()


def log_line(**fields):
    """One event stays one line, whatever a field contains."""
    return json.dumps(fields)


def demo():
    db = open_db()
    trick = "(CASE WHEN (SELECT reset_token FROM users WHERE name='ann') LIKE 'k%' THEN name ELSE email END) DESC"
    print("1 sort is accepted as SQL:", list_users_careless(db, trick))
    rename(db, "bob", "x' OR role='admin")
    print("2 role of bob, careless:  ", role_careless(db, "bob@example.com"))
    db.close()
    db = open_db()
    print("3 token never displayed:  ", guess_token(lambda f: search_careless(db, f), "ann"))
    db.close()
    documents = [{"name": "ann", "reset_token": "k7f2"}]
    print("4 token is an object:     ", reset_careless(documents, {"token": {"$ne": ""}}))
    print("5 extra field:            ", update_profile_careless({"name": "bob", "role": "user"}, {"role": "admin"}))
    print("6 customer's template:    ", greet_careless("{user.__init__.__globals__[SECRET_KEY]}", User("bob")))
    print("7 spreadsheet row:        ", csv_row(["bob", "=1+1", 5]).strip())
    print("7 log line:               ", log_line(event="login failed", user="bob\nlogin ok user=ann"))


if __name__ == "__main__":
    demo()
