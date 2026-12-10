# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Trim completed Bazel repository downloads before taking a cache snapshot."""

from pathlib import Path
import shutil
import sys


def prune(root, limit):
    entries = []
    for path in (root / "content_addressable/sha256").glob("*/file"):
        stat = path.stat()
        entries.append((stat.st_mtime, stat.st_size, path.parent))

    total = sum(size for _, size, _ in entries)
    for _, size, directory in entries:
        if size > limit:
            shutil.rmtree(directory)
            total -= size
    for _, size, directory in sorted(entries):
        if total <= limit:
            break
        if directory.exists():
            shutil.rmtree(directory)
            total -= size


if __name__ == "__main__":
    prune(Path(sys.argv[1]), int(sys.argv[2]))
