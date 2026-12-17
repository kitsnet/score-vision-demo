# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Run lifecycle recovery in the QNX 8 ITF guest."""

import json
import os
from pathlib import Path
import secrets

import pytest

from deploy.lifecycle.manifests import lifecycle_manifests
from generate_manifests import SERVICE_TEMPLATE
from tests.lifecycle import ESTIMATOR, configured_recovery_delay, verify_lifecycle, without_pose_service
from tests.qnx.guest_target import GuestTarget
from tests.qnx.qemu_diagnostics import require_qemu_acceleration as require_qemu_acceleration


@pytest.mark.parametrize("initialization_failure", [False, True], ids=["normal", "init_failure"])
def test_lifecycle_recovery(target, initialization_failure):
    directory = Path("/tmp_discovery") / ("lifecycle-" + secrets.token_hex(6))
    deployment = Path("/opt/score-vision/lifecycle")
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    control_template = runfiles / "deploy/lifecycle/templates/lifecycle_control.json"
    with target.ssh() as ssh, ssh.get_paramiko_client().open_sftp() as sftp:
        sftp.get_channel().settimeout(15)
        guest = GuestTarget(target, ssh, sftp)
        assert guest.command("uname -s").strip() == "QNX"
        identities = json.loads((runfiles / "deploy/lifecycle/identities.json").read_text())
        guest.command(f"mkdir -m 755 {directory} {directory}/etc && mkdir -m 700 {directory}/render")
        viewer = identities["pose_viewer"]
        guest.command(f"chown {viewer['uid']}:{viewer['gid']} {directory}/render")
        for role, content in lifecycle_manifests(SERVICE_TEMPLATE, control_template, identities):
            if initialization_failure and role == ESTIMATOR:
                content = without_pose_service(content)
            guest.write(directory / "etc" / (role + ".json"), content)
        verify_lifecycle(
            guest,
            directory,
            deployment / "bin",
            deployment / "etc/launch_manager_config.bin",
            "QNX 8 x86_64 LoLa",
            identities,
            recovery_delay=configured_recovery_delay(runfiles / "deploy/lifecycle/platform/launch_manager_config.json"),
            initialization_failure=initialization_failure,
        )
