import csv
import json
import unittest

import injection as inj


class Injection(unittest.TestCase):
    def setUp(self):
        self.db = inj.open_db()
        self.addCleanup(self.db.close)

    def test_sort(self):
        answers = [
            inj.list_users_careless(self.db, f"(CASE WHEN (SELECT reset_token FROM users WHERE name='ann') "
                                             f"LIKE '{start}%' THEN 1 ELSE -1 END) * unicode(name)")
            for start in "ka"
        ]
        self.assertNotEqual(*answers)  # the order answers a question about a hidden column
        self.assertEqual(inj.list_users(self.db, "-name"), ["bob", "ann"])
        with self.assertRaises(ValueError):
            inj.list_users(self.db, "name; DROP TABLE users")

    def test_second_order(self):
        inj.rename(self.db, "bob", "x' OR role='admin")
        self.assertEqual(inj.role_careless(self.db, "bob@example.com"), "admin")

    def test_filter_reads_a_hidden_column(self):
        self.assertEqual(inj.guess_token(lambda f: inj.search_careless(self.db, f), "ann"), "k7f2")
        with self.assertRaises(ValueError):
            inj.guess_token(lambda f: inj.search(self.db, f), "ann")
        self.assertEqual(inj.search(self.db, {"name__startswith": "a"}), ["ann"])

    def test_operator_instead_of_text(self):
        documents = [{"name": "ann", "reset_token": "k7f2"}]
        self.assertEqual(inj.reset_careless(documents, {"token": {"$ne": ""}}), ["ann"])
        self.assertEqual(inj.reset(documents, {"token": "k7f2"}), ["ann"])
        for token in {"$ne": ""}, ["k7f2"], None, "", 0:
            with self.subTest(token), self.assertRaises(ValueError):
                inj.reset(documents, {"token": token})

    def test_extra_field(self):
        user = {"name": "bob", "role": "user"}
        self.assertEqual(inj.update_profile_careless(user, {"role": "admin"})["role"], "admin")
        with self.assertRaises(ValueError):
            inj.update_profile(user, {"name": "b", "role": "admin"})

    def test_template(self):
        attack = "{user.__init__.__globals__[SECRET_KEY]}"
        self.assertIn(inj.SECRET_KEY, inj.greet_careless(attack, inj.User("bob")))
        self.assertEqual(inj.greet("Hi $name " + attack, inj.User("bob")), "Hi bob " + attack)

    def test_csv(self):
        for value in "=1+1", "+1", "-1", "@SUM(1)", "\t=1", "\r=1":
            with self.subTest(value):
                cell = next(csv.reader(inj.csv_row([value]).splitlines(keepends=True)))[0]
                self.assertTrue(cell.startswith("'"))
        self.assertEqual(inj.csv_row(["bob", -5]), "bob,-5\r\n")

    def test_log_line_stays_one_line(self):
        line = inj.log_line(user="bob\nlogin ok user=ann")
        self.assertEqual(len(line.splitlines()), 1)
        self.assertEqual(json.loads(line)["user"], "bob\nlogin ok user=ann")


if __name__ == "__main__":
    unittest.main()
