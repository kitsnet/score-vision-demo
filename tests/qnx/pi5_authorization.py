# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Run the autonomous QNX authorization cases over the attended Pi UART."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import shlex
import time

from tests.qnx.authorization import Authorization, PROBE_DIR
from tests.qnx.pi5_recovery import frames, latest

PROBE = Path("/opt/score-vision/tests/authorization_probe")


class ProbeTarget:
    """Transport probe output and small JSON files without a QNX SSH server."""

    def __init__(self, console):
        self.console = console

    def command(self, command):
        self.console.shell(command)

    def identity_command(self, argv, identity):
        credentials = f"{identity['uid']}:{identity['gid']}"
        timeout = "30" if argv[3] in ("channel-server", "offer") else "12"
        return ["timeout", timeout, "on", "-T", identity["security_type"], "-u", credentials, *argv]

    def command_result(self, command):
        # Exclude tty echo and the outer shell status from the probe's evidence.
        reply = self.console.shell(
            rf"printf '\nAUTH_%s\n' BEGIN; ({command}); printf '\nAUTH_%s %d\n' END $?", seconds=18
        )
        assert reply.count("\nAUTH_BEGIN\n") == reply.count("\nAUTH_END ") == 1, reply
        record = re.search(r"^AUTH_BEGIN\n(.*?)\nAUTH_END (\d+)\n", reply, re.M | re.S)
        assert record, reply
        output, status = record.groups()
        return int(status), output, ""

    def read(self, path):
        status, output, _ = self.command_result(f"head -c 8192 {path}")
        assert status == 0 and len(output) < 8192, (path, status)
        return output.encode()

    def write(self, path, text):
        # Only the logging configuration and the two isolated test manifests
        # are staged. Keep individual lines below the serial console limit.
        assert path.parent == PROBE_DIR
        data = json.dumps(json.loads(text), separators=(",", ":"))
        for offset in range(0, len(data), 256):
            chunk = shlex.quote(data[offset : offset + 256])
            redirect = ">" if offset == 0 else ">>"
            self.command(f"(umask 022; printf '%s' {chunk} {redirect} {path})")
        assert self.read(path).decode() == data, path


class PiAuthorization(Authorization):
    def __init__(self, console, identities):
        super().__init__(ProbeTarget(console), identities, PROBE, packaged=True)

    @contextmanager
    def running_probe(self, argv, credentials, log, ready):
        # The channel server and isolated providers each run alongside one
        # or two clients. Bound their lives even if the UART disappears.
        self.guest.command(
            f"(MW_LOG_CONFIG_FILE={self.logging_config} {shlex.join(argv)} "
            f"</dev/null >{log} 2>&1; echo $? >{log}.exit) & probe_job=$!"
        )
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            output = self.guest.read(log).decode()
            records = list(ready.finditer(output))
            if records:
                assert len(records) == 1, output
                record = records[0]
                break
            time.sleep(0.1)
        else:
            raise TimeoutError(f"probe did not start: {output}")
        pid = int(record[1])
        assert pid > 1 and all(line in output.splitlines() for line in credentials), output
        try:
            yield record
        finally:
            # Use only the PID from this probe's private log. Revalidate it
            # immediately before SIGTERM and require a clean exit.
            self.guest.console.shell(
                f"pidin -p {pid} -F '%a %48_ %n' | grep -Eq '^[ ]*{pid} +{argv[-1]} +/?{str(PROBE)[1:]} *$' "
                f'&& kill -TERM {pid} && waitfor {log}.exit 8 && wait "$probe_job" && test "$(cat {log}.exit)" = 0',
                seconds=12,
            )

    def verify(self, scenario, manager, *, after_recovery=False):
        phase = "after-recovery" if after_recovery else "boot"
        before = self.overlay(scenario.log)
        self.security_policy(phase)
        if not after_recovery:
            self.logging_endpoints()
            self.filesystem(scenario, manager)
        self.consumer()
        self.control()
        if not after_recovery:
            self.provider()
        after = self.overlay(scenario.log)
        assert before.camera_epoch == after.camera_epoch and before.estimator_epoch == after.estimator_epoch
        assert before.sequence < after.sequence, (before, after)
        return (
            f"Authorization {phase}: secpol, LoLa consumers and Lifecycle Control"
            + ("" if after_recovery else ", logging endpoints, filesystem, signals and isolated providers")
            + f", overlays {before.sequence} to {after.sequence}"
        )

    def overlay(self, log):
        records = frames(latest(self.guest.console, log, "OVERLAY"))
        assert len(records) == 2 and all(event == "OVERLAY" for _, event, _ in records), records
        assert records[-1][2].camera_epoch and records[-1][2].estimator_epoch, records
        return records[-1][2]
