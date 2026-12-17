# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Run the shared restart scenario against the three binaries in a QNX IFS."""

import os
from pathlib import Path

from tests.qnx.guest_target import GuestTarget
from tests.qnx.qemu_diagnostics import require_qemu_acceleration as require_qemu_acceleration
from tests.restart import verify_restarts


def test_three_process_restart(target):
    # The upstream QNX image mounts a writable filesystem here. Its /tmp
    # points to /dev/shmem, which is used for LoLa shared-memory objects.
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = Path("/tmp_discovery/vision-restart")
    with target.ssh() as ssh, ssh.get_paramiko_client().open_sftp() as sftp:
        sftp.get_channel().settimeout(10)
        guest = GuestTarget(target, ssh, sftp)
        assert guest.command("uname -s").strip() == "QNX"
        sftp.mkdir(str(directory))
        verify_restarts(
            guest,
            Path("/opt/score-vision/bin"),
            directory,
            runfiles / "deploy/lifecycle/standalone_logging",
            isolated_target=True,
        )
