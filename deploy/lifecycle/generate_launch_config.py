"""Apply deployment identities and platform settings before compiling the Launch Manager config."""

import argparse
import json
from pathlib import Path


def launch_config(config, identities, platform):
    defaults = config["defaults"]["deployment_config"]
    if platform == "linux":
        # Lifecycle requires an absolute path for the unpacked Linux bundle.
        defaults["bin_dir"] = "/proc/self/cwd/bin"
    if platform in ("qnx", "qnx-secpol"):
        # QEMU TCG can advance the guest clock faster than the host clock.
        defaults.update(ready_timeout_ms=60000, shutdown_timeout_ms=30000)
        config["run_targets"]["Off"]["transition_timeout_ms"] = 35000
        state_manager = config["components"]["vision_state_manager"]["deployment_config"]
        state_manager["environmental_variables"]["VISION_RECOVERY_DELAY_MS"] = "15000"

    for role, component in config["components"].items():
        identity = identities[role]
        sandbox = component.setdefault("deployment_config", {})["sandbox"] = {
            **defaults["sandbox"],
            "uid": identity["uid"],
            "gid": identity["gid"],
            "supplementary_group_ids": [],
        }
        if platform == "qnx-secpol":
            sandbox["security_policy"] = identity["security_type"]
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("platform", choices=("linux", "qnx", "qnx-secpol"))
    args = parser.parse_args()
    config = launch_config(json.loads(args.config.read_text()), json.loads(args.identities.read_text()), args.platform)
    args.output.write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    main()
