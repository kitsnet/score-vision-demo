"""Run the shared restart scenario against the three binaries in a QNX IFS."""

from pathlib import Path
import secrets

from tests.qnx.guest_target import GuestTarget
from tests.qnx.qemu_diagnostics import report_qemu_acceleration_fallback as report_qemu_acceleration_fallback
from tests.restart import verify_restarts


def test_three_process_restart(target):
    # The upstream QNX image mounts a writable filesystem here. Its /tmp
    # points to /dev/shmem, which is used for LoLa shared-memory objects.
    directory = Path("/tmp_discovery") / ("vision-" + secrets.token_hex(6))
    with target.ssh() as ssh, ssh.get_paramiko_client().open_sftp() as sftp:
        sftp.get_channel().settimeout(10)
        guest = GuestTarget(target, ssh, sftp)
        assert guest.command("uname -s").strip() == "QNX"
        sftp.mkdir(str(directory))
        verify_restarts(guest, Path("/opt/score-vision/bin"), directory)
