# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Run crash and supervision scenarios in the ITF Docker container."""

import os
from pathlib import Path


def test_lifecycle_recovery(target):
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = "/opt/score-vision"
    assert target.execute(f"mkdir -p {directory}/tests/support").exit_code == 0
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
    command = (
        f"cd {directory} && python3 -u -m tests.lifecycle --bundle vision_lifecycle.tar --platform 'Linux Docker LoLa'"
    )
    for arguments in ("", " --supervision"):
        result = target.execute(command + arguments)
        print(result.output.decode(errors="replace"), end="")
        assert result.exit_code == 0
