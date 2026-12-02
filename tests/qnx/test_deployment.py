"""Observe and fault-inject the autonomous QNX deployment over ITF."""

import json
import logging
import os
from pathlib import Path
import re
import threading
import time

import pytest
from score.itf.plugins.qemu.qemu_target import qemu_target

from deploy.lifecycle.prepare import IDENTITIES
from tests.qnx.authorization import Authorization
from tests.lifecycle import (
    CAMERA,
    ESTIMATOR,
    STATE_MANAGER,
    VIEWER,
    LifecycleScenario,
    observed_lifecycle,
    verify_recovery,
)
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

        identities = json.loads(IDENTITIES.read_text())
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


def test_autonomous_deployment(autonomous_scenario):
    scenario, guest, identities, pid, boot_started = autonomous_scenario
    with observed_lifecycle(scenario):
        overlay = observe_full_vision(scenario, guest, pid, boot_started)
        runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
        started = time.monotonic()
        authorization = Authorization(guest, identities, runfiles / "tests/qnx/authorization_probe")
        authorization.security_policy("boot")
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
