# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Generate shell settings for boot and diagnostic control from deployment identities."""

import argparse
import json
from pathlib import Path

from deploy.lifecycle.manifests import deployment_service_ids


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("remote_logging", choices=("0", "1"))
    parser.add_argument("--diagnostics", action="store_true")
    args = parser.parse_args()
    identities = json.loads(args.identities.read_text())
    services = deployment_service_ids(args.diagnostics)
    lines = [
        f"vision_service_ids='{' '.join(map(str, services))}'",
        f"remote_logging={args.remote_logging}",
    ]
    roles = [
        "camera_provider",
        "pose_estimator",
        "pose_viewer",
        "vision_control",
        "datarouter",
    ]
    if args.diagnostics:
        roles.extend(("vision_diagnostics", "sovd_gateway"))
    for role in roles:
        uid, gid = (identities[role][field] for field in ("uid", "gid"))
        lines.append(f"{role}_credentials={uid}:{gid}")
        lines.append(f"{role}_type={identities[role]['security_type']}")
    args.output.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
