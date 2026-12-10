# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

import os
from pathlib import Path
import subprocess
import tempfile
import unittest


class BuildCommandTest(unittest.TestCase):
    def test_qnx_maintenance_and_runtime_share_build_arguments(self):
        script = Path(__file__).with_name("build.sh")
        with tempfile.TemporaryDirectory(prefix="ci build ") as temp:
            bazel = Path(temp) / "bazel"
            bazel.write_text('#!/bin/bash\nprintf "%s\\0" "$@"\n')
            bazel.chmod(0o755)
            env = dict(os.environ, PATH=f"{temp}:{os.environ['PATH']}", RUNNER_TEMP=temp)

            def args(mode):
                result = subprocess.run(["bash", script, mode], env=env, capture_output=True, check=True, text=True)
                return result.stdout.strip("\0").split("\0")

            maintenance = args("qnx-x86_64")
            runtime = args("qnx-x86_64-runtime")
            shared = [
                "--config=logging",
                "--define=vision_logging=remote-diagnostic",
                f"--distdir={temp}/qnx-distdir",
            ]
            targets = [
                "//tests/qnx:restart",
                "//tests/qnx:lifecycle",
                "//tests/qnx:lifecycle_init_failure",
                "//tests/qnx:deployment",
                "//tests/qnx:supervision",
                "//tests/logging",
            ]
            self.assertEqual(maintenance, ["build", "--lockfile_mode=error", "--config=qnx-x86_64", *shared, *targets])
            self.assertEqual(
                runtime,
                [
                    "test",
                    "--lockfile_mode=error",
                    "--config=itf-qnx-x86_64",
                    *shared,
                    "--local_test_jobs=1",
                    "--nocache_test_results",
                    "--test_output=all",
                    *targets,
                ],
            )
