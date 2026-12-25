"""A second-factor login flow whose rules each correspond to a public incident (security/08).

In-memory dicts stand in for your database so the rules stay visible. In production every
"check and consume" below must be one atomic database operation (security/04).
Needs: pip install -r requirements.txt
"""

import hashlib
import hmac
import secrets
import struct
import time
from dataclasses import dataclass, field

from webauthn import verify_authentication_response
from webauthn.helpers import base64url_to_bytes
from webauthn.helpers.exceptions import InvalidAuthenticationResponse

RP_ID = "app.example"
ORIGIN = "https://app.example"  # from configuration, never from the request
OTP_STEP = 30
OTP_DRIFT = 1  # accept one step either side, as RFC 6238 suggests
OTP_BUDGET = 5  # wrong codes per account, across all sessions, before the factor locks
PENDING_TTL = 300


class Denied(Exception):
    pass


@dataclass
class Passkey:
    public_key: bytes
    sign_count: int = 0


@dataclass
class User:
    id: str
    email: str  # verified address
    otp_secret: bytes
    passkeys: dict[str, Passkey] = field(default_factory=dict)
    otp_failures: int = 0
    otp_last_step: int = -1


@dataclass
class Pending:
    """Proof of the first factor only. It is not a session and opens nothing else."""

    user_id: str
    expires: float
    challenge: bytes


def totp(secret: bytes, step: int) -> str:
    digest = hmac.new(secret, struct.pack(">Q", step), hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return f"{code % 1_000_000:06d}"


class Login:
    def __init__(self, users: dict[str, User], clock=time.time):
        self.users = users
        self.clock = clock
        self.pending: dict[str, Pending] = {}
        self.sessions: dict[str, str] = {}

    def first_factor_ok(self, user_id: str) -> str:
        """Call after the password check. Returns a pending token, never a session."""
        token = secrets.token_urlsafe(32)
        self.pending[token] = Pending(user_id, self.clock() + PENDING_TTL, secrets.token_bytes(32))
        return token

    def _pending(self, token: str) -> tuple[Pending, User]:
        p = self.pending.get(token)
        if p is None or p.expires < self.clock():
            raise Denied("login expired")
        return p, self.users[p.user_id]

    def _finish(self, token: str, user: User) -> str:
        del self.pending[token]
        session = secrets.token_urlsafe(32)
        self.sessions[session] = user.id
        return session

    def with_otp(self, token: str, code: str) -> str:
        _, user = self._pending(token)
        if user.otp_failures >= OTP_BUDGET:
            raise Denied("code entry locked; use another factor")
        now = int(self.clock()) // OTP_STEP
        for step in range(now - OTP_DRIFT, now + OTP_DRIFT + 1):
            # step > otp_last_step: a code that already worked never works again.
            if step > user.otp_last_step and hmac.compare_digest(totp(user.otp_secret, step).encode(), code.encode()):
                user.otp_last_step = step
                user.otp_failures = 0
                return self._finish(token, user)
        user.otp_failures += 1  # on the account, so a new login attempt does not reset it
        raise Denied("wrong code")

    def with_passkey(self, token: str, credential: dict) -> str:
        p, user = self._pending(token)
        challenge, p.challenge = p.challenge, secrets.token_bytes(32)  # single use, even on failure
        passkey = user.passkeys.get(credential.get("id"))
        if passkey is None:  # looked up under this user, not in a global table
            raise Denied("unknown passkey")
        try:
            result = verify_authentication_response(
                credential=credential,
                expected_challenge=challenge,
                expected_rp_id=RP_ID,
                expected_origin=ORIGIN,
                credential_public_key=passkey.public_key,
                credential_current_sign_count=passkey.sign_count,
                require_user_verification=True,  # the library default is False
            )
        except InvalidAuthenticationResponse as e:
            raise Denied("passkey rejected") from e
        handle = credential["response"].get("userHandle")
        if handle and base64url_to_bytes(handle) != user.id.encode():
            raise Denied("passkey belongs to another account")
        passkey.sign_count = result.new_sign_count
        return self._finish(token, user)


def reset_recipient(users: dict[str, User], body: dict) -> str | None:
    """Where to send a reset link: the stored address, and only for a single string."""
    email = body.get("email")
    if not isinstance(email, str):
        raise Denied("email must be one string")
    for user in users.values():
        if user.email == email.strip().lower():
            return user.email  # the database's value, not the request's
    return None  # the caller answers the same either way


def guess_probability(attempts_per_day: float, days: float, valid_codes: int = 3) -> float:
    """Chance that random guessing of a 6-digit code succeeds at least once."""
    return 1 - (1 - valid_codes / 1_000_000) ** (attempts_per_day * days)


if __name__ == "__main__":
    print(f"no limit, 24 guesses/s for 70 min, 7 valid codes: {guess_probability(24 * 70 * 60, 1, 7):.0%}")
    print(f"5 guesses per 15 min, one day:  {guess_probability(480, 1):.2%}")
    print(f"5 guesses per 15 min, one year: {guess_probability(480, 365):.0%}")
