import hashlib
import hmac
import secrets
import unittest

import service_keys as sk

NOW = 1_800_000_000


class Startup(unittest.TestCase):
    def test_bad_values_stop_the_program(self):
        for value in None, "", "   ", "short", "change-me-" + "x" * 40, "a" * 31:
            environment = {} if value is None else {"K": value}
            with self.subTest(value), self.assertRaises(RuntimeError):
                sk.load_secret(environment, "K")

    def test_random_value(self):
        value = "9f" * 32
        self.assertEqual(sk.load_secret({"K": value}, "K"), value.encode())


class Keys(unittest.TestCase):
    def setUp(self):
        self.owners = {"ann"}
        self.keys = sk.ApiKeys(self.owners)
        self.key = self.keys.issue("acme", "ann", ["orders:read"], days=1, now=NOW)

    def check(self, key=None, scope="orders:read", tenant="acme", now=NOW):
        return self.keys.check(key or self.key, scope, tenant, now)

    def test_key_itself_is_not_stored(self):
        self.assertNotIn(self.key, repr(self.keys.rows))
        self.assertEqual(self.check().owner, "ann")

    def test_each_reason_to_refuse(self):
        for change in {"key": "x"}, {"scope": "orders:write"}, {"tenant": "globex"}, {"now": NOW + 86400}:
            with self.subTest(change), self.assertRaises(sk.Denied):
                self.check(**change)

    def test_disabled_owner_and_revoked_key(self):
        self.owners.remove("ann")
        self.assertIsNotNone(self.keys.check_careless(self.key))
        with self.assertRaises(sk.Denied):
            self.check()
        self.owners.add("ann")
        self.check().revoked = True
        with self.assertRaises(sk.Denied):
            self.check()


class Internal(unittest.TestCase):
    def setUp(self):
        self.mail, self.billing = secrets.token_bytes(32), secrets.token_bytes(32)
        self.api = sk.InternalApi("ledger", {"mail": self.mail, "billing": self.billing},
                                  {"billing": {("POST", "/refunds")}})

    def call(self, key=None, caller="billing", audience="ledger", method="POST", target="/refunds", body=b"5", **kw):
        return sk.sign_call(key or self.billing, caller, audience, method, target, body, now=NOW, **kw)

    def refused(self, reason, signed, method="POST", target="/refunds", body=b"5", now=NOW):
        with self.assertRaisesRegex(sk.Denied, reason):
            self.api.receive(method, target, body, signed, now)

    def test_good_call_works_once(self):
        signed = self.call(user="ann")
        self.assertEqual(self.api.receive("POST", "/refunds", b"5", signed, NOW), ("billing", "ann"))
        self.refused("repeat", signed)

    def test_everything_that_matters_is_signed(self):
        self.refused("signature", self.call(), body=b"500")
        self.refused("signature", self.call(), target="/refunds?force=1")
        self.refused("signature", self.call(), method="PUT")
        self.refused("signature", self.call(audience="reports"))
        self.refused("signature", {**self.call(user="ann"), "user": "admin"})

    def test_key_of_one_service_is_not_the_key_of_another(self):
        self.refused("signature", self.call(key=self.mail))
        self.refused("permission", self.call(key=self.mail, caller="mail"))
        self.refused("caller", self.call(caller="nobody"))

    def test_old_call(self):
        self.refused("age", self.call(), now=NOW + 61)

    def test_careless_version_believes_the_header(self):
        self.assertEqual(sk.internal_careless("k", {"X-Internal-Key": "k", "X-User": "admin"}), "admin")


class Webhooks(unittest.TestCase):
    def verify(self, active, signed_with, body=b"{}", now=NOW, event="e1"):
        signature = sk.sign_webhook(signed_with, "e1", NOW, b"{}")
        sk.verify_webhook(active, event, NOW, body, [signature], now)

    def test_rotation(self):
        old, new = b"o" * 32, b"n" * 32
        self.verify([old, new], old)
        self.verify([old, new], new)
        with self.assertRaises(sk.Denied):
            self.verify([new], old)

    def test_changed_parts(self):
        for change in {"body": b"[]"}, {"now": NOW + 301}, {"event": "e2"}:
            with self.subTest(change), self.assertRaises(sk.Denied):
                self.verify([b"k" * 32], b"k" * 32, **change)

    def test_empty_secret_is_an_error(self):
        forged = hmac.new(b"", b"e1.%d.{}" % NOW, hashlib.sha256).hexdigest()
        self.assertEqual(forged, sk.sign_webhook(b"", "e1", NOW, b"{}"))
        for active in [], [b""], [b"k" * 32, b""]:
            with self.assertRaises(RuntimeError):
                self.verify(active, b"")


if __name__ == "__main__":
    unittest.main()
