"""Select Bazel cache operations inside CI jobs."""

import sys


def cache_plan(access, operation, *, qnx_enabled=True):
    if access not in {"none", "read", "maintenance"}:
        raise ValueError(f"Unknown cache access: {access}")
    if operation not in {"update", "recreate-disk", "recreate-all"}:
        raise ValueError(f"Unknown cache operation: {operation}")

    can_restore = qnx_enabled and access != "none"
    return {
        "restore_repository": can_restore and operation != "recreate-all",
        "restore_disk": can_restore and operation == "update",
        "save": qnx_enabled and access == "maintenance",
    }


if __name__ == "__main__":
    for key, value in cache_plan(sys.argv[1], sys.argv[2], qnx_enabled=sys.argv[3] != "false").items():
        print(f"{key}={str(value).lower()}")
