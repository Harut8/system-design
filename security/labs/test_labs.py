"""Run with: python3 -m unittest -v   (from security/labs)"""

import socket
import unittest
from unittest import mock

import attack_chain as ac
import coupon_race
import framing
import safe_fetch


def dns(*addresses):
    answer = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (a, 443)) for a in addresses]
    return mock.patch("safe_fetch.socket.getaddrinfo", return_value=answer)


class AttackChain(unittest.TestCase):
    def test_goal_reachable_and_ordered(self):
        have = ac.reachable(ac.EXAMPLE, {"internet"})
        path = ac.explain(have, "customer_data")
        self.assertLess(path.index("SSRF in link preview"), path.index("Read instance metadata"))

    def test_one_fix_leaves_the_other_path(self):
        self.assertIn("customer_data", ac.reachable(ac.EXAMPLE, {"internet"}, {"egress_proxy"}))

    def test_shared_choke_point_is_the_smallest_cut(self):
        self.assertEqual(ac.minimal_cuts(ac.EXAMPLE, {"internet"}, "customer_data"), [{"least_privilege_role"}])


class SafeFetch(unittest.TestCase):
    def test_non_public_addresses(self):
        for a in ["127.0.0.1", "10.0.0.5", "169.254.169.254", "100.64.0.1", "0.0.0.0", "224.0.0.1", "::1", "::",
                  "fd00:ec2::254", "fe80::1", "::ffff:169.254.169.254", "64:ff9b::a9fe:a9fe", "2002:a9fe:a9fe::"]:
            with self.subTest(a):
                self.assertFalse(safe_fetch.is_public(a))

    def test_public_addresses(self):
        for a in ["8.8.8.8", "2606:4700:4700::1111", "64:ff9b::808:808"]:
            with self.subTest(a):
                self.assertTrue(safe_fetch.is_public(a))

    def test_url_shape(self):
        for url in ["http://example.com/", "file:///etc/passwd", "https://example.com:8443/", "https://u:p@example.com/",
                    "https://example.com:99999/", "https:///x", "https://[bad/"]:
            with self.subTest(url), self.assertRaises(safe_fetch.Blocked):
                safe_fetch.fetch(url)

    def test_mixed_dns_answer_is_refused(self):
        with dns("8.8.8.8", "169.254.169.254"), self.assertRaises(safe_fetch.Blocked):
            safe_fetch.fetch("https://rebind.example/")

    def test_connects_to_the_address_that_was_checked(self):
        with dns("8.8.8.8") as lookup, mock.patch(
            "safe_fetch.socket.create_connection", side_effect=ConnectionRefusedError
        ) as connect, self.assertRaises(ConnectionRefusedError):
            safe_fetch.fetch("https://rebind.example/")
        self.assertEqual(lookup.call_count, 1)
        self.assertEqual(connect.call_args.args[0], ("8.8.8.8", 443))


class Framing(unittest.TestCase):
    def test_parsers_disagree(self):
        self.assertEqual(framing.by_content_length(framing.AMBIGUOUS)[1], b"")
        self.assertTrue(framing.by_transfer_encoding(framing.AMBIGUOUS)[1].startswith(b"GET /leftover"))

    def test_strict_rejects_ambiguity(self):
        head = b"POST / HTTP/1.1\r\nHost: a\r\n"
        for raw in [framing.AMBIGUOUS, head + b"Content-Length: 1\r\nContent-Length: 2\r\n\r\nab",
                    head + b"Content-Length: +1\r\n\r\na", head + b"Transfer-Encoding : chunked\r\n\r\n0\r\n\r\n",
                    head + b"Transfer-Encoding: xchunked\r\n\r\n0\r\n\r\n", head + b"X: a\nContent-Length: 1\r\n\r\na"]:
            with self.subTest(raw), self.assertRaises(ValueError):
                framing.strict(raw)

    def test_strict_accepts_normal_requests(self):
        head = b"POST / HTTP/1.1\r\nHost: a\r\n"
        self.assertEqual(framing.strict(head + b"Content-Length: 2\r\n\r\nhi"), (b"hi", b""))
        self.assertEqual(framing.strict(head + b"Transfer-Encoding: chunked\r\n\r\n2\r\nhi\r\n0\r\n\r\n"), (b"hi", b""))


class CouponRace(unittest.TestCase):
    def test_racy_version_oversells(self):
        self.assertGreater(coupon_race.run(coupon_race.redeem_racy), 1)

    def test_atomic_version_does_not(self):
        self.assertEqual(coupon_race.run(coupon_race.redeem_atomic), 1)


if __name__ == "__main__":
    unittest.main()
