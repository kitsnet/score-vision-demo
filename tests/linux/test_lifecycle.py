# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Run each managed scenario in a fresh ITF Docker container."""

import os
from pathlib import Path

import pytest


@pytest.mark.parametrize("scenario", ["recovery", "initialization-failure", "supervision"])
def test_lifecycle_recovery(target, scenario):
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = "/opt/score-vision"
    # Refuse to reuse a previous deployment, even when passed --keep-target.
    assert target.execute(f"mkdir {directory} && mkdir -p {directory}/tests/support").exit_code == 0, (
        "Expected a fresh Docker target for each Lifecycle case"
    )
    for name in (
        "tests/__init__.py",
        "tests/support/__init__.py",
        "tests/support/diagnostics.py",
        "tests/support/frames.py",
        "tests/support/local_target.py",
        "tests/dlt.py",
        "tests/lifecycle.py",
        "deploy/lifecycle/vision_lifecycle.tar",
    ):
        destination = name if name.startswith("tests/") else Path(name).name
        target.upload(str(runfiles / name), f"{directory}/{destination}")
    result = target.execute(
        f"cd {directory} && python3 -u -m tests.lifecycle --bundle vision_lifecycle.tar "
        f"--platform 'Linux Docker LoLa' --isolated-target --{scenario} --log-dir logs"
    )
    print(result.output.decode(errors="replace"), end="")
    log = f"{scenario}.log"
    remote = f"{directory}/logs/{log}"
    if target.execute(f"test -f {remote}").exit_code == 0:
        target.download(remote, str(Path(os.environ["TEST_UNDECLARED_OUTPUTS_DIR"]) / log))
    else:
        assert result.exit_code != 0, f"Missing Lifecycle log for {scenario}"
    assert result.exit_code == 0
