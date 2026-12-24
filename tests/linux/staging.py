# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Stage the shared Python support for Linux ITF scenarios."""

from pathlib import Path


def stage_support(target, runfiles: Path, directory: str) -> None:
    # Refuse to reuse a previous deployment, even when passed --keep-target.
    result = target.execute(f"mkdir {directory} && mkdir -p {directory}/tests/support")
    if result.exit_code != 0:
        raise AssertionError(f"Expected a fresh Docker target. {result.output.decode(errors='replace')}")
    for name in (
        "tests/__init__.py",
        "tests/support/__init__.py",
        "tests/support/diagnostics.py",
        "tests/support/frames.py",
        "tests/support/local_target.py",
    ):
        target.upload(str(runfiles / name), f"{directory}/{name}")
