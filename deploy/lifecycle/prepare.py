# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Generate the role and control manifests for one lifecycle deployment."""

import argparse
import grp
import json
import os
import pwd
from pathlib import Path
import re
import secrets

from generate_manifests import DEPLOYMENT_VISION_IDS, authorize, role_manifests

DEPLOYMENT_CONTROL_ID = 50003
IDENTITIES = Path(__file__).with_name("identities.json")
LOLA_RESOURCE = re.compile(r"(?:existence|usage|lola-ctl|lola-data|lola-methods)-([0-9]{16})-")


def linux_lola_service_ids(partial_restart=Path("/tmp/mw_com_lola/partial_restart"), shm=Path("/dev/shm")):
    """Find service IDs still represented by the pinned Linux LoLa binding."""
    return {
        int(match[1])
        for directory in (partial_restart, shm)
        for path in directory.glob("*")
        if (match := LOLA_RESOURCE.match(path.name))
    }


def lifecycle_manifests(vision_template, control_template, identities, *, deterministic=False, occupied_service_ids=()):
    """Use one service ID per service and a fixed application ID per participant."""
    if deterministic and set(occupied_service_ids).intersection(
        (*DEPLOYMENT_VISION_IDS.values(), DEPLOYMENT_CONTROL_ID)
    ):
        raise ValueError("fixed service IDs are already in use on this target")
    uids = {role: credentials["uid"] for role, credentials in identities.items()}
    service_ids = DEPLOYMENT_VISION_IDS if deterministic else None
    vision_roles = dict(
        role_manifests(
            vision_template,
            service_ids=service_ids,
            role_uids=uids,
            occupied_service_ids=occupied_service_ids,
            managed=True,
        )
    )
    state_manager = json.loads(vision_roles.pop("vision_state_manager"))
    yield from vision_roles.items()
    deployment = json.loads(control_template.read_text())
    control_id = DEPLOYMENT_CONTROL_ID if deterministic else 51000 + secrets.randbelow(8000)
    deployment["serviceTypes"][0]["bindings"][0]["serviceId"] = control_id
    provider, consumer = deployment.pop("serviceInstances")
    for instance in (provider, consumer):
        authorize(instance["instances"][0], 0, (uids["vision_state_manager"], uids["vision_control"]))
    provider["instances"][0]["events"][0]["maxSubscribers"] = 2
    for role, application_id, instance in (
        ("mw_com_config", 11004, provider),
        ("vision_control", 11006, consumer),
    ):
        deployment["serviceInstances"] = [instance]
        deployment["global"] = {"asil-level": "QM", "applicationID": application_id}
        yield role, json.dumps(deployment, indent=2) + "\n"
    state_manager["serviceTypes"].extend(deployment["serviceTypes"])
    state_manager["serviceInstances"].append(consumer)
    yield "vision_state_manager", json.dumps(state_manager, indent=2) + "\n"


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
    identities = json.loads((directory / IDENTITIES.name).read_text())
    for role, identity in identities.items():
        for number, lookup in ((identity["uid"], pwd.getpwuid), (identity["gid"], grp.getgrgid)):
            try:
                lookup(number)
            except KeyError:
                continue
            parser.error(f"{role}: deployment ID {number} is already assigned on this host")
    filenames = lifecycle_manifests(
        directory / "templates/vision.json",
        directory / "templates/lifecycle_control.json",
        identities,
        deterministic=args.isolated_target,
        occupied_service_ids=linux_lola_service_ids(),
    )
    files = [(directory / "etc" / (role + ".json"), content) for role, content in filenames]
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
    identity_file = directory / IDENTITIES.name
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
