# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Local process and file operations for Linux scenarios."""

import os
import subprocess


class LocalTarget:
    uid = os.geteuid()

    @staticmethod
    def start(argv, log, *, env=None):
        with log.open("w") as output:
            return subprocess.Popen(argv, stdout=output, stderr=subprocess.STDOUT, env={**os.environ, **(env or {})})

    @staticmethod
    def write(path, content):
        path.write_text(content)

    @staticmethod
    def read(path, size=-1):
        try:
            with path.open("rb") as stream:
                return stream.read(size)
        except FileNotFoundError:
            return None
