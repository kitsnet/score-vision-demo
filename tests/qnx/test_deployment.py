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
from tests.lifecycle import LifecycleScenario, observed_lifecycle, verify_recovery
from tests.qnx.guest_target import BootProcess, GuestTarget
from tests.qnx.qemu_diagnostics import report_qemu_acceleration_fallback as report_qemu_acceleration_fallback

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
        messages.append((time.monotonic(), text))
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
    with qemu_target(config) as target:
        assert ssh_starting.wait(timeout=120), "the guest did not reach SSH startup on the serial console"
        yield target


def test_autonomous_deployment(deployment_target, boot_console):
    target = deployment_target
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
            (i for i, (_, line) in enumerate(boot) if line == f"VISION_BOOT launch_manager pid={pid}"), None
        )
        ssh_started = next((i for i, (_, line) in enumerate(boot) if "Starting SSH daemon" in line), None)
        policy_activated = next((i for i, (_, line) in enumerate(boot) if line == policy_status), None)
        assert None not in (policy_activated, manager_started, ssh_started), boot
        assert policy_activated < manager_started < ssh_started, boot
        guest.verify_security_type(pid, "vision_launch_manager_t")

        identities = json.loads(IDENTITIES.read_text())
        scenario = LifecycleScenario(guest, RUNTIME, "QNX 8 x86_64 autonomous LoLa with secpol", identities)
        scenario.manager = BootProcess(guest, pid, RUNTIME / "launch_manager.exit")
        with observed_lifecycle(scenario):
            overlay = scenario.initial_overlay()
            processes = {
                int(child): (int(parent), Path(executable).name)
                for child, parent, executable in PROCESS.findall(guest.command("pidin -F '%a %e %n'"))
            }
            assert processes[pid][1] == "launch_manager"
            for role, child in scenario.latest_pids().items():
                assert processes[child] == (pid, role), processes[child]
            elapsed = time.monotonic() - boot[0][0]
            print(f"Boot-to-observed FullVision overlay on host: {elapsed:.2f}s, {overlay}", flush=True)
            print(guest.command("df -k /tmp_discovery"), flush=True)
            runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
            authorization = Authorization(guest, identities, runfiles / "tests/qnx/authorization_probe")
            authorization.security_policy("boot")
            authorization.filesystem(scenario, pid)
            authorization.consumer()
            authorization.control()
            authorization.provider()
            scenario.update()
            verify_recovery(scenario, BIN / "vision_state_manager", overlay)
            authorization.security_policy("after-recovery")
            authorization.consumer()
            authorization.control()
