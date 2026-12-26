"""Hashing, signing and caching code that looks right and isn't, next to a version that is (chapter 19)."""

import functools
import hashlib
import hmac
import json
import time


# 1. A hash hides nothing when all inputs can be tried
def unhash_phone(digest: str, prefix: str, digits: int) -> str | None:
    for n in range(10**digits):
        phone = f"{prefix}{n:0{digits}d}"
        if hashlib.sha256(phone.encode()).hexdigest() == digest:
            return phone
    return None


def pseudonym(key: bytes, phone: str) -> str:
    """Without the key, guesses can't be checked. With it, they can: guard the key."""
    return hmac.new(key, phone.encode(), hashlib.sha256).hexdigest()


# 2. The signature is checked, and something else is used
def mac(key: bytes, data: bytes) -> str:
    return hmac.new(key, data, hashlib.sha256).hexdigest()


def amount_trusting(key: bytes, request: dict) -> int:
    if not hmac.compare_digest(mac(key, request["signed"]), request["signature"]):
        raise PermissionError("bad signature")
    return request["amount"]  # this field was never signed


def amount_verified(key: bytes, request: dict) -> int:
    if not hmac.compare_digest(mac(key, request["signed"]), request["signature"]):
        raise PermissionError("bad signature")
    return json.loads(request["signed"])["amount"]  # only what was verified


# 3. One key for several purposes
def token(key: bytes, purpose: str, user: str) -> str:
    return mac(key, json.dumps([purpose, user]).encode())


# 4. A cache that forgets what the answer depended on
ROLE = {("acme", 7): "admin", ("globex", 7): "viewer"}


def make_role_lookups():
    cache: dict = {}

    def by_user(tenant: str, user: int) -> str:
        return cache.setdefault(user, ROLE[tenant, user])  # the tenant is missing from the key

    def by_tenant_and_user(tenant: str, user: int) -> str:
        return cache.setdefault((tenant, user), ROLE[tenant, user])

    return by_user, by_tenant_and_user


# 5. Everybody gets the same list
@functools.lru_cache
def default_scopes_shared() -> list[str]:
    return ["read"]


@functools.lru_cache
def default_scopes_frozen() -> tuple[str, ...]:
    return ("read",)


# 6. A cached "valid" that outlives the token
class TokenCache:
    def __init__(self, ttl: float, clock=time.time):
        self.ttl, self.clock, self.seen = ttl, clock, {}

    def remember_careless(self, tok: str, expires: float) -> None:
        self.seen[tok] = self.clock() + self.ttl

    def remember(self, tok: str, expires: float) -> None:
        self.seen[tok] = min(self.clock() + self.ttl, expires)

    def valid(self, tok: str) -> bool:
        return self.seen.get(tok, 0) > self.clock()


# 7. Two spellings, one account
def reset_careless(accounts: dict[str, str], typed: str) -> str | None:
    """Returns the address the reset link is sent to."""
    return typed if any(a.upper() == typed.upper() for a in accounts) else None


def reset(accounts: dict[str, str], typed: str) -> str | None:
    return next((a for a in accounts if a.upper() == typed.upper()), None)  # the stored address


if __name__ == "__main__":
    digest = hashlib.sha256(b"+37400004217").hexdigest()
    print("phone behind the hash:", unhash_phone(digest, "+37400", 6))

    key = b"k" * 32
    body = b'{"amount": 1}'
    request = {"signed": body, "signature": mac(key, body), "amount": 1000}
    print("amount used:", amount_trusting(key, request), "/ amount signed:", amount_verified(key, request))

    careless, careful = make_role_lookups()
    print("user 7 at globex:", (careless("acme", 7), careless("globex", 7))[1], "/", careful("globex", 7))

    default_scopes_shared().append("admin")
    print("default scopes for the next user:", default_scopes_shared(), "/", default_scopes_frozen())

    print("reset link goes to:", reset_careless({"mike@example.com": ""}, "mıke@example.com"),
          "/", reset({"mike@example.com": ""}, "mıke@example.com"))
