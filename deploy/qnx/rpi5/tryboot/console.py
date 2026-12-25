# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Bounded serial exchanges with the Pi Debug Probe from WSL."""

import base64
from contextlib import contextmanager
import re
import select
import subprocess
import time

from deploy.qnx.rpi5.tryboot import movenet

# Keep one handle open from the Linux challenge through both reboots. One line
# in, one base64 response out so console control characters stay in the log.
BRIDGE = r"""
$ErrorActionPreference = 'Stop'
$p = [System.IO.Ports.SerialPort]::new('PORT_NAME',115200,'None',8,'One')
$p.DtrEnable = $true
$p.ReadBufferSize = 131072
$p.WriteTimeout = 3000
$p.Open()
try {
    while ($null -ne ($line = [Console]::ReadLine())) {
        if ($line.Length) { $p.Write($line + [char]13) }
        $bytes = [Text.Encoding]::ASCII.GetBytes($p.ReadExisting())
        [Console]::WriteLine([Convert]::ToBase64String($bytes))
    }
} finally { $p.Close() }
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
        try:
            console = Console(process, log)
            console.exchange()
            yield console
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=4)
            except subprocess.TimeoutExpired:
                process.kill()


class Console:
    def __init__(self, process, log):
        self.process = process
        self.log = log

    def exchange(self, line=""):
        self.process.stdin.write(line.encode("ascii") + b"\n")
        self.process.stdin.flush()
        if not select.select([self.process.stdout], [], [], 6)[0]:
            raise TimeoutError("serial bridge stopped responding")
        response = self.process.stdout.readline()
        if not response:
            raise RuntimeError("serial bridge closed")
        data = base64.b64decode(response.strip(), validate=True)
        self.log.write(data)
        self.log.flush()
        return data.decode("ascii", "replace").replace("\r", "")

    def wait(self, marker, seconds, line=""):
        end = time.monotonic() + seconds
        text = self.exchange(line)
        while not re.search(marker, text):
            if time.monotonic() >= end:
                raise TimeoutError(f"UART did not report {marker!r}")
            time.sleep(0.15)
            text += self.exchange()
        return text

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
        summary = verify_return(ready + back, pid, trigger)
        print(summary, flush=True)
        result += "\n" + summary
    return result
