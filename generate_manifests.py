# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Prepare a set of LoLa manifests for one run of the demo."""

import argparse
import json
import os
from pathlib import Path
import secrets


SERVICE_TEMPLATE = Path(__file__).parent / "config" / "mw_com_config.json"
DEPLOYMENT_VISION_IDS = {"/Vision/Camera": 50001, "/Vision/Pose": 50002, "/Vision/Status": 50006}
APPLICATION_IDS = {
    "camera_provider": 11001,
    "pose_estimator": 11002,
    "pose_viewer": 11003,
}


VISION_ACCESS = {
    "Vision/Camera": ("camera_provider", ("pose_estimator", "pose_viewer")),
    "Vision/Pose": ("pose_estimator", ("pose_viewer",)),
    "Vision/Status": ("vision_state_manager", ("pose_viewer",)),
}


def authorize(instance, provider, consumers):
    instance["permission-checks"] = "strict"
    instance["allowedProvider"] = {"QM": [provider]}
    instance["allowedConsumer"] = {"QM": sorted(set(consumers))}


def role_manifests(template, uid=None, *, service_ids=None, role_uids=None, occupied_service_ids=(), managed=False):
    """Yield (role, JSON) pairs sharing service IDs and using distinct application IDs."""
    deployment = json.loads(template.read_text())
    status_type = "/Vision/Status"
    services = [
        service for service in deployment["serviceTypes"] if managed or service["serviceTypeName"] != status_type
    ]
    if service_ids is None:
        bases = range(60000, 65001 - len(services))
        if occupied_service_ids:
            bases = [
                base
                for base in bases
                if all(base + index not in occupied_service_ids for index in range(len(services)))
            ]
        if not bases:
            raise ValueError("No unused LoLa vision service ID block is available")
        base_id = bases[secrets.randbelow(len(bases))]
        service_ids = {service["serviceTypeName"]: base_id + index for index, service in enumerate(services)}
    for service in services:
        for binding in service["bindings"]:
            if binding["binding"] == "SHM":
                binding["serviceId"] = service_ids[service["serviceTypeName"]]
    if role_uids is None:
        role_uids = dict.fromkeys(APPLICATION_IDS, uid)
    instances = deployment.pop("serviceInstances")
    application_ids = {**APPLICATION_IDS, "vision_state_manager": 11005} if managed else APPLICATION_IDS
    role_instances = {role: [] for role in application_ids}
    for service in instances:
        if not managed and service["serviceTypeName"] == status_type:
            continue
        provider, consumers = VISION_ACCESS[service["instanceSpecifier"]]
        for instance in service["instances"]:
            authorize(instance, role_uids[provider], (role_uids[role] for role in consumers))
        for role in (provider, *consumers):
            role_instances[role].append(service)
    for role, application_id in application_ids.items():
        if role == "vision_state_manager":
            allowed_types = {status_type}
        elif role == "pose_viewer" and managed:
            allowed_types = {"/Vision/Camera", "/Vision/Pose", status_type}
        else:
            allowed_types = {"/Vision/Camera", "/Vision/Pose"}
        deployment["serviceTypes"] = [service for service in services if service["serviceTypeName"] in allowed_types]
        deployment["serviceInstances"] = role_instances[role]
        deployment["global"] = {"asil-level": "QM", "applicationID": application_id}
        yield role, json.dumps(deployment, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for the three role manifests")
    args = parser.parse_args()
    if args.directory.exists():
        parser.error(f"{args.directory} already exists. Use a new directory, or reuse its existing manifests.")
    args.directory.mkdir(mode=0o700, parents=True)
    for role, content in role_manifests(SERVICE_TEMPLATE, os.geteuid()):
        path = args.directory / f"{role}.json"
        path.write_text(content)
        print(path)


if __name__ == "__main__":
    main()
