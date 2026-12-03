"""Render secpol role declarations and Launch Manager subranges from deployment identities."""

import argparse
import json
from pathlib import Path
import re


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    identities = json.loads(args.identities.read_text())
    types = [identity["security_type"] for identity in identities.values()]
    if len(set(types)) != len(types) or any(not re.fullmatch(r"vision_[a-z0-9_]+_t", name) for name in types):
        raise ValueError("Expected distinct vision security type names")

    managed = [identity for role, identity in identities.items() if role != "vision_control"]
    lines = ["attribute vision_lola;", "type vision_launch_manager_t, vision_lola;"]
    lines += [f"type {name}, vision_lola;" for name in types]
    uids = ",".join(str(int(identity["uid"])) for identity in managed)
    gids = ",".join(str(int(identity["gid"])) for identity in managed)
    child_types = ",".join(identity["security_type"] for identity in managed)
    lines += [
        "",
        "# Lifecycle spawns each child held with its credentials and security type.",
        "allow vision_launch_manager_t self:ability {",
        f"    spawn_setuid:{uids}",
        f"    spawn_setgid:{gids}",
        f"    settypeid:{child_types}",
        f"    setgid:{gids}",
        "};",
    ]
    args.output.write_text("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
