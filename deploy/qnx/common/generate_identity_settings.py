"""Generate shell settings for boot and diagnostic control from deployment identities."""

import argparse
import json
from pathlib import Path

from deploy.lifecycle.prepare import DEPLOYMENT_CONTROL_ID, DEPLOYMENT_VISION_IDS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    identities = json.loads(args.identities.read_text())
    services = (*DEPLOYMENT_VISION_IDS.values(), DEPLOYMENT_CONTROL_ID)
    lines = [f"vision_service_ids='{' '.join(map(str, services))}'"]
    for role in ("pose_viewer", "vision_control"):
        uid, gid = (identities[role][field] for field in ("uid", "gid"))
        lines.append(f"{role}_credentials={uid}:{gid}")
    lines.append(f"vision_control_type={identities['vision_control']['security_type']}")
    args.output.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
