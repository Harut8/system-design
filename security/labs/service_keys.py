"""Chapter 22: API keys, internal service calls and webhook secrets.

Standard library only. Run `python service_keys.py`.
"""
import hashlib
import hmac
import json
import secrets
import time
from dataclasses import dataclass

# --- 1. Reading a secret at startup --------------------------------------------

PLACEHOLDERS = ("change", "example", "default", "secret", "test", "internal", "placeholder", "your")


def load_secret(environment, name):
    """Stop at startup: missing, short or copied from the example file."""
    value = environment.get(name, "").strip()
    if len(value) < 32 or any(word in value.lower() for word in PLACEHOLDERS):
        raise RuntimeError(f"{name} is missing, too short or a placeholder")
    return value.encode()


# --- 2. API keys that you issue ------------------------------------------------


class Denied(Exception):
    pass


@dataclass
class ApiKey:
    tenant: str
    owner: str
    scopes: frozenset
    expires: float
    revoked: bool = False


class ApiKeys:
    def __init__(self, active_owners):
        self.active_owners = active_owners  # shared with the login system, not a copy
        self.rows = {}

    def issue(self, tenant, owner, scopes, days, now=None):
        key = "acme_live_" + secrets.token_urlsafe(32)
        expires = (now or time.time()) + days * 86400
        self.rows[self._digest(key)] = ApiKey(tenant, owner, frozenset(scopes), expires)
        return key  # shown once, only the hash is stored

    @staticmethod
    def _digest(key):
        return hashlib.sha256(key.encode()).hexdigest()

    def check_careless(self, key):
        """Answers "do we know this key?" and nothing else."""
        return self.rows.get(self._digest(key))

    def check(self, key, scope, tenant, now=None):
        """Answers "may this key do this, for this customer, today?"."""
        row = self.rows.get(self._digest(key))
        if row is None or row.revoked or (now or time.time()) >= row.expires or row.owner not in self.active_owners:
            raise Denied("key")
        if scope not in row.scopes or tenant != row.tenant:
            raise Denied("permission")
        return row


# --- 3. One service calls another ----------------------------------------------


def internal_careless(shared, headers):
    """One key for all services, and the caller says who the user is."""
    if headers.get("X-Internal-Key") != shared:
        raise Denied("key")
    return headers.get("X-User")


def _message(caller, audience, method, target, body, stamp, nonce, user):
    parts = [caller, audience, method, target, hashlib.sha256(body).hexdigest(), stamp, nonce, user]
    return json.dumps(parts).encode()  # a list keeps the borders between the fields


def sign_call(key, caller, audience, method, target, body, user="", now=None):
    stamp, nonce = int(now or time.time()), secrets.token_hex(16)
    mac = hmac.new(key, _message(caller, audience, method, target, body, stamp, nonce, user), hashlib.sha256)
    return {"caller": caller, "stamp": stamp, "nonce": nonce, "user": user, "mac": mac.hexdigest()}


class InternalApi:
    """Each caller has its own key and its own list of permitted routes."""

    def __init__(self, name, keys, allowed, window=60):
        self.name, self.keys, self.allowed, self.window = name, keys, allowed, window
        self.seen = {}

    def receive(self, method, target, body, signed, now=None):
        now = now or time.time()
        caller = signed["caller"]
        key = self.keys.get(caller)
        if key is None:
            raise Denied("caller")
        message = _message(caller, self.name, method, target, body, signed["stamp"], signed["nonce"], signed["user"])
        if not hmac.compare_digest(hmac.new(key, message, hashlib.sha256).hexdigest(), signed["mac"]):
            raise Denied("signature")
        if abs(now - signed["stamp"]) > self.window:
            raise Denied("age")
        self.seen = {k: t for k, t in self.seen.items() if t > now}
        if (caller, signed["nonce"]) in self.seen:
            raise Denied("repeat")
        self.seen[caller, signed["nonce"]] = now + 2 * self.window
        if (method, target.split("?")[0]) not in self.allowed.get(caller, ()):
            raise Denied("permission")
        return caller, signed["user"]


# --- 4. Webhooks with a secret per customer, and rotation ----------------------


def sign_webhook(secret, event_id, stamp, body):
    return hmac.new(secret, f"{event_id}.{stamp}.".encode() + body, hashlib.sha256).hexdigest()


def verify_webhook(active_secrets, event_id, stamp, body, signatures, now=None, window=300):
    """During rotation two secrets are active. No secret at all is an error, not a pass."""
    if not active_secrets or not all(active_secrets):
        raise RuntimeError("no webhook secret configured")
    if abs((now or time.time()) - int(stamp)) > window:
        raise Denied("age")
    expected = [sign_webhook(secret, event_id, stamp, body) for secret in active_secrets]
    if not any(hmac.compare_digest(good, given) for good in expected for given in signatures):
        raise Denied("signature")


def attempt(label, function, *args, **kwargs):
    try:
        print(f"{label:38}", function(*args, **kwargs))
    except (Denied, RuntimeError) as error:
        print(f"{label:38} refused: {error}")


def demo():
    attempt("start with the example file's key", load_secret, {"INTERNAL_KEY": "change-me-internal-service-key-0001"}, "INTERNAL_KEY")

    owners = {"ann"}
    keys = ApiKeys(owners)
    key = keys.issue("acme", "ann", ["orders:read"], days=90)
    owners.remove("ann")  # Ann leaves the company
    print(f"{'careless, after Ann has left':38}", keys.check_careless(key) is not None)
    attempt("careful, after Ann has left", keys.check, key, "orders:read", "acme")

    attempt("shared key, user of my choice", internal_careless, "k", {"X-Internal-Key": "k", "X-User": "admin"})

    mail_key, billing_key = secrets.token_bytes(32), secrets.token_bytes(32)
    api = InternalApi("ledger", {"mail": mail_key, "billing": billing_key},
                      {"billing": {("POST", "/refunds")}, "mail": {("GET", "/invoices")}})
    call = sign_call(billing_key, "billing", "ledger", "POST", "/refunds", b'{"amount":5}', user="ann")
    attempt("billing refunds", api.receive, "POST", "/refunds", b'{"amount":5}', call)
    attempt("the same call again", api.receive, "POST", "/refunds", b'{"amount":5}', call)
    attempt("other amount, same signature", api.receive, "POST", "/refunds", b'{"amount":500}', call)
    stolen = sign_call(mail_key, "mail", "ledger", "POST", "/refunds", b'{"amount":5}', user="ann")
    attempt("refund with the mail service's key", api.receive, "POST", "/refunds", b'{"amount":5}', stolen)


if __name__ == "__main__":
    demo()
