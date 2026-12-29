# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Observe and fault-inject the autonomous QNX deployment over ITF."""

from contextlib import contextmanager
import json
import logging
import os
from pathlib import Path
import re
import shlex
import signal
import stat
import threading
import time

import pytest
from score.itf.plugins.qemu.qemu_target import qemu_target

from tests.dlt import diagnostic_records
from tests.qnx.authorization import Authorization, CANNOT_OPEN_SHM, ETC
from tests.lifecycle import (
    CAMERA,
    ESTIMATOR,
    STATE_MANAGER,
    VIEWER,
    LifecycleScenario,
    observed_lifecycle,
    verify_recovery,
)
from tests.support.sovd import RESOURCE, pipeline_status
from tests.qnx.sovd_client import curl_command, request
from tests.qnx.guest_target import BootProcess, GuestTarget
from tests.qnx.qemu_diagnostics import require_qemu_acceleration as require_qemu_acceleration

RUNTIME = Path("/var/score-vision")
BIN = Path("/opt/score-vision/lifecycle/bin")
PROCESS = re.compile(r"^\s*(\d+)\s+(\d+)\s+(\S+)", re.MULTILINE)


@pytest.fixture(scope="session", autouse=True)
def boot_console():
    """Collect serial evidence before the ITF target starts."""
    messages = []
    ssh_starting = threading.Event()
    logger = logging.getLogger("QEMU")

    def observe(record):
        text = record.getMessage()
        if "Welcome to QNX OS" in text:
            messages.clear()
        messages.append(text)
        if "Starting SSH daemon" in text:
            ssh_starting.set()
        return True

    logger.addFilter(observe)
    try:
        yield messages, ssh_starting
    finally:
        logger.removeFilter(observe)


@pytest.fixture
def deployment_target(config, boot_console):
    _, ssh_starting = boot_console
    ssh_starting.clear()
    started = time.monotonic()
    with qemu_target(config) as target:
        assert ssh_starting.wait(timeout=120), "the guest did not reach SSH startup on the serial console"
        yield target, started
        stopping = time.monotonic()
    ended = time.monotonic()
    print(f"Host QEMU guest lifetime: {ended - started:.2f}s (teardown {ended - stopping:.2f}s)", flush=True)


@pytest.fixture
def autonomous_scenario(deployment_target, boot_console):
    target, boot_started = deployment_target
    # The vision processes are already drawing CPU time during SSH authentication.
    with target.ssh(timeout=20, n_retries=6, retry_interval=2) as ssh, ssh.get_paramiko_client().open_sftp() as sftp:
        sftp.get_channel().settimeout(15)
        guest = GuestTarget(target, ssh, sftp, enforced_policy=True)
        assert guest.command("uname -s").strip() == "QNX"

        guest.command("test -s /proc/boot/secpol.bin")
        policy_status = guest.command(f"{BIN}/policy_exec").strip()
        assert policy_status.startswith("VISION_BOOT immutable security policy active (id="), policy_status

        pid = int(guest.read(RUNTIME / "launch_manager.pid"))
        boot = list(boot_console[0])
        manager_started = next(
            (i for i, line in enumerate(boot) if line == f"VISION_BOOT launch_manager pid={pid}"), None
        )
        ssh_started = next((i for i, line in enumerate(boot) if "Starting SSH daemon" in line), None)
        policy_activated = next((i for i, line in enumerate(boot) if line == policy_status), None)
        assert None not in (policy_activated, manager_started, ssh_started), boot
        assert policy_activated < manager_started < ssh_started, boot
        guest.verify_security_type(pid, "vision_launch_manager_t")

        runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
        identities = json.loads((runfiles / "deploy/lifecycle/identities.json").read_text())
        scenario = LifecycleScenario(guest, RUNTIME, "QNX 8 x86_64 autonomous LoLa with secpol", identities)
        scenario.manager = BootProcess(guest, pid, RUNTIME / "launch_manager.exit")
        yield scenario, guest, identities, pid, boot_started


def observe_full_vision(scenario, guest, pid, boot_started):
    overlay = scenario.initial_overlay(boot_started=boot_started)
    processes = {
        int(child): (int(parent), Path(executable).name)
        for child, parent, executable in PROCESS.findall(guest.command("pidin -F '%a %e %n'"))
    }
    assert processes[pid][1] == "launch_manager"
    for role, child in scenario.latest_pids().items():
        assert processes[child] == (pid, role), processes[child]
    print(guest.command("df -k /tmp_discovery"), flush=True)
    return overlay


class GuestDltCapture:
    def __init__(self, guest, path):
        self.guest = guest
        self.path = path
        self.offset = 0
        self.observed = set()
        self.ready = set()

    def drain(self):
        try:
            with self.guest.sftp.open(str(self.path), "rb") as stream:
                stream.seek(self.offset)
                data = stream.read()
        except FileNotFoundError:
            return
        while len(data) >= 2:
            size = int.from_bytes(data[:2], "big")
            if len(data) < size + 2:
                break
            for app_id, payload in diagnostic_records(data[2 : size + 2]):
                self.observed.add((app_id, payload.split(maxsplit=1)[0]))
                if payload.startswith("READY "):
                    self.ready.add((app_id, int(payload.split()[2])))
            data = data[size + 2 :]
            self.offset += size + 2


