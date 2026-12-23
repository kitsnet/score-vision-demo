# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

import subprocess
import tempfile
import unittest
from pathlib import Path

WRITER = Path(__file__).parent.parent / "bounded_log"


class BoundedLogTest(unittest.TestCase):
    def test_board_and_lifecycle_rotate_independently(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name, options, limit in [("lifecycle", [], 8 * 1024 * 1024), ("hailo", ["--hailo"], 256 * 1024)]:
                with self.subTest(name=name):
                    record = b"x" * (limit - 1) + b"\n"
                    subprocess.run([WRITER, *options], cwd=root, input=record + b"next\n", check=True)
                    self.assertEqual((root / f"{name}.log.1").read_bytes(), record)
                    self.assertEqual((root / f"{name}.log").read_bytes(), b"next\n")
            self.assertEqual((root / "lifecycle.log.1").stat().st_size, 8 * 1024 * 1024)


if __name__ == "__main__":
    unittest.main()
