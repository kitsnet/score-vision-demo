# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Query the standalone observer through a local Unix socket inside QNX."""

import os
from pathlib import Path
import shlex

from generate_manifests import APPLICATION_IDS, DEPLOYMENT_VISION_IDS
from tests.qnx.guest_target import GuestTarget
from tests.qnx.qemu_diagnostics import require_qemu_acceleration as require_qemu_acceleration
from tests.sovd import verify_diagnostics


def test_sovd_recovery(target):
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = Path("/tmp_discovery/vision-sovd")
    executables = {role: Path("/opt/score-vision/bin") / role for role in (*APPLICATION_IDS, "vision_diagnostics")}
    with target.ssh() as ssh, ssh.get_paramiko_client().open_sftp() as sftp:
        sftp.get_channel().settimeout(10)
        guest = GuestTarget(target, ssh, sftp)
        assert guest.command("uname -s").strip() == "QNX"
        sftp.mkdir(str(directory), mode=0o700)

        def file_mode(path):
            try:
                return sftp.stat(str(path)).st_mode
            except FileNotFoundError:
                return 0

        def request(socket, path, method):
            args = [
                "curl",
                "--silent",
                "--show-error",
                "--max-time",
                "3",
                "--unix-socket",
                str(socket),
                "--write-out",
                r"\n%{http_code}",
                "--request",
                method,
            ]
            if method == "PUT":
                args.extend(["--header", "Content-Type: application/json", "--data", '{"data":{}}'])
            output = guest.command(shlex.join([*args, "http://localhost" + path])).rstrip()
            body, code = output.rsplit("\n", 1)
            return int(code), body

        verify_diagnostics(guest, executables, directory, runfiles, DEPLOYMENT_VISION_IDS, request, file_mode)
