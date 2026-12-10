# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

from contextlib import redirect_stderr, redirect_stdout
from io import StringIO
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import qnx_sdk
import seed_qnx_sdk


class SeedTest(unittest.TestCase):
    def test_publisher_rejects_mismatched_archive_before_registry_operations(self):
        with tempfile.TemporaryDirectory() as temp:
            archive = Path(temp) / qnx_sdk.PACKAGED_SDP_FILENAME
            archive.write_bytes(qnx_sdk.GZIP_MAGIC + b"wrong archive")
            with (
                patch("sys.argv", ["seed_qnx_sdk.py", "publish", temp]),
                patch.object(qnx_sdk, "Registry") as registry,
                redirect_stderr(StringIO()) as stderr,
            ):
                self.assertEqual(seed_qnx_sdk.main(), 1)
                self.assertIn("publication requires the verified SDK archive", stderr.getvalue())
                registry.return_value.push.assert_not_called()
                registry.return_value.manifest.assert_not_called()

    def test_storage_shortage_fails_before_the_phase(self):
        with patch.object(seed_qnx_sdk.shutil, "disk_usage") as usage, redirect_stdout(StringIO()):
            usage.return_value.free = 8 * seed_qnx_sdk.GIB - 1
            with self.assertRaisesRegex(qnx_sdk.TransferError, "insufficient runner storage for installation"):
                seed_qnx_sdk.require_space(Path("unused"), 8, "installation")

    def test_software_center_timeout_hides_command_arguments(self):
        command = ["qnxsoftwarecenter_clt", "-myqnx.password", "secret-password"]
        with patch.object(subprocess, "run", side_effect=subprocess.TimeoutExpired(command, 10)) as run:
            with self.assertRaises(qnx_sdk.TransferError) as caught:
                seed_qnx_sdk.quiet_run(command, {}, "Software Center", 10, cwd=Path("unused"))
        self.assertEqual(str(caught.exception), "Software Center timed out after 10s")
        self.assertTrue(caught.exception.__suppress_context__)
        self.assertEqual(run.call_args.kwargs["stdout"], subprocess.DEVNULL)
        self.assertEqual(run.call_args.kwargs["stderr"], subprocess.DEVNULL)


if __name__ == "__main__":
    unittest.main()
