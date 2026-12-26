"""Checking a password: every step from == to Argon2id, and what each step fixes (chapter 20)."""

import base64
import hashlib
import hmac
import unicodedata

import bcrypt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MAX_LENGTH = 1024  # characters: hashing must not become a way to keep the server busy


# 1. What == does inside: it stops at the first difference
def equals_counting(a: str, b: str) -> tuple[bool, int]:
    steps = 0
    if len(a) != len(b):
        return False, steps
    for x, y in zip(a, b):
        steps += 1
        if x != y:
            return False, steps
    return True, steps


def guess_by_steps(secret: str, alphabet: str) -> tuple[str, int]:
    """Finds a secret from the number of steps alone. Real attackers must measure time instead."""
    known, tries = "", 0
    while len(known) < len(secret):
        best = ("", -1)
        for char in alphabet:
            tries += 1
            ok, steps = equals_counting(secret, (known + char).ljust(len(secret), "\0"))
            if ok:
                return known + char, tries
            best = max(best, (char, steps), key=lambda t: t[1])
        known += best[0]
    return known, tries


# 2. A fast hash without salt: one computation per guess, for all users together
def crack_unsalted(stolen: dict[str, str], guesses: list[str]) -> tuple[dict[str, str], int]:
    table = {hashlib.sha256(g.encode()).hexdigest(): g for g in guesses}
    return {user: table[h] for user, h in stolen.items() if h in table}, len(guesses)


# 3. With a salt: one computation per guess and user
def crack_salted(stolen: dict[str, tuple[bytes, str]], guesses: list[str]) -> tuple[dict[str, str], int]:
    found, work = {}, 0
    for user, (salt, h) in stolen.items():
        for g in guesses:
            work += 1
            if hashlib.sha256(salt + g.encode()).hexdigest() == h:
                found[user] = g
                break
    return found, work


# 4. What to use
class Passwords:
    """Argon2id for new passwords. Accepts old bcrypt values and replaces them at login."""

    def __init__(self, hasher: PasswordHasher | None = None):
        self.hasher = hasher or PasswordHasher(memory_cost=19456, time_cost=2, parallelism=1)
        self.dummy = self.hasher.hash("nobody has this password")

    @staticmethod
    def _clean(password: str) -> str:
        if len(password) > MAX_LENGTH:
            raise ValueError("password too long")
        return unicodedata.normalize("NFKC", password)  # the same key press, the same bytes

    def hash(self, password: str) -> str:
        return self.hasher.hash(self._clean(password))

    def check(self, stored: str | None, password: str) -> tuple[bool, str | None]:
        """Returns (correct, new value to store or None). `stored` is None if the user doesn't exist."""
        password = self._clean(password)
        if stored is None:
            self._verify(self.dummy, password)  # take as long as for a real user
            return False, None
        if stored.startswith("$2"):
            raw = password.encode()
            ok = len(raw) <= 72 and bcrypt.checkpw(raw, stored.encode())
            return ok, self.hash(password) if ok else None
        ok = self._verify(stored, password)
        renew = ok and self.hasher.check_needs_rehash(stored)
        return ok, self.hash(password) if renew else None

    def _verify(self, stored: str, password: str) -> bool:
        try:
            return self.hasher.verify(stored, password)
        except (VerificationError, InvalidHashError):  # wrong password or damaged value: both mean no
            return False


# 5. If it has to be bcrypt: get past the 72 bytes, and mix in a key kept outside the database
def bcrypt_input(password: str, pepper: bytes) -> bytes:
    digest = hmac.new(pepper, password.encode(), hashlib.sha256).digest()
    return base64.b64encode(digest)  # 44 characters, never a zero byte


if __name__ == "__main__":
    print("steps:", equals_counting("s3cret", "x3cret")[1], "vs", equals_counting("s3cret", "s3crex")[1])
    print("found by counting steps:", guess_by_steps("4f9a1c", "0123456789abcdef"), "instead of up to", 16**6)

    guesses = ["123456", "password", "qwerty", "summer2026"]
    users = {"ann": "summer2026", "ben": "summer2026", "cat": "qwerty"}
    plain = {u: hashlib.sha256(p.encode()).hexdigest() for u, p in users.items()}
    salted = {u: (u.encode() * 4, hashlib.sha256(u.encode() * 4 + p.encode()).hexdigest()) for u, p in users.items()}
    print("same password visible without salt:", plain["ann"] == plain["ben"], "/ with salt:", salted["ann"][1] == salted["ben"][1])
    print("work without salt:", crack_unsalted(plain, guesses)[1], "/ with salt:", crack_salted(salted, guesses)[1])

    pw = Passwords()
    print("hash twice, compare with ==:", pw.hash("hunter2") == pw.hash("hunter2"))
    print("library check:", pw.check(pw.hash("hunter2"), "hunter2")[0])
