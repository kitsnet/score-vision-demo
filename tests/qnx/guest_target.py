# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Adapt QNX ITF SSH processes and files to the shared test scenarios."""

import shlex
import signal
import subprocess
import time

LOLA_ABILITIES = "/opt/score-vision/lifecycle/bin/lola-abilities"


def check_users(pid, identity, users):
    """Check all three UID/GID pairs in the QNX pidin users report."""
    uid, gid = identity["uid"], identity["gid"]
    lines = users.splitlines()
    records = [line.split() for line in lines if line.split() and line.split()[0] == str(pid)]
    assert len(records) == 1, lines
    assert records[0][2:] == [str(uid), str(gid)] * 3, lines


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
        self.target.send_signal(self.pid, sig)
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


class BootProcess:
    """Observe the process created by the QNX startup script."""

    def __init__(self, target, pid, exit_file):
        self.target = target
        self.pid = pid
        self.exit_file = exit_file

    def poll(self):
        status = self.target.read(self.exit_file)
        return int(status) if status is not None else None

    def send_signal(self, sig):
        self.target.send_signal(self.pid, sig)

    def wait(self, timeout):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = self.poll()
            if status is not None:
                assert not self.target.alive(self.pid), "the recorded Launch Manager PID is still running"
                return status
            time.sleep(0.1)
        raise subprocess.TimeoutExpired(f"boot Launch Manager (PID {self.pid})", timeout)


class GuestTarget:
    lifecycle_poll_interval = 0.1

    def __init__(self, target, ssh, sftp, *, enforced_policy=False):
        self.target = target
        self.ssh = ssh
        self.sftp = sftp
        self.enforced_policy = enforced_policy
        self.uid = int(self.command("id -u"))

    def command_result(self, command):
        status, output, errors = self.ssh.execute_command_output(command, verbose=False)
        return status, "".join(output), "".join(errors)

    def command(self, command):
        status, output, errors = self.command_result(command)
        assert status == 0, f"Guest command {command!r} exited {status}: {errors}"
        return output

    def start(self, argv, log, *, env=None, stderr=None):
        # ITF reports its shell's PID. Replace that shell and log in the guest
        # so SIGKILL reaches the application and SSH chunks cannot split records.
        environment = "".join(f"export {key}={shlex.quote(value)}; " for key, value in (env or {}).items())
        errors = shlex.quote(str(stderr)) if stderr else "&1"
        command = f"{environment}exec {shlex.join(argv)} >{shlex.quote(str(log))} 2>{errors}"
        process = self.target.execute_async("exec", ["/bin/sh", "-c", command])
        return GuestProcess(process, self)

    def start_manager(self, argv, log):
        pidfile = log.with_name("test_manager.pid")
        command = f"echo $$ > {shlex.quote(str(pidfile))} && exec {shlex.join(argv)}"
        process = self.start([LOLA_ABILITIES, "/bin/sh", "-c", command], log)
        self.command(f"waitfor {shlex.quote(str(pidfile))} 30")
        process.pid = int(self.read(pidfile))
        return process

    def identity_command(self, argv, identity):
        credentials = f"{identity['uid']}:{identity['gid']}"
        if self.enforced_policy:
            return ["on", "-T", identity["security_type"], "-u", credentials, *argv]
        return [LOLA_ABILITIES, "on", "-u", credentials, *argv]

    def start_as(self, argv, log, identity, *, env=None):
        return self.start(self.identity_command(argv, identity), log, env=env)

    def verify_credentials(self, pid, identity):
        command = f"pidin -p {pid} users"
        if self.enforced_policy:
            command += f" && printf '\\n---\\n' && pidin -p {pid} -F '%a %48_'"
        users, _, security_type = self.command(command).partition("\n---\n")
        check_users(pid, identity, users)

        if self.enforced_policy:
            self.check_security_type(pid, identity["security_type"], security_type)

    def verify_security_type(self, pid, expected):
        self.check_security_type(pid, expected, self.command(f"pidin -p {pid} -F '%a %48_'"))

    @staticmethod
    def check_security_type(pid, expected, output):
        lines = output.splitlines()
        records = [line.split() for line in lines if line.split() and line.split()[0] == str(pid)]
        assert records == [[str(pid), expected]], lines
        print(f"PASS: PID {pid} has QNX security type {expected}", flush=True)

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

    def send_signal(self, pid, sig):
        self.command(f"kill -s {sig.name.removeprefix('SIG')} {pid}")

    def alive(self, pid):
        return self.command(f"if kill -0 {pid} 2>/dev/null; then echo yes; fi").strip() == "yes"