@contextmanager
def capture_remote(guest, runfiles, identities, manager_pid):
    etc = BIN.parent / "etc"
    config = json.loads(guest.read(etc / "logging/camera_provider.json"))
    if "kRemote" not in config["logMode"]:
        yield None
        return

    processes = guest.command("pidin -F '%a %e %n'")
    routers = [
        (int(child), int(parent)) for child, parent, exe in PROCESS.findall(processes) if Path(exe).name == "datarouter"
    ]
    assert len(routers) == 1, processes
    pid, parent = routers[0]
    assert parent != manager_pid
    identity = identities["datarouter"]
    guest.verify_credentials(pid, identity)
    # The observer can enumerate the namespace without opening the logging channel.
    endpoints = guest.command("ls /mw_com/message_passing")
    assert endpoints.split().count("logging.datarouter_recv") == 1, endpoints
    print("PASS: optional DataRouter registered the logging endpoint outside Launch Manager", flush=True)
    print(guest.command("df -k /tmp"), flush=True)

    channels = json.loads(guest.read(etc / "log-channels.json"))
    channel = channels["channels"][channels["defaultChannel"]]
    binary = RUNTIME / "multicast_capture"
    capture = RUNTIME / "multicast.datagrams"
    errors = RUNTIME / "multicast.stderr"
    guest.sftp.put(str(runfiles / "tests/qnx/multicast_capture"), str(binary))
    guest.command(f"chmod 500 {binary}")
    process = guest.start(
        [str(binary), channel["dstAddress"], str(channel["dstPort"]), channel["multicastInterface"]],
        capture,
        stderr=errors,
    )
    try:
        yield GuestDltCapture(guest, capture)
        assert guest.alive(pid), "DataRouter left during a vision Run Target transition"
    except AssertionError:
        print((guest.read(errors) or b"").decode(errors="replace"), flush=True)
        raise
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
        process.wait(timeout=5)


def test_autonomous_deployment(autonomous_scenario):
    scenario, guest, identities, pid, boot_started = autonomous_scenario
    with observed_lifecycle(scenario):
        overlay = observe_full_vision(scenario, guest, pid, boot_started)
        runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
        started = time.monotonic()
        authorization = Authorization(guest, identities, runfiles / "tests/qnx/authorization_probe")
        with capture_remote(guest, runfiles, identities, pid) as remote:
            authorization.security_policy("boot")
            authorization.logging_endpoints()
            authorization.filesystem(scenario, scenario.manager.pid)
            authorization.consumer()
            authorization.control()
            authorization.provider()
            print(f"Host boot authorization probes: {time.monotonic() - started:.2f}s", flush=True)
            scenario.update()
            verify_recovery(scenario, BIN / "vision_state_manager", overlay)
            started = time.monotonic()
            authorization.security_policy("after-recovery")
            authorization.consumer()
            authorization.control()
            print(f"Host post-recovery authorization probes: {time.monotonic() - started:.2f}s", flush=True)
            if remote:
                scenario.verify_remote(remote)


def test_autonomous_supervision(autonomous_scenario):
    scenario, guest, _, pid, boot_started = autonomous_scenario
    with observed_lifecycle(scenario):
        overlay = observe_full_vision(scenario, guest, pid, boot_started)
        overlay = scenario.fault_and_recover(ESTIMATOR, overlay, "SIGSTOP")
        overlay = scenario.fault_and_recover(ESTIMATOR, overlay, "loop stall")
        overlay = scenario.fault_and_recover(CAMERA, overlay, "SIGSTOP")
        overlay = scenario.fault_and_recover(VIEWER, overlay, "SIGSTOP")
        scenario.fault_and_recover(STATE_MANAGER, overlay, "SIGSTOP")
        scenario.update()
        assert sum("switched to EXPIRED" in line for line in scenario.lines) == 5, "unexpected supervision expiry"


def check_sovd_snapshot(scenario, socket, identity, expected):
    def snapshot():
        code, body = request(scenario.target, socket, RESOURCE, "GET", identity=identity)
        assert code == 200, (code, body)
        camera, pose = pipeline_status(json.loads(body))
        if not pose:
            return None
        epoch = int(camera["epoch"])
        estimator = int(pose["estimator_epoch"])
        if (epoch, estimator) == (expected.camera_epoch, expected.estimator_epoch):
            return (epoch, int(camera["sequence"]), 0), (epoch, int(pose["sequence"]), estimator)

    frame, result = scenario.wait(snapshot, "SOVD reports the active FullVision epochs", timeout=10)
    scenario.wait(
        lambda: (
            any(record == frame for _, record in scenario.frames["FRAME"])
            and any(record == result for _, record in scenario.frames["POSE"])
        ),
        "SOVD frame and pose match the managed LoLa publishers",
        timeout=5,
    )


