"""Apply deployment identities and platform settings before compiling the Launch Manager config."""

import argparse
import json
from pathlib import Path


def launch_config(config, identities, platform):
    defaults = config["defaults"]["deployment_config"]
    alive_defaults = config["defaults"]["component_properties"]["application_profile"]["alive_supervision"]
    if platform == "linux":
        # Lifecycle requires an absolute path for the unpacked Linux bundle.
        defaults["bin_dir"] = "/proc/self/cwd/bin"
    if platform in ("qnx", "qnx-secpol"):
        # QEMU TCG can advance the guest clock faster than the host clock.
        defaults.update(ready_timeout_ms=60000, shutdown_timeout_ms=30000)
        alive_defaults["reporting_cycle_ms"] *= 3
        # Full-resolution PPM rendering can span several guest seconds under TCG load.
        viewer = config["components"]["pose_viewer"]["component_properties"]
        viewer_alive = viewer.setdefault("application_profile", {}).setdefault("alive_supervision", {})
        viewer_alive.setdefault("reporting_cycle_ms", 2 * alive_defaults["reporting_cycle_ms"])
        config["run_targets"]["Off"]["transition_timeout_ms"] = 35000
        state_manager = config["components"]["vision_state_manager"]["deployment_config"]
        state_manager["environmental_variables"]["VISION_RECOVERY_DELAY_MS"] = "15000"

    for role, component in config["components"].items():
        identity = identities[role]
        deployment = component.setdefault("deployment_config", {})
        profile = component["component_properties"].get("application_profile", {})
        supervision = {**alive_defaults, **profile.get("alive_supervision", {})}
        cycle = supervision["reporting_cycle_ms"]
        # Target eight reports per reporting window with headroom for scheduling jitter.
        interval = (cycle + 7) // 8
        deployment.setdefault("environmental_variables", {})["VISION_ALIVE_INTERVAL_MS"] = str(interval)
        sandbox = deployment["sandbox"] = {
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
