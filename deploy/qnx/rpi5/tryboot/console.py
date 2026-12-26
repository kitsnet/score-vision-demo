# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Bounded serial exchanges with the Pi Debug Probe from WSL."""

import base64
from contextlib import contextmanager
import os
import re
import select
import subprocess
import sys
import time

from deploy.qnx.rpi5.tryboot import movenet

# Keep one handle open from the Linux challenge through both reboots. Announce
# the Windows PID before Open() so a blocked driver is distinct from slow WSL
# startup. After OPEN, one line in, one base64 response out.
BRIDGE = r"""
$ErrorActionPreference = 'Stop'
[Console]::WriteLine($PID)
if ([Console]::ReadLine() -ne 'OPEN') { exit 1 }
$p = [System.IO.Ports.SerialPort]::new('PORT_NAME',115200,'None',8,'One')
$p.DtrEnable = $true
$p.ReadBufferSize = 131072
$p.ReadTimeout = 1000
$p.WriteTimeout = 3000
$bytes = [byte[]]::new($p.ReadBufferSize)
try {
    $p.Open()
    [Console]::WriteLine('OPEN')
    while ($null -ne ($line = [Console]::ReadLine())) {
        if ($line.Length) { $p.Write($line + [char]13) }
        $count = [Math]::Min($p.BytesToRead, $bytes.Length)
        if ($count) { $count = $p.Read($bytes, 0, $count) }
        [Console]::WriteLine([Convert]::ToBase64String($bytes, 0, $count))
    }
} catch {
    [Console]::WriteLine('!' + $_.Exception.GetBaseException().GetType().Name)
    exit 1
} finally { $p.Dispose() }
"""


