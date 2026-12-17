# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Run the shared restart scenario in ITF's Linux container."""

import os
from pathlib import Path

from generate_manifests import APPLICATION_IDS


def test_three_process_restart(target):
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = "/opt/score-vision"
    assert target.execute(f"mkdir {directory}").exit_code == 0, "Expected a fresh Docker target"
    assert target.execute(f"mkdir -p {directory}/config {directory}/tests/support {directory}/logging").exit_code == 0
    for role in APPLICATION_IDS:
        target.upload(str(runfiles / "apps" / role / role), f"{directory}/{role}")
        target.upload(
            str(runfiles / f"deploy/lifecycle/standalone_logging/{role}.json"),
            f"{directory}/logging/{role}.json",
        )
    for file in (
        "generate_manifests.py",
        "config/mw_com_config.json",
        "tests/__init__.py",
        "tests/support/__init__.py",
        "tests/support/diagnostics.py",
        "tests/support/frames.py",
        "tests/support/local_target.py",
        "tests/restart.py",
    ):
        target.upload(str(runfiles / file), f"{directory}/{file}")

    result = target.execute(
        f"cd {directory} && setpriv --reuid=22000 --regid=22000 --clear-groups --no-new-privs "
        "python3 -u -m tests.restart --isolated-target --bin-dir . --logging-config logging "
        "--manifest config/mw_com_config.json"
    )
    print(result.output.decode(errors="replace"), end="")
    assert result.exit_code == 0
