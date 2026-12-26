import asyncio
import json
import threading
import tempfile
import unittest
from pathlib import Path

import mixups
import payment_webhook as pw

NOW = 1_800_000_000
EVENT = {"id": "evt_1", "type": "payment.succeeded", "order": "A1", "amount": 5000, "currency": "EUR"}


class Webhook(unittest.TestCase):
    def setUp(self):
        self.db = pw.open_db()
        self.db.execute("INSERT INTO orders (id, amount, currency) VALUES ('A1', 5000, 'EUR')")

    def send(self, secret="k", signed_with="k", header=..., now=NOW, **change):
        body = json.dumps(EVENT | change).encode()
        return pw.handle(self.db, secret, pw.sign(signed_with, body, NOW) if header is ... else header, body, now)

    def state(self):
        return self.db.execute("SELECT state FROM orders").fetchone()[0]

    def test_valid_event_pays_once(self):
        self.assertEqual(self.send(), "paid")
        self.assertEqual(self.send(), "duplicate")

    def test_missing_header_is_refused(self):  # the Paidy handler, CVE-2026-1305
        with self.assertRaises(pw.Rejected):
            self.send(header=None)
        self.assertEqual(self.state(), "pending")

    def test_empty_secret_is_an_error_not_a_pass(self):  # Stripe plugins for WooCommerce
        with self.assertRaises(RuntimeError):
            self.send(secret="", signed_with="")
        self.assertEqual(self.state(), "pending")

    def test_wrong_key_old_message_and_junk_are_refused(self):
        for kwargs in ({"signed_with": "other"}, {"now": NOW + 301}, {"header": "v1=00"}, {"header": "t=x,v1=é"}):
            with self.subTest(kwargs), self.assertRaises(pw.Rejected):
                self.send(**kwargs)

    def test_signed_event_with_other_amount_or_currency_does_not_pay(self):
        self.assertEqual(self.send(id="a", amount=1), "needs review")
        self.assertEqual(self.send(id="b", currency="JPY"), "needs review")
        self.assertEqual(self.state(), "pending")

    def test_other_event_types_do_not_pay(self):
        self.assertEqual(self.send(type="payment.failed"), "ignored")
        self.assertEqual(self.state(), "pending")

    def test_parallel_deliveries_pay_once(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = str(Path(tmp) / "w.db")
            db = pw.open_db(path)
            db.execute("INSERT INTO orders (id, amount, currency) VALUES ('A1', 5000, 'EUR')")
            body, results = json.dumps(EVENT).encode(), []
            start = threading.Barrier(10)

            def deliver():
                mine = pw.open_db(path)
                start.wait()
                results.append(pw.handle(mine, "k", pw.sign("k", body, NOW), body, NOW))
                mine.close()

            threads = [threading.Thread(target=deliver) for _ in range(10)]
            [t.start() for t in threads]
            [t.join() for t in threads]
            db.close()
        self.assertEqual(sorted(results), ["duplicate"] * 9 + ["paid"])


class Mixups(unittest.TestCase):
    def test_shared_variable_leaks_between_requests(self):
        self.assertEqual(asyncio.run(mixups.two_at_once(mixups.statement_shared))["alice"], "statement of bob")

    def test_context_variable_does_not(self):
        got = asyncio.run(mixups.two_at_once(mixups.statement_isolated))
        self.assertEqual(got, {"alice": "statement of alice", "bob": "statement of bob"})

    def test_joined_key_collides_and_framed_key_does_not(self):
        for key, fooled in ((mixups.key_joined, True), (mixups.key_framed, False)):
            cache = mixups.VerifiedCache(key, lambda p, m: p == b"ok:" + m)
            self.assertTrue(cache.ok(b"ok:pay", b"pay"))
            self.assertEqual(cache.ok(b"ok:", b"paypay"), fooled)

    def test_repeated_small_conversions_never_beat_one_large_one(self):
        for size in (1, 7, 149, 151):
            n = 3_000
            got = sum(mixups.convert(size, 1, 150, favour_house=True) for _ in range(n))
            self.assertLessEqual(got, mixups.convert(size * n, 1, 150, favour_house=True))

    def test_confirmation_mail_from_two_sources_confirms_someone_elses_address(self):
        mails = asyncio.run(mixups.change_twice_at_once(mixups.change_email_two_sources))
        self.assertEqual(mails[0], {"to": "me@mine.example", "link_confirms": "ceo@corp.example"})

    def test_confirmation_mail_from_one_record_is_consistent(self):
        for mail in asyncio.run(mixups.change_twice_at_once(mixups.change_email_one_record)):
            self.assertEqual(mail["to"], mail["link_confirms"])

    def test_negative_amount_refused(self):
        with self.assertRaises(ValueError):
            mixups.convert(-1, 1, 1, favour_house=True)


if __name__ == "__main__":
    unittest.main()