@contextmanager
def connect(port, log):
    if not re.fullmatch("COM[1-9][0-9]*", port):
        raise ValueError("expected Windows COM port")
    with subprocess.Popen(
        ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", BRIDGE.replace("PORT_NAME", port)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    ) as process:
        console = Console(process, log, port)
        completed = False
        try:
            console.open()
            console.exchange()
            yield console
            completed = True
        finally:
            process.stdin.close()
            try:
                status = process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()
                message = f"{console.reader} timed out closing the serial bridge"
                if completed:
                    raise TimeoutError(message) from None
                # Preserve the original failure if closing the bridge also hangs.
                print(message, file=sys.stderr)
            else:
                if status and completed:
                    raise RuntimeError(f"{console.reader} exited with status {status}")


class Console:
    def __init__(self, process, log, port):
        self.process = process
        self.log = log
        self.reader = port

    def _reply(self, phase):
        # A partial line must not turn a six-second timeout into an unbounded
        # readline. The bridge sends exactly one response per request.
        end = time.monotonic() + 6
        response = bytearray()
        while not response.endswith(b"\n"):
            remaining = end - time.monotonic()
            if remaining <= 0 or not select.select([self.process.stdout], [], [], remaining)[0]:
                raise TimeoutError(f"{self.reader} serial bridge timed out during {phase}")
            chunk = os.read(self.process.stdout.fileno(), 65536)
            if not chunk:
                raise RuntimeError(f"{self.reader} serial bridge closed during {phase}")
            response.extend(chunk)
        if response.startswith(b"!"):
            error = response[1:].decode("ascii", "replace").strip()
            if error == "UnauthorizedAccessException":
                error += " (access denied, check for another reader)"
            raise RuntimeError(f"{self.reader} failed during {phase}: {error}")
        return response.rstrip(b"\r\n")

    def open(self):
        pid = self._reply("PowerShell startup")
        if not pid.isdigit():
            raise RuntimeError(f"{self.reader} missing Windows bridge PID")
        self.reader += f" (Windows PID {pid.decode()})"
        self.process.stdin.write(b"OPEN\n")
        self.process.stdin.flush()
        if self._reply("port open") != b"OPEN":
            raise RuntimeError(f"{self.reader} missing open acknowledgement")

    def _exchange_bytes(self, line):
        self.process.stdin.write(line.encode("ascii") + b"\n")
        self.process.stdin.flush()
        data = base64.b64decode(self._reply("write/read" if line else "read"), validate=True)
        self.log.write(data)
        self.log.flush()
        return data

    def exchange(self, line=""):
        return self._exchange_bytes(line).decode("ascii", "replace").replace("\r", "")

    def wait(self, marker, seconds, line="", *, description=None):
        end = time.monotonic() + seconds
        text = self.exchange(line)
        while not re.search(marker, text):
            if time.monotonic() >= end:
                raise TimeoutError(f"UART did not report {description or marker!r} (characters received: {len(text)})")
            time.sleep(0.15)
            text += self.exchange()
        return text

    def wait_for_quiet(self):
        # Closing the Debug Probe in a receive burst can stall Windows even
        # on subsequent opens. Keep logging without writing to the UART.
        last_data = time.monotonic()
        deadline = last_data + 15
        while time.monotonic() < deadline:
            time.sleep(0.1)
            if self._exchange_bytes(""):
                last_data = time.monotonic()
            elif time.monotonic() - last_data >= 0.5:
                return
        raise TimeoutError(f"{self.reader} UART still busy before close")

    def shell(self, command, seconds=8):
        # Split the completion marker in the command so tty echo cannot satisfy it.
        line = command + "; echo TRIAL_'DONE'_$?"
        reply = self.wait(r"TRIAL_DONE_\d+\n", seconds, line)
        if "TRIAL_DONE_0\n" not in reply:
            raise RuntimeError(f"QNX command failed: {command}")
        return reply


def check_lifecycle(text):
    if re.findall(r"RUN_TARGET (\w+) (\w+)", text) != [("FullVision", "initial")]:
        raise ValueError("expected stable FullVision")
    for role in ("camera_provider", "pose_estimator", "pose_viewer", "vision_state_manager"):
        states = re.findall(rf"Alive Supervision \( {role} \) switched to (\w+)", text)
        if states != ["OK"]:
            raise ValueError(f"{role} supervision: {states}")


def check_health(text):
    check_lifecycle(text)
    frames = re.findall(r"VIEW DIAG .*? OVERLAY (\d+) (\d+) (\d+)", text)
    if len(frames) < 2:
        raise ValueError("insufficient overlay records")
    epoch, sequence, estimator = frames[0]
    for camera, current, pose in frames[1:]:
        if (epoch, estimator) != (camera, pose) or int(current) <= int(sequence):
            raise ValueError("producer changed or overlay stalled")
        sequence = current
    return f"FullVision, four Alive checks OK, overlays {frames[0][1]} to {sequence}"


def verify_return(text, pid, trigger):
    observed = re.findall(r"TRIAL_RETURN trigger=(\w+) elapsed_ms=(\d+)", text)
    if len(observed) != 1 or observed[0][0] != trigger:
        raise ValueError(f"expected a local {trigger} reboot, observed {observed}")
    elapsed = int(observed[0][1])
    minimum, limit = (1, 120000) if trigger == "button" else (120000, 125000)
    if not minimum <= elapsed < limit:
        raise ValueError(f"unexpected {trigger} time {elapsed} ms")
    records = [
        "TRIAL_RETURN armed gpio20=input timeout_s=120",
        f"TRIAL_RETURN trigger={trigger} elapsed_ms={elapsed}",
        f"TRIAL_RETURN manager={pid} status=0",
        *(f"TRIAL_RETURN stopped {service}" for service, _ in movenet.SERVICES),
        "TRIAL_RETURN endpoints clear, rebooting",
    ]
    if re.findall(r"TRIAL_RETURN [^\n]+", text) != records:
        raise ValueError("unexpected local shutdown record or service order")
    if text.count("RPi: BOOTSYS") != 1:
        raise ValueError("expected exactly one firmware restart")
    for marker in (records[-1], "MSIX RP1 server exiting", "RPi: BOOTSYS", "Trying partition: 1\n", "Booting Linux"):
        _, found, text = text.partition(marker)
        if not found:
            raise ValueError(f"missing or out-of-order local return evidence: {marker!r}")
    return f"Local {trigger} after {elapsed} ms, orderly multimedia shutdown"


def trial(console, image_size, profile="synthetic", *, observer=None):
    boot = console.wait("VISION_BOOT starting serial shell", 90)
    manager = re.search(r"VISION_BOOT launch_manager pid=([1-9]\d*)\b", boot)
    if not manager:
        raise ValueError("no managed QNX startup on the UART")
    pid = manager.group(1)
    local_return = profile in ("movenet-button", "movenet-timeout")
    try:
        if not re.search(
            r"TRYBOOT_A_B_MODE.*?Trying partition: 3\b.*?Read ifs-rpi5\.bin bytes\s+"
            + str(image_size)
            + r"\b.*?VISION_BOOT immutable security policy active \(id=\d+\)",
            boot,
            re.S,
        ):
            raise ValueError("missing trial partition, image size or enforced policy evidence")
        time.sleep(6)  # Allow the managed processes to enter Alive supervision.
        if profile != "synthetic":
            report, samples = movenet.observe(console)
        else:
            report = console.shell("cd /var/score-vision && test -s render/latest.ppm")
            for sample in range(2):
                if sample:
                    # Exercise sustained progress while optional board services start.
                    time.sleep(15)
                reply = console.shell("grep ' OVERLAY ' lifecycle.log | tail -n 1")
                if "VIEW DIAG" not in reply:
                    raise ValueError("missing overlay sample")
                report += reply
        report += console.shell("grep -E 'RUN_TARGET|Alive Supervision' lifecycle.log | tail -n 16")
        if profile == "synthetic":
            result = check_health(report)
        else:
            check_lifecycle(report)
            result = "FullVision, four Alive checks OK, " + movenet.check(report, samples, profile != "movenet")
        if observer is not None:
            result += "\n" + observer(console, boot, int(pid))
        network = re.search(r"VISION_BOOT optional-network (ethernet-config OK|FAILED [^\n]+)", boot + report)
        note = network.group(1) if network else "still pending at shutdown"
        result += f"\nOptional QNX network: {note}"
        print(result, flush=True)
    finally:
        # Never race the diagnostic image's own shutdown, even on a failed observation.
        if not local_return:
            print("Stopping Launch Manager and requesting a normal boot", flush=True)
            console.shell(
                f'cd /var/score-vision && test "$(cat launch_manager.pid)" = {pid} && kill -TERM {pid} && '
                'waitfor /var/score-vision/launch_manager.exit 40 && test "$(cat launch_manager.exit)" = 0',
                48,
            )
            if profile != "synthetic":
                movenet.stop(console)
            back = console.wait("Booting Linux", 90, "shutdown -S reboot")
            # Also drain on the way out of a failed health check or observer.
            console.wait_for_quiet()
            if "Trying partition: 1\n" not in back:
                raise ValueError("missing Linux partition selection on return")
    if local_return:
        trigger = profile.removeprefix("movenet-")
        ready = console.shell("cat /var/score-vision/trial-return.ready")
        if "TRIAL_RETURN armed gpio20=input timeout_s=120" not in ready:
            raise ValueError("no confirmed GPIO input, leave the button alone and allow the local timeout")
        if trigger == "button":
            print("Press and release the Pi 5 power button once now. Do not hold it.", flush=True)
        else:
            print("Waiting for the local timeout without sending further commands", flush=True)
        back = console.wait("Booting Linux|TRIAL_RETURN failed", 270)
        if "TRIAL_RETURN failed" in back:
            raise RuntimeError("local shutdown failed, inspect the UART log")
        console.wait_for_quiet()
        summary = verify_return(ready + back, pid, trigger)
        print(summary, flush=True)
        result += "\n" + summary
    return result
