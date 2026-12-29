# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Provision a managed Linux deployment and install its role manifests."""

import argparse
import grp
import json
import os
import pwd
from pathlib import Path
import re

from deploy.lifecycle.manifests import lifecycle_manifests

LOLA_RESOURCE = re.compile(r"(?:existence|usage|lola-ctl|lola-data|lola-methods)-([0-9]{16})-")


def linux_lola_service_ids(partial_restart=Path("/tmp/mw_com_lola/partial_restart"), shm=Path("/dev/shm")):
    """Find service IDs still represented by the pinned Linux LoLa binding."""
    return {
        int(match[1])
        for directory in (partial_restart, shm)
        for path in directory.glob("*")
        if (match := LOLA_RESOURCE.match(path.name))
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path(__file__).parent)
    parser.add_argument(
        "--isolated-target", action="store_true", help="use fixed service IDs on a fresh private target"
    )
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("run as root to provision the managed bundle")
    directory = args.directory
    identities = json.loads((directory / "identities.json").read_text())
    # The Linux bundle omits the optional diagnostics processes.
    identities.pop("vision_diagnostics", None)
    identities.pop("sovd_gateway", None)
    for role, identity in identities.items():
        for number, lookup in ((identity["uid"], pwd.getpwuid), (identity["gid"], grp.getgrgid)):
            try:
                lookup(number)
            except KeyError:
                continue
            parser.error(f"{role}: deployment ID {number} is already assigned on this host")
    manifests = lifecycle_manifests(
        directory / "templates/vision.json",
        directory / "templates/lifecycle_control.json",
        identities,
        deterministic=args.isolated_target,
        occupied_service_ids=linux_lola_service_ids(),
    )
    files = [(directory / "etc" / (role + ".json"), content) for role, content in manifests]
    render = directory / "render"
    if render.exists() or any(path.exists() for path, _ in files):
        parser.error("this deployment has already been prepared")
    for path in (directory, directory / "bin", directory / "etc", directory / "etc/logging"):
        os.chown(path, 0, 0)
        path.chmod(0o755)
    for folder, mode in (("bin", 0o555), ("etc", 0o444), ("etc/logging", 0o444)):
        for path in (directory / folder).iterdir():
            if path.is_file():
                os.chown(path, 0, 0)
                path.chmod(mode)
    identity_file = directory / "identities.json"
    os.chown(identity_file, 0, 0)
    identity_file.chmod(0o444)
    render.mkdir(mode=0o700)
    viewer = identities["pose_viewer"]
    os.chown(render, viewer["uid"], viewer["gid"])
    for path, content in files:
        with path.open("x") as stream:
            stream.write(content)
        path.chmod(0o444)


if __name__ == "__main__":
    main()
