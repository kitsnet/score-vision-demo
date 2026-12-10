# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Render Launch Manager credential and transition ranges from deployment identities."""

import argparse
import json
from pathlib import Path
from string import Template


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--rpi5-credentials", type=Path)
    args = parser.parse_args()
    identities = json.loads(args.identities.read_text())
    managed = [identity for identity in identities.values() if identity["managed"]]
    uids = ",".join(str(int(identity["uid"])) for identity in managed)
    gids = ",".join(str(int(identity["gid"])) for identity in managed)
    child_types = ",".join(identity["security_type"] for identity in managed)
    lines = [
        "# Lifecycle spawns each child held with its credentials and security type.",
        "allow vision_launch_manager_t self:ability {",
        f"    spawn_setuid:{uids}",
        f"    spawn_setgid:{gids}",
        f"    settypeid:{child_types}",
        f"    setgid:{gids}",
        "};",
    ]
    text = "\n".join(lines) + "\n"
    if args.rpi5_credentials:
        camera = identities["camera_provider"]
        viewer = identities["pose_viewer"]
        text += "\n" + Template(args.rpi5_credentials.read_text()).substitute(
            camera_uid=int(camera["uid"]),
            camera_gid=int(camera["gid"]),
            viewer_uid=int(viewer["uid"]),
            viewer_gid=int(viewer["gid"]),
        )
    args.output.write_text(text)


if __name__ == "__main__":
    main()
