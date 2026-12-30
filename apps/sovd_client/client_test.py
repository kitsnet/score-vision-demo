# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Host client tests with no middleware, network or target required."""

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
import json
import unittest
from unittest.mock import patch

from apps.sovd_client import http_client, main as client


def sample(camera="18014398509481985", estimator="2"):
    return {
        "id": "pipeline.status",
        "data": {
            "camera": None if camera is None else {"epoch": camera, "sequence": "52", "age_ms": 8},
            "pose": None
            if estimator is None
            else {"estimator_epoch": estimator, "sequence": "50", "age_ms": 79, "inference_us": 65160},
        },
    }


class ClientTest(unittest.TestCase):
    def test_expiry_and_recovery(self):
        line, epochs = client.describe(sample(), (None, None))
        self.assertIn("LIVE", line)
        self.assertIn("65.16 ms", line)
        self.assertNotIn("restarted", line)
        line, epochs = client.describe(sample(estimator=None), epochs)
        self.assertIn("CAMERA ONLY", line)
        self.assertNotIn("inference", line)
        line, epochs = client.describe(sample(estimator="3"), epochs)
        self.assertIn("estimator restarted", line)
        self.assertNotIn("camera restarted", line)
        line, epochs = client.describe(sample(None, None), epochs)
        self.assertEqual(line, "NO SAMPLES")
        line, _ = client.describe(sample("18014398509481984", "3"), epochs)
        self.assertIn("camera restarted", line)
        self.assertNotIn("estimator restarted", line)

    def test_invalid_data(self):
        bad_pose = sample()
        bad_pose["data"]["pose"]["sequence"] = "53"
        stale = sample()
        stale["data"]["camera"]["age_ms"] = 1000
        for value in (sample(None), sample(123), sample("0"), bad_pose, stale):
            with self.subTest(value=value), self.assertRaises(ValueError):
                client.describe(value, (None, None))

    @patch.object(http_client, "HTTPConnection")
    def test_direct_get(self, connect):
        connection = connect.return_value
        response = connection.getresponse.return_value
        response.status = 200
        response.read.return_value = json.dumps(sample()).encode()
        self.assertEqual(client.read_status("192.0.2.2", 8080), sample())
        connect.assert_called_once_with("192.0.2.2", 8080, timeout=3)
        connection.request.assert_called_once_with("GET", http_client.RESOURCE, headers={"Accept": "application/json"})
        response.read.return_value = b" " * (http_client.MAX_BODY + 1)
        with self.assertRaisesRegex(ValueError, "oversized"):
            client.read_status("192.0.2.2", 8080)
        response.status = 503
        with self.assertRaisesRegex(ValueError, "HTTP 503"):
            client.read_status("192.0.2.2", 8080)
        self.assertEqual(connection.close.call_count, 3)

    @patch.object(client, "read_status", side_effect=[ConnectionRefusedError(), sample(), KeyboardInterrupt()])
    @patch("sys.argv", ["sovd_client", "--watch", "--json"])
    def test_watch_recovers_without_printing_stale_data(self, read):
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err, patch("time.sleep"):
            with self.assertRaises(KeyboardInterrupt):
                client.main()
        self.assertIn("READ FAILED", err.getvalue())
        self.assertEqual(json.loads(out.getvalue()), sample())
        read.assert_called_with("127.0.0.1", 8080)


if __name__ == "__main__":
    unittest.main()
