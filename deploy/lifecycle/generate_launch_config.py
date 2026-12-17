# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Apply deployment identities and platform settings before compiling the Launch Manager config."""

import argparse
import json
from pathlib import Path

DEFAULT_MULTIMEDIA_LONG_EDGE = 192
DEFAULT_MULTIMEDIA_THREADS = 1


def launch_config(
    config,
    identities,
    platform,
    multimedia=False,
    backend="movenet",
    long_edge=DEFAULT_MULTIMEDIA_LONG_EDGE,
    threads=DEFAULT_MULTIMEDIA_THREADS,
    hud=False,
):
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
    if hud:
        config["components"]["pose_viewer"]["deployment_config"]["environmental_variables"]["VISION_VIEWER_HUD"] = "1"
    if multimedia:
        if platform != "qnx-secpol":
            raise ValueError("the Pi multimedia deployment requires QNX security types")
        camera = config["components"]["camera_provider"]
        estimator = config["components"]["pose_estimator"]
        viewer = config["components"]["pose_viewer"]
        camera["deployment_config"]["environmental_variables"]["VISION_CAMERA_BACKEND"] = "imx708"
        viewer["deployment_config"]["environmental_variables"].update(
            VISION_VIEWER_BACKEND="screen", VISION_VIEWER_MODE="live"
        )
        viewer["component_properties"]["process_arguments"] = ["etc/pose_viewer.json"]
        if backend == "hailo":
            estimator["component_properties"]["process_arguments"].append("--hailo")
        elif backend == "movenet":
            if long_edge not in range(32, 257, 32) or threads not in range(1, 5):
                raise ValueError("MoveNet requires a multiple of 32 from 32 to 256 and 1 to 4 threads")
            model = f"{config_root}/movenet-multipose.tflite"
            estimator["component_properties"]["process_arguments"].append(model)
            estimator["deployment_config"]["environmental_variables"].update(
                VISION_TFLITE_LIBRARY="/usr/lib/libtensorflowlite_c.so",
                VISION_MOVENET_LONG_EDGE=str(long_edge),
                VISION_MOVENET_THREADS=str(threads),
            )
    return config


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path)
    parser.add_argument("identities", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("platform", choices=("linux", "qnx", "qnx-secpol"))
    parser.add_argument("--multimedia", action="store_true")
    parser.add_argument("--backend", choices=("movenet", "dummy", "hailo"), default="movenet")
    parser.add_argument("--long-edge", type=int, default=DEFAULT_MULTIMEDIA_LONG_EDGE)
    parser.add_argument("--threads", type=int, default=DEFAULT_MULTIMEDIA_THREADS)
    parser.add_argument("--hud", choices=("0", "1"), default="0")
    args = parser.parse_args()
    config = launch_config(
        json.loads(args.config.read_text()),
        json.loads(args.identities.read_text()),
        args.platform,
        args.multimedia,
        args.backend,
        args.long_edge,
        args.threads,
        args.hud == "1",
    )
    args.output.write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    main()
