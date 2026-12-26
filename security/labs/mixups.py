"""Three ways to give one person another person's result (chapters 13, 14 and 16)."""

import asyncio
import contextvars
import hashlib


# 1. Request state in a shared variable
current_user = None
request_user: contextvars.ContextVar[str] = contextvars.ContextVar("request_user")


async def statement_shared(user: str) -> str:
    global current_user
    current_user = user
    await asyncio.sleep(0)  # any await: another request runs here
    return f"statement of {current_user}"


async def statement_isolated(user: str) -> str:
    request_user.set(user)
    await asyncio.sleep(0)
    return f"statement of {request_user.get()}"


async def two_at_once(handler) -> dict[str, str]:
    users = ["alice", "bob"]
    # gather() runs each coroutine as a task with its own context, as web frameworks do.
    return dict(zip(users, await asyncio.gather(*map(handler, users))))


# 2. A cache key made by joining variable-length fields
def key_joined(*fields: bytes) -> str:
    return hashlib.sha256(b"".join(fields)).hexdigest()


def key_framed(*fields: bytes) -> str:
    h = hashlib.sha256()
    for field in fields:
        h.update(len(field).to_bytes(8, "big") + field)  # the length marks where a field ends
    return h.hexdigest()


class VerifiedCache:
    """Remembers which (proof, message) pairs passed an expensive check."""

    def __init__(self, key, check):
        self.key, self.check, self.passed = key, check, set()

    def ok(self, proof: bytes, message: bytes) -> bool:
        k = self.key(proof, message)
        if k in self.passed:
            return True  # the real check is skipped, so the key has to be exact
        if self.check(proof, message):
            self.passed.add(k)
            return True
        return False


# 3. Rounding in the customer's favour, repeated
def convert(amount: int, rate_num: int, rate_den: int, *, favour_house: bool) -> int:
    """Integer conversion of the smallest units. Say who gets the remainder."""
    if amount <= 0:
        raise ValueError("amount must be positive")
    product = amount * rate_num
    return product // rate_den if favour_house else -(-product // rate_den)


if __name__ == "__main__":
    print("shared variable: ", asyncio.run(two_at_once(statement_shared)))
    print("context variable:", asyncio.run(two_at_once(statement_isolated)))

    check = lambda proof, message: proof == b"ok:" + message
    for name, key in ("joined", key_joined), ("framed", key_framed):
        cache = VerifiedCache(key, check)
        cache.ok(b"ok:pay", b"pay")
        print(f"{name} key accepts an unchecked pair:", cache.ok(b"ok:", b"paypay"))

    # 150 units of A are worth 1 of B. Convert 1 A at a time, 15,000 times.
    for name, house in ("round up", False), ("round down", True):
        got = sum(convert(1, 1, 150, favour_house=house) for _ in range(15_000))
        print(f"{name}: paid 15000 A, received {got} B, fair value {15_000 // 150} B")