def test_autonomous_managed_sovd(autonomous_scenario, boot_console):
    scenario, guest, identities, pid, boot_started = autonomous_scenario
    identity = identities["sovd_gateway"]
    socket = RUNTIME / "diagnostics/private/vision.sock"
    with observed_lifecycle(scenario):
        overlay = observe_full_vision(scenario, guest, pid, boot_started)
        processes = guest.command("pidin -F '%a %e %n'")

        def independent_process(role):
            matches = [
                (int(child), int(parent)) for child, parent, exe in PROCESS.findall(processes) if Path(exe).name == role
            ]
            assert len(matches) == 1, (processes, boot_console[0][-40:])
            child, parent = matches[0]
            assert parent != pid
            guest.verify_credentials(child, identities[role])
            return child

        observer = independent_process("vision_diagnostics")
        gateway = independent_process("sovd_gateway")
        for directory in (socket.parent.parent, socket.parent):
            attrs = guest.sftp.stat(str(directory))
            assert (attrs.st_uid, attrs.st_gid) == (identity["uid"], identity["gid"])
            assert stat.S_IMODE(attrs.st_mode) == 0o700
        assert stat.S_ISSOCK(guest.sftp.stat(str(socket)).st_mode)

        check_sovd_snapshot(scenario, socket, identity, overlay)
        code, body = request(guest, socket, RESOURCE, "PUT", identity=identity)
        assert code == 405, (code, body)

        # Keep the same socket permissions in secpol, varying only Unix credentials.
        other = dict(identities[VIEWER], security_type=identity["security_type"])
        command = guest.identity_command(curl_command(socket, RESOURCE), other)
        status, output, errors = guest.command_result(shlex.join(command))
        assert status == 7 and output.strip() == "000", (status, output, errors)
        print("PASS: gateway rejected PUT and the viewer UID could not connect", flush=True)

        runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
        probe = Authorization(guest, identities, runfiles / "tests/qnx/authorization_probe")
        probe.security_policy("diagnostics", role="vision_diagnostics")
        for role, service in (
            ("sovd_gateway", "Camera"),
            ("sovd_gateway", "Pose"),
            ("sovd_gateway", "Status"),
            ("vision_diagnostics", "Status"),
            (VIEWER, "PipelineStatus"),
        ):
            manifest = "sovd_gateway.json" if service == "PipelineStatus" else "pose_viewer.json"
            probe.run(
                role,
                "receive",
                ETC / manifest,
                service,
                status=3,
                evidence=(f"DISCOVERED {service}", CANNOT_OPEN_SHM, f"PROXY_REJECTED {service}"),
            )
        for role in ("vision_diagnostics", "sovd_gateway"):
            probe.run(
                role,
                "control",
                ETC / "vision_control.json",
                "read",
                status=3,
                evidence=(CANNOT_OPEN_SHM, "CONTROL_PROXY_REJECTED"),
            )
            probe.run(role, "signal", pid, status=3, evidence=("UNIX_ERROR signal",))
        probe.run(
            "sovd_gateway",
            "transition",
            "vision_development_t",
            status=3,
            evidence=("SECPOL_RESULT transition vision_development_t Operation not permitted",),
        )
        for role in (VIEWER, "vision_diagnostics"):
            probe.run(role, "create", socket.parent / "probe.tmp", status=3, evidence=("UNIX_ERROR create",))
        for provider in (ESTIMATOR, CAMERA):
            overlay = scenario.fault_and_recover(provider, overlay)
            check_sovd_snapshot(scenario, socket, identity, overlay)
            guest.verify_credentials(observer, identities["vision_diagnostics"])
            guest.verify_credentials(gateway, identity)

        pids = scenario.latest_pids()
        for service, child in (("Camera", observer), ("Pose", observer), ("PipelineStatus", gateway)):
            assert sum(line.rstrip().endswith(f" SUBSCRIBED {service} {child}") for line in boot_console[0]) == 1, (
                boot_console[0][-40:]
            )
        guest.send_signal(observer, signal.SIGKILL)
        scenario.wait(lambda: not guest.alive(observer), "diagnostics publisher exits", timeout=5)

        def expired():
            code, body = request(guest, socket, RESOURCE, "GET", identity=identity)
            assert code == 200, (code, body)
            return pipeline_status(json.loads(body)) == (None, None)

        scenario.wait(expired, "gateway expires both samples after diagnostics SIGKILL", timeout=5)
        guest.send_signal(gateway, signal.SIGTERM)
        scenario.wait(lambda: not guest.alive(gateway), "gateway stops independently", timeout=5)
        guest.command(f"test ! -e {socket.parent}")
        after = len(scenario.lines)
        scenario.wait(
            lambda: scenario.rendered_overlay(after, lambda frame: True),
            "FullVision continues without either diagnostic process",
            timeout=5,
        )
        assert scenario.latest_pids() == pids
