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
    if set(config["components"]) != {role for role, identity in identities.items() if identity["managed"]}:
        raise ValueError("Launch Manager components do not match the managed deployment identities")
    config_root = "etc" if platform == "linux" else "/opt/score-vision/lifecycle/etc"
    for role, component in config["components"].items():
        identity = identities[role]
        deployment = component.setdefault("deployment_config", {})
        profile = component["component_properties"].get("application_profile", {})
        supervision = {**alive_defaults, **profile.get("alive_supervision", {})}
        cycle = supervision["reporting_cycle_ms"]
        # Target eight reports per reporting window with headroom for scheduling jitter.
        interval = (cycle + 7) // 8
        environment = deployment.setdefault("environmental_variables", {})
        environment["VISION_ALIVE_INTERVAL_MS"] = str(interval)
        environment["MW_LOG_CONFIG_FILE"] = f"{config_root}/logging/{role}.json"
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
