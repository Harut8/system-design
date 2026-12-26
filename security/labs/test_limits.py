import tempfile
import unittest
from pathlib import Path

import limits as lm


class Archives(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.base = Path(temporary.name)
        self.folder = self.base / "uploads"

    def refused(self, reason, files, **limits):
        with self.assertRaisesRegex(lm.Refused, reason):
            lm.unpack(lm.make_zip(files), self.folder, **limits)
        self.assertEqual(list(self.base.iterdir()), [])  # nothing is left behind

    def test_good_archive(self):
        lm.unpack(lm.make_zip({"a/b.txt": "hello", "c.txt": ""}), self.folder)
        self.assertEqual((self.folder / "a" / "b.txt").read_text(), "hello")

    def test_careless_leaves_the_folder(self):
        self.folder.mkdir()
        lm.unpack_careless(lm.make_zip({"../x": "1"}), self.folder)
        self.assertTrue((self.base / "x").exists())

    def test_names(self):
        for name in "../x", "a/../../x", str(self.base / "x"), "../uploads-old/x":
            with self.subTest(name):
                self.refused("name", {"ok.txt": "1", name: "1"})
        self.refused("name", {"a": "1", "b/../a": "2"})

    def test_limits(self):
        self.refused("too large", {"a": b"0" * 2000}, max_bytes=1999)
        self.refused("too large", {"a": b"0" * 1000, "b": b"0" * 1000}, max_bytes=1999)
        self.refused("too many", {str(n): "" for n in range(4)}, max_files=3)

    def test_existing_folder_is_not_touched(self):
        self.folder.mkdir()
        with self.assertRaises(FileExistsError):
            lm.unpack(lm.make_zip({"a": "new"}), self.folder)


class Tenants(unittest.TestCase):
    def setUp(self):
        self.connection = lm.Connection([("acme", "A"), ("globex", "G")])

    def test_careless_inherits_the_last_tenant(self):
        lm.query_careless(self.connection, "acme")
        self.assertEqual(lm.query_careless(self.connection, None), ["A"])

    def test_block_ends_the_setting(self):
        with lm.as_tenant(self.connection, "acme") as c:
            self.assertEqual(c.select(), ["A"])
        with self.assertRaises(lm.Refused):
            self.connection.select()
        with self.assertRaises(ZeroDivisionError), lm.as_tenant(self.connection, "acme"):
            1 / 0
        with self.assertRaises(lm.Refused):
            self.connection.select()
        with self.assertRaises(lm.Refused), lm.as_tenant(self.connection, ""):
            pass


class SearchAndAttempts(unittest.TestCase):
    def test_total_does_not_reveal_hidden_documents(self):
        documents = [{"text": "layoffs", "readers": {"ceo"}}]
        self.assertEqual(lm.search_careless(documents, "bob", "layoffs")["total"], 1)
        self.assertEqual(lm.search(documents, "bob", "layoffs"), {"total": 0, "results": []})

    def test_batch_counts_every_guess(self):
        batch = [[f"{n:04}" for n in range(10_000)]]
        self.assertTrue(lm.codes_careless(batch, "7319"))
        with self.assertRaises(lm.Refused):
            lm.codes(batch, "7319")
        self.assertTrue(lm.codes([["1"], ["2", "3"]], "3"))

    def test_budget(self):
        budget = lm.Budget(3)
        budget.spend(3)
        for cost in 1, -1:
            with self.assertRaises(lm.Refused):
                budget.spend(cost)

    def test_pattern_and_rstrip_agree(self):
        for text in "a  ", "  a", "a b \t\n", "":
            self.assertEqual(lm.TRAILING.sub("", text), text.rstrip())


class Repeats(unittest.TestCase):
    def setUp(self):
        self.db = lm.open_orders()
        self.addCleanup(self.db.close)

    def payments(self):
        return self.db.execute("SELECT count(*) FROM payments").fetchone()[0]

    def test_repeat_gives_the_same_answer_and_one_payment(self):
        answers = {lm.pay_once(self.db, "acme", "k1", {"amount": 5}) for _ in range(3)}
        self.assertEqual((len(answers), self.payments()), (1, 1))

    def test_key_belongs_to_one_tenant_and_one_request(self):
        first = lm.pay_once(self.db, "acme", "k1", {"amount": 5})
        self.assertNotEqual(first, lm.pay_once(self.db, "globex", "k1", {"amount": 5}))
        with self.assertRaises(lm.Refused):
            lm.pay_once(self.db, "acme", "k1", {"amount": 9000})
        self.assertEqual(self.payments(), 2)

    def test_failed_attempt_does_not_use_up_the_key(self):
        with self.assertRaises(KeyError):
            lm.pay_once(self.db, "acme", "k1", {"amonut": 5})
        lm.pay_once(self.db, "acme", "k1", {"amount": 5})
        self.assertEqual(self.payments(), 1)


if __name__ == "__main__":
    unittest.main()
