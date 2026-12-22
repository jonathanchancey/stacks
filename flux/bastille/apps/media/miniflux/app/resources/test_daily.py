from datetime import UTC, datetime
from http.client import HTTPConnection
from http.server import HTTPServer
from threading import Thread
import unittest
from unittest.mock import patch

import daily


class DailyTest(unittest.TestCase):
    def test_proxy_only_serves_the_absolute_feed_url(self):
        with HTTPServer(("127.0.0.1", 0), daily.Feed) as server:
            with patch.object(daily.Feed, "content", b"feed"):
                for target, status in [(daily.URL, 200), ("/feed.atom", 404),
                                       ("http://other.invalid/feed.atom", 404)]:
                    with self.subTest(target=target):
                        worker = Thread(target=server.handle_request, daemon=True)
                        worker.start()
                        client = HTTPConnection(*server.server_address, timeout=5)
                        client.request("GET", target)
                        response = client.getresponse()
                        self.assertEqual(response.status, status)
                        if status == 200:
                            self.assertEqual(response.read(), b"feed")
                        client.close()
                        worker.join(5)

    def test_issue_boundary(self):
        end = datetime(2026, 1, 1, 12, tzinfo=UTC)
        self.assertEqual(daily.cutoff(end), end)
        self.assertEqual(daily.cutoff(end.replace(hour=11)), end - daily.DAY)
        rows = [
            (end - daily.DAY, "one/lab", "a", "fix: restore cilium <routes>"),
            (end - daily.DAY, "one/ops", "b", "feat: enable cilium gateways"),
            (end - daily.DAY, "two/lab", "c", "feat: enable cilium policies"),
            (end, "three/lab", "d", "feat: migrate cilium tomorrow"),
        ]
        body = daily.digest(end, rows, 4, 0)
        self.assertIn("&lt;routes&gt;", body)
        self.assertNotIn("tomorrow", body)
        self.assertNotIn("this week", body)
        rows.append((end - 2 * daily.DAY, "three/lab", "e", "fix: restore cilium policies"))
        self.assertIn("3 owners", daily.digest(end, rows, 4, 0))
