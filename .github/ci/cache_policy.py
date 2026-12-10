# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Select Bazel cache operations inside CI jobs."""

import sys


def cache_plan(access, operation, configuration, *, qnx_enabled=False):
    if access not in {"none", "read", "maintenance"}:
        raise ValueError(f"Unknown cache access: {access}")
    if operation not in {"update", "recreate-disk", "recreate-all"}:
        raise ValueError(f"Unknown cache operation: {operation}")

    if configuration not in {"linux-x86_64", "qnx-x86_64", "qnx-aarch64"}:
        raise ValueError(f"Unknown cache configuration: {configuration}")

    enabled = configuration == "linux-x86_64" or qnx_enabled
    can_restore = enabled and access != "none"
    return {
        "restore_repository": can_restore and operation != "recreate-all",
        "restore_disk": can_restore and operation == "update",
        "save": enabled and access == "maintenance",
    }


if __name__ == "__main__":
    for key, value in cache_plan(sys.argv[1], sys.argv[2], sys.argv[3], qnx_enabled=sys.argv[4] == "true").items():
        print(f"{key}={str(value).lower()}")
