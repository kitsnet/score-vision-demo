"""Run the lifecycle deployment and crash scenario in an ITF Docker container."""

import os
from pathlib import Path


def test_lifecycle_recovery(target):
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = "/opt/score-vision"
    assert target.execute(f"mkdir -p {directory}/tests").exit_code == 0
    for name in (
        "generate_manifests.py",
        "tests/__init__.py",
        "tests/restart.py",
        "tests/lifecycle.py",
        "deploy/lifecycle/vision_lifecycle.tar",
    ):
        destination = name if name.startswith("tests/") else Path(name).name
        target.upload(str(runfiles / name), f"{directory}/{destination}")
    result = target.execute(
        f"cd {directory} && python3 -u -m tests.lifecycle --bundle vision_lifecycle.tar --platform 'Linux Docker LoLa'"
    )
    print(result.output.decode(errors="replace"), end="")
    assert result.exit_code == 0
