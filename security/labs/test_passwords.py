import hashlib
import unittest
from unittest import mock

import bcrypt
from argon2 import PasswordHasher

import passwords as p

FAST = PasswordHasher(memory_cost=8, time_cost=1, parallelism=1)  # for tests only


class Steps(unittest.TestCase):
    def test_equals_stops_early_and_that_is_enough_to_find_a_secret(self):
        self.assertEqual(p.equals_counting("s3cret", "x3cret"), (False, 1))
        self.assertEqual(p.equals_counting("s3cret", "s3crex"), (False, 6))
        found, tries = p.guess_by_steps("4f9a1c", "0123456789abcdef")
        self.assertEqual(found, "4f9a1c")
        self.assertLessEqual(tries, 6 * 16)

    def test_salt_multiplies_the_work(self):
        guesses = ["a", "b", "c"]
        plain = {u: hashlib.sha256(b"c").hexdigest() for u in "xyz"}
        salted = {u: (u.encode(), hashlib.sha256(u.encode() + b"c").hexdigest()) for u in "xyz"}
        self.assertEqual(p.crack_unsalted(plain, guesses), ({u: "c" for u in "xyz"}, 3))
        self.assertEqual(p.crack_salted(salted, guesses), ({u: "c" for u in "xyz"}, 9))


class Check(unittest.TestCase):
    def setUp(self):
        self.pw = p.Passwords(FAST)

    def test_same_password_gives_different_values_and_both_verify(self):
        a, b = self.pw.hash("hunter2"), self.pw.hash("hunter2")
        self.assertNotEqual(a, b)
        self.assertTrue(self.pw.check(a, "hunter2")[0] and self.pw.check(b, "hunter2")[0])

    def test_wrong_empty_and_damaged_are_refused(self):
        stored = self.pw.hash("hunter2")
        for candidate in "hunter3", "", "hunter2 ", "HUNTER2":
            self.assertEqual(self.pw.check(stored, candidate), (False, None))
        for damaged in "", "hunter2", "$argon2id$broken", stored[:-4]:
            self.assertEqual(self.pw.check(damaged, "hunter2"), (False, None))

    def test_unknown_user_costs_a_hash_and_is_refused(self):
        with mock.patch.object(self.pw, "_verify", wraps=self.pw._verify) as verify:
            self.assertEqual(self.pw.check(None, "nobody has this password"), (False, None))
        verify.assert_called_once()

    def test_old_settings_are_renewed_only_after_a_correct_login(self):
        old = PasswordHasher(memory_cost=16, time_cost=1, parallelism=1).hash("hunter2")
        self.assertEqual(self.pw.check(old, "wrong"), (False, None))
        ok, new = self.pw.check(old, "hunter2")
        self.assertTrue(ok and new)
        self.assertEqual(self.pw.check(new, "hunter2"), (True, None))

    def test_bcrypt_moves_to_argon2id_at_login(self):
        old = bcrypt.hashpw(b"hunter2", bcrypt.gensalt(4)).decode()
        self.assertEqual(self.pw.check(old, "wrong"), (False, None))
        ok, new = self.pw.check(old, "hunter2")
        self.assertTrue(ok and new.startswith("$argon2id$"))

    def test_long_input_is_not_cut_off(self):
        stored = self.pw.hash("a" * 72 + "right")
        self.assertFalse(self.pw.check(stored, "a" * 72 + "wrong")[0])
        old = bcrypt.hashpw(b"a" * 72, bcrypt.gensalt(4)).decode()
        self.assertFalse(self.pw.check(old, "a" * 73)[0])
        key = b"k" * 32
        self.assertNotEqual(p.bcrypt_input("a" * 72 + "x", key), p.bcrypt_input("a" * 72 + "y", key))
        self.assertLessEqual(len(p.bcrypt_input("a" * 1000, key)), 72)

    def test_very_long_input_is_refused_before_hashing(self):
        with self.assertRaises(ValueError):
            self.pw.check(None, "a" * 100_000)

    def test_two_ways_to_type_the_same_letter(self):
        self.assertTrue(self.pw.check(self.pw.hash("caf\u00e9"), "cafe\u0301")[0])


if __name__ == "__main__":
    unittest.main()
