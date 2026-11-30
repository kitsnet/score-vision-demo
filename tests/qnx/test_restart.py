"""Run the shared restart scenario against the three binaries in a QNX IFS."""

import logging
from pathlib import Path
import secrets
import shlex
import signal
import subprocess
import warnings

import pytest

from tests.restart import verify_restarts


@pytest.fixture(scope="session", autouse=True)
def report_qemu_acceleration_fallback():
    # ITF logs the QEMU console at INFO. Repeat a fallback in pytest's summary.
    logger = logging.getLogger("QEMU")
    kvm_error = ""
    fell_back = False

    def observe(record):
        nonlocal kvm_error, fell_back
        message = record.getMessage()
        if "failed to initialize kvm" in message:
            kvm_error = message
        if "falling back to tcg" in message:
            fell_back = True
        return True

    logger.addFilter(observe)
    try:
        yield
    finally:
        logger.removeFilter(observe)
    if fell_back:
        message = "QEMU fell back to TCG software emulation."
        if kvm_error:
            message += f" {kvm_error}."
        if "Permission denied" in kvm_error:
            message += " Check that your shell has access to /dev/kvm, then run bazel shutdown before retrying."
        warnings.warn(message, pytest.PytestWarning)


class GuestProcess:
    """Adapt ITF's async command to the subprocess interface used by the scenario."""

    def __init__(self, process, target):
        self.process = process
        self.pid = process.pid()
        self.target = target
        self.sent_sigkill = False

    def poll(self):
        return None if self.process.is_running() else self.process.get_exit_code()

    def send_signal(self, sig):
        self.target.command(f"kill -s {sig.name.removeprefix('SIG')} {self.pid}")
        self.sent_sigkill = sig == signal.SIGKILL

    def wait(self, timeout):
        try:
            status = self.process.wait(timeout_s=timeout)
        except RuntimeError as error:
            if self.process.is_running():
                raise subprocess.TimeoutExpired(str(self.pid), timeout) from error
            raise
        # SSH may close a signal-terminated command without an exit status.
        if self.sent_sigkill and status in (-1, 128 + signal.SIGKILL):
            self.target.command(f"! kill -0 {self.pid} 2>/dev/null")
            return -signal.SIGKILL
        return status


class GuestTarget:
    def __init__(self, target, ssh, sftp):
        self.target = target
        self.ssh = ssh
        self.sftp = sftp
        self.uid = int(self.command("id -u"))

    def command(self, command):
        status, output, errors = self.ssh.execute_command_output(command, verbose=False)
        assert status == 0, f"Guest command {command!r} exited {status}: {''.join(errors)}"
        return "".join(output)

    def start(self, argv, log):
        # ITF reports its shell's PID. Replace that shell and log in the guest
        # so SIGKILL reaches the application and SSH chunks cannot split records.
        command = f"exec {shlex.join(argv)} >{shlex.quote(str(log))} 2>&1"
        process = self.target.execute_async("exec", ["/bin/sh", "-c", command])
        return GuestProcess(process, self)

    def write(self, path, content):
        with self.sftp.open(str(path), "w") as stream:
            stream.write(content)

    def read(self, path, size=-1):
        try:
            with self.sftp.open(str(path), "rb") as stream:
                if size < 0:
                    size = stream.stat().st_size
                return stream.read(size)
        except FileNotFoundError:
            return None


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
