# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Check repository scripts before the licensed Pi image assembly and audit."""

import hashlib
import json
import unittest
from pathlib import Path

PI = Path(__file__).parents[1]
QNX = PI.parent
LIFECYCLE = "/opt/score-vision/lifecycle/bin"


class ShellDependenciesTest(unittest.TestCase):
    def test_reviewed_sources(self):
        review = json.loads((PI / "shell-dependencies.json").read_text())
        sources = {
            "/proc/boot/boot-steps.sh": PI / "boot-steps.sh",
            "/proc/boot/network.sh": PI / "network.sh",
            "/proc/boot/trial-return.sh": PI / "trial-return.sh",
            "/proc/boot/start-board.sh": PI / "start-board.sh",
            "/proc/boot/start-ssh.sh": PI / "start-ssh.sh",
            "/proc/boot/start-vision.sh": PI / "start-vision.sh",
            "/proc/boot/start-multimedia.sh": PI / "multimedia/start-multimedia.sh",
            "/usr/bin/rpi5-probe": PI / "multimedia/rpi5-probe",
            f"{LIFECYCLE}/start-datarouter": QNX / "common/start-datarouter",
            f"{LIFECYCLE}/start-sovd": QNX / "common/start-sovd",
            f"{LIFECYCLE}/startup.sh": QNX / "common/startup.sh",
            f"{LIFECYCLE}/vision-control": QNX / "common/vision-control",
            f"{LIFECYCLE}/activate-policy.sh": QNX / "security/activate-policy.sh",
        }
        collection = {f"{LIFECYCLE}/activate-policy.sh": QNX / "security/collection/activate-policy.sh"}
        # The final image audit also checks the generated and SDK inputs.
        packed_only = {"/proc/boot/startup-script", "/etc/profile", "/sbin/dhcpcd-run-hooks"}
        self.assertEqual(set(review["scripts"]), sources.keys() | packed_only)
        self.assertEqual(set(review["policy_collection_scripts"]), collection.keys())
        for section, scripts in [("scripts", sources), ("policy_collection_scripts", collection)]:
            for installed, source in scripts.items():
                with self.subTest(source=str(source.relative_to(QNX)), installed=installed):
                    self.assertEqual(
                        hashlib.sha256(source.read_bytes()).hexdigest(),
                        review[section][installed]["sha256"],
                        "Review the script's commands and update shell-dependencies.json",
                    )


if __name__ == "__main__":
    unittest.main()
