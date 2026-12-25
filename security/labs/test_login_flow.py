"""Each test is a rule that a public incident showed missing. See security/08.

Run with: python3 -m unittest -v test_login_flow   (needs requirements.txt)
"""

import hashlib
import json
import struct
import unittest

try:
    import cbor2
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.asymmetric import ec
    from webauthn.helpers import bytes_to_base64url as b64
except ImportError as e:
    raise unittest.SkipTest("pip install -r requirements.txt") from e

from login_flow import OTP_BUDGET, ORIGIN, RP_ID, Denied, Login, Passkey, User, reset_recipient, totp


class SoftwareAuthenticator:
    def __init__(self, user_id: str):
        self.key = ec.generate_private_key(ec.SECP256R1())
        self.id = b64(hashlib.sha256(user_id.encode()).digest())
        self.user_id = user_id

    def public_key(self) -> bytes:
        n = self.key.public_key().public_numbers()
        return cbor2.dumps({1: 2, 3: -7, -1: 1, -2: n.x.to_bytes(32, "big"), -3: n.y.to_bytes(32, "big")})

    def sign(self, challenge: bytes, *, origin=ORIGIN, verified=True, handle=None) -> dict:
        flags = 0x01 | (0x04 if verified else 0)
        auth_data = hashlib.sha256(RP_ID.encode()).digest() + bytes([flags]) + struct.pack(">I", 0)
        client = json.dumps({"type": "webauthn.get", "challenge": b64(challenge), "origin": origin}).encode()
        signature = self.key.sign(auth_data + hashlib.sha256(client).digest(), ec.ECDSA(hashes.SHA256()))
        return {
            "id": self.id, "rawId": self.id, "type": "public-key", "clientExtensionResults": {},
            "response": {"authenticatorData": b64(auth_data), "clientDataJSON": b64(client),
                         "signature": b64(signature), "userHandle": b64((handle or self.user_id).encode())},
        }


class LoginFlow(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000.0
        self.auth = {u: SoftwareAuthenticator(u) for u in ("alice", "mallory")}
        self.users = {
            u: User(u, f"{u}@app.example", f"secret-{u}".encode(), {a.id: Passkey(a.public_key())})
            for u, a in self.auth.items()
        }
        self.login = Login(self.users, clock=lambda: self.now)

    def code(self, user="alice", offset=0):
        return totp(self.users[user].otp_secret, int(self.now) // 30 + offset)

    def wrong_code(self):
        valid = {self.code(offset=o) for o in range(-1, 2)}
        return next(c for c in (f"{n:06d}" for n in range(10)) if c not in valid)

    def challenge(self, token):
        return self.login.pending[token].challenge

    def test_totp_matches_rfc6238_vector(self):
        self.assertEqual(totp(b"12345678901234567890", 59 // 30), "287082")

    def test_happy_paths(self):
        t = self.login.first_factor_ok("alice")
        self.assertIn(self.login.with_otp(t, self.code()), self.login.sessions)
        t = self.login.first_factor_ok("alice")
        self.assertIn(self.login.with_passkey(t, self.auth["alice"].sign(self.challenge(t))), self.login.sessions)

    # Better Auth GHSA-xg6x-h9c9-2m83: session usable before the second factor
    def test_first_factor_does_not_create_a_session(self):
        t = self.login.first_factor_ok("alice")
        self.assertNotIn(t, self.login.sessions)
        self.assertEqual(self.login.sessions, {})

    # AuthQuake: new sessions reset the attempt counter
    def test_otp_budget_is_per_account_not_per_session(self):
        for _ in range(OTP_BUDGET):
            with self.assertRaises(Denied):
                self.login.with_otp(self.login.first_factor_ok("alice"), self.wrong_code())
        with self.assertRaises(Denied):
            self.login.with_otp(self.login.first_factor_ok("alice"), self.code())

    # AuthQuake: codes accepted for about three minutes
    def test_old_code_rejected(self):
        with self.assertRaises(Denied):
            self.login.with_otp(self.login.first_factor_ok("alice"), self.code(offset=-2))

    def test_code_works_once(self):
        code = self.code()
        self.login.with_otp(self.login.first_factor_ok("alice"), code)
        with self.assertRaises(Denied):
            self.login.with_otp(self.login.first_factor_ok("alice"), code)

    # Better Auth CVE-2026-150676, eBay in the Pass-ta-key research: UV requested, never checked
    def test_user_verification_enforced(self):
        t = self.login.first_factor_ok("alice")
        with self.assertRaises(Denied):
            self.login.with_passkey(t, self.auth["alice"].sign(self.challenge(t), verified=False))

    # Better Auth CVE-2026-134320: origin taken from the request
    def test_sibling_origin_rejected(self):
        t = self.login.first_factor_ok("alice")
        with self.assertRaises(Denied):
            self.login.with_passkey(t, self.auth["alice"].sign(self.challenge(t), origin="https://blog.app.example"))

    # StrongKey CVE-2025-26788: a valid passkey for the wrong account
    def test_other_users_passkey_rejected(self):
        t = self.login.first_factor_ok("alice")
        with self.assertRaises(Denied):
            self.login.with_passkey(t, self.auth["mallory"].sign(self.challenge(t), handle="alice"))

    def test_challenge_is_single_use(self):
        t = self.login.first_factor_ok("alice")
        response = self.auth["alice"].sign(self.challenge(t))
        with self.assertRaises(Denied):
            self.login.with_passkey(t, self.auth["alice"].sign(b"x" * 32))
        with self.assertRaises(Denied):
            self.login.with_passkey(t, response)

    # GitLab CVE-2023-7028: reset link also sent to an attacker-supplied address
    def test_reset_goes_only_to_the_stored_address(self):
        with self.assertRaises(Denied):
            reset_recipient(self.users, {"email": ["alice@app.example", "x@attacker.example"]})
        self.assertEqual(reset_recipient(self.users, {"email": "Alice@app.example "}), "alice@app.example")
        self.assertIsNone(reset_recipient(self.users, {"email": "nobody@app.example"}))


if __name__ == "__main__":
    unittest.main()
