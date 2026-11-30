"""Run the shared restart scenario in ITF's Linux container."""

import os
from pathlib import Path


def test_three_process_restart(target):
    runfiles = Path(os.environ["TEST_SRCDIR"]) / os.environ["TEST_WORKSPACE"]
    directory = "/opt/score-vision"
    assert target.execute(f"mkdir -p {directory}/config {directory}/tests").exit_code == 0
    for file in (
        "camera_provider",
        "pose_estimator",
        "pose_viewer",
        "generate_manifests.py",
        "config/mw_com_config.json",
        "tests/__init__.py",
        "tests/restart.py",
    ):
        target.upload(str(runfiles / file), f"{directory}/{file}")

    result = target.execute(
        f"cd {directory} && python3 -u -m tests.restart --bin-dir . --manifest config/mw_com_config.json"
    )
    print(result.output.decode(errors="replace"), end="")
    assert result.exit_code == 0
