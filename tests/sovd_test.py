# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Read the local OpenSOVD app while standalone LoLa providers restart."""

from http.client import HTTPConnection
from pathlib import Path
import socket
import tempfile
import unittest

from generate_manifests import APPLICATION_IDS, DIAGNOSTIC_IDS
from tests.sovd import verify_diagnostics
from tests.support.local_target import LocalTarget


class LocalHTTP(HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=3)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


def request(socket_path, path, method):
    connection = LocalHTTP(socket_path)
    try:
        body = None if method == "GET" else '{"data":{}}'
        connection.request(method, path, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        return response.status, response.read()
    finally:
        connection.close()


def file_mode(path):
    try:
        return path.stat().st_mode
    except FileNotFoundError:
        return 0


class VisionDiagnosticsTest(unittest.TestCase):
    def test_standalone_recovery(self):
        self.assertNotEqual(LocalTarget.uid, 0)
        with tempfile.TemporaryDirectory(dir="/tmp") as work:
            executables = {role: Path("apps") / role / role for role in (*APPLICATION_IDS, *DIAGNOSTIC_IDS)}
            verify_diagnostics(LocalTarget(), executables, Path(work), Path("."), None, request, file_mode)


if __name__ == "__main__":
    unittest.main()
