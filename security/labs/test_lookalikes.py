import hashlib
import unittest

import lookalikes as lk

KEY = b"k" * 32


class Lookalikes(unittest.TestCase):
    def test_plain_hash_of_a_phone_number_is_reversed_by_trying(self):
        digest = hashlib.sha256(b"+3740000421").hexdigest()
        self.assertEqual(lk.unhash_phone(digest, "+374000", 4), "+3740000421")

    def test_keyed_pseudonym_is_stable_and_not_the_plain_hash(self):
        phone = "+3740000421"
        self.assertEqual(lk.pseudonym(KEY, phone), lk.pseudonym(KEY, phone))
        self.assertIsNone(lk.unhash_phone(lk.pseudonym(KEY, phone), "+374000", 4))

    def test_only_signed_bytes_may_be_used(self):
        body = b'{"amount": 1}'
        request = {"signed": body, "signature": lk.mac(KEY, body), "amount": 1000}
        self.assertEqual(lk.amount_trusting(KEY, request), 1000)
        self.assertEqual(lk.amount_verified(KEY, request), 1)

    def test_changed_body_is_refused_by_both(self):
        request = {"signed": b'{"amount": 2}', "signature": lk.mac(KEY, b'{"amount": 1}'), "amount": 2}
        for handler in lk.amount_trusting, lk.amount_verified:
            with self.assertRaises(PermissionError):
                handler(KEY, request)

    def test_purpose_separates_tokens(self):
        self.assertNotEqual(lk.token(KEY, "reset", "ann"), lk.token(KEY, "login", "ann"))
        self.assertNotEqual(lk.token(KEY, "a", "b,c"), lk.token(KEY, "a,b", "c"))

    def test_cache_key_needs_the_tenant(self):
        careless, careful = lk.make_role_lookups()
        careless("acme", 7)
        self.assertEqual(careless("globex", 7), "admin")
        careful("acme", 7)
        self.assertEqual(careful("globex", 7), "viewer")

    def test_cached_list_is_shared_and_tuple_is_not_editable(self):
        lk.default_scopes_shared.cache_clear()
        lk.default_scopes_shared().append("admin")
        self.assertIn("admin", lk.default_scopes_shared())
        lk.default_scopes_shared.cache_clear()
        self.assertFalse(hasattr(lk.default_scopes_frozen(), "append"))

    def test_cached_verdict_ends_with_the_token(self):
        now = [1000.0]
        cache = lk.TokenCache(ttl=300, clock=lambda: now[0])
        cache.remember_careless("a", expires=1010)
        cache.remember("b", expires=1010)
        self.assertTrue(cache.valid("a") and cache.valid("b"))
        now[0] = 1011
        self.assertTrue(cache.valid("a"))
        self.assertFalse(cache.valid("b"))

    def test_reset_goes_to_the_stored_address(self):
        accounts = {"mike@example.com": ""}
        self.assertEqual(lk.reset_careless(accounts, "mıke@example.com"), "mıke@example.com")
        self.assertEqual(lk.reset(accounts, "mıke@example.com"), "mike@example.com")


if __name__ == "__main__":
    unittest.main()
