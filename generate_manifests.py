# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Prepare a set of LoLa manifests for one run of the demo."""

import argparse
from copy import deepcopy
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


def vision_services(template, *, managed):
    return [
        service for service in template["serviceTypes"] if managed or service["serviceTypeName"] != "/Vision/Status"
    ]


def random_vision_ids(template, *, managed, occupied_service_ids=()):
    names = [service["serviceTypeName"] for service in vision_services(template, managed=managed)]
    bases = range(60000, 65001 - len(names))
    if occupied_service_ids:
        bases = [base for base in bases if all(base + index not in occupied_service_ids for index in range(len(names)))]
    if not bases:
        raise ValueError("No unused LoLa vision service ID block is available")
    base_id = bases[secrets.randbelow(len(bases))]
    return {name: base_id + index for index, name in enumerate(names)}


def vision_manifests(template, service_ids, role_uids, *, managed):
    """Build role documents without modifying the caller's template."""
    deployment = deepcopy(template)
    status_type = "/Vision/Status"
    services = vision_services(deployment, managed=managed)
    for service in services:
        for binding in service["bindings"]:
            if binding["binding"] == "SHM":
                binding["serviceId"] = service_ids[service["serviceTypeName"]]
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
    manifests = {}
    for role, application_id in application_ids.items():
        if role == "vision_state_manager":
            allowed_types = {status_type}
        elif role == "pose_viewer" and managed:
            allowed_types = {"/Vision/Camera", "/Vision/Pose", status_type}
        else:
            allowed_types = {"/Vision/Camera", "/Vision/Pose"}
        manifests[role] = {
            **deployment,
            "serviceTypes": [service for service in services if service["serviceTypeName"] in allowed_types],
            "serviceInstances": role_instances[role],
            "global": {"asil-level": "QM", "applicationID": application_id},
        }
    return manifests


def serialize_manifests(manifests):
    for role, document in manifests.items():
        yield role, json.dumps(document, indent=2) + "\n"


def role_manifests(template, uid, *, service_ids=None, diagnostics=False):
    """Generate standalone manifests for a single unprivileged user."""
    vision = json.loads(template.read_text())
    if service_ids is None:
        service_ids = random_vision_ids(vision, managed=False)
    if diagnostics:
        # Reserve one more four-sample subscription on each standalone service.
        for service in vision["serviceInstances"]:
            if service["instanceSpecifier"] in ("Vision/Camera", "Vision/Pose"):
                for instance in service["instances"]:
                    for event in instance["events"]:
                        event["maxSubscribers"] += 1
                        event["numberOfSampleSlots"] += 4
    roles = vision_manifests(vision, service_ids, dict.fromkeys(APPLICATION_IDS, uid), managed=False)
    if diagnostics:
        # Both standalone observers consume Camera and Pose under the invoking UID.
        roles["vision_diagnostics"] = {
            **roles["pose_viewer"],
            "global": {"asil-level": "QM", "applicationID": 11007},
        }
    return serialize_manifests(roles)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for the role manifests")
    parser.add_argument("--diagnostics", action="store_true", help="include the optional standalone SOVD observer")
    args = parser.parse_args()
    if args.directory.exists():
        parser.error(f"{args.directory} already exists. Use a new directory, or reuse its existing manifests.")
    args.directory.mkdir(mode=0o700, parents=True)
    for role, content in role_manifests(SERVICE_TEMPLATE, os.geteuid(), diagnostics=args.diagnostics):
        path = args.directory / f"{role}.json"
        path.write_text(content)
        print(path)


if __name__ == "__main__":
    main()
