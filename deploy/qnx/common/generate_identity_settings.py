# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Generate shell settings for boot and diagnostic control from deployment identities."""

import argparse
import json
from pathlib import Path

from deploy.lifecycle.manifests import DEPLOYMENT_SERVICE_IDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("remote_logging", choices=("0", "1"))
    args = parser.parse_args()
    identities = json.loads(args.identities.read_text())
    lines = [
        f"vision_service_ids='{' '.join(map(str, DEPLOYMENT_SERVICE_IDS))}'",
        f"remote_logging={args.remote_logging}",
    ]
    for role in (
        "camera_provider",
        "pose_estimator",
        "pose_viewer",
        "vision_control",
        "datarouter",
        "vision_diagnostics",
    ):
        uid, gid = (identities[role][field] for field in ("uid", "gid"))
        lines.append(f"{role}_credentials={uid}:{gid}")
        lines.append(f"{role}_type={identities[role]['security_type']}")
    args.output.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
