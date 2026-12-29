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
SOVD_VISION_IDS = {**DEPLOYMENT_VISION_IDS, "/Vision/PipelineStatus": 50007}
DIAGNOSTIC_IDS = {"vision_diagnostics": 11007, "sovd_gateway": 11008}
APPLICATION_IDS = {
    "camera_provider": 11001,
    "pose_estimator": 11002,
    "pose_viewer": 11003,
}


VISION_ACCESS = {
    "Vision/Camera": ("camera_provider", ("pose_estimator", "pose_viewer")),
    "Vision/Pose": ("pose_estimator", ("pose_viewer",)),
    "Vision/PipelineStatus": ("vision_diagnostics", ("sovd_gateway",)),
    "Vision/Status": ("vision_state_manager", ("pose_viewer",)),
}


def authorize(instance, provider, consumers):
    instance["permission-checks"] = "strict"
    instance["allowedProvider"] = {"QM": [provider]}
    instance["allowedConsumer"] = {"QM": sorted(set(consumers))}


def vision_services(template, *, managed, diagnostics):
    return [
        service
        for service in template["serviceTypes"]
        if (managed or service["serviceTypeName"] != "/Vision/Status")
        and (diagnostics or service["serviceTypeName"] != "/Vision/PipelineStatus")
    ]


def random_vision_ids(template, *, managed, diagnostics=False, occupied_service_ids=()):
    names = [
        service["serviceTypeName"] for service in vision_services(template, managed=managed, diagnostics=diagnostics)
    ]
    bases = range(60000, 65001 - len(names))
    if occupied_service_ids:
        bases = [base for base in bases if all(base + index not in occupied_service_ids for index in range(len(names)))]
    if not bases:
        raise ValueError("No unused LoLa vision service ID block is available")
    base_id = bases[secrets.randbelow(len(bases))]
    return {name: base_id + index for index, name in enumerate(names)}


def vision_manifests(template, service_ids, role_uids, *, managed, diagnostics=False):
    """Build role documents without modifying the caller's template."""
    deployment = deepcopy(template)
    services = vision_services(deployment, managed=managed, diagnostics=diagnostics)
    for service in services:
        for binding in service["bindings"]:
            if binding["binding"] == "SHM":
                binding["serviceId"] = service_ids[service["serviceTypeName"]]
    instances = deployment.pop("serviceInstances")
    application_ids = {**APPLICATION_IDS, "vision_state_manager": 11005} if managed else APPLICATION_IDS
    if diagnostics:
        application_ids = {**application_ids, **DIAGNOSTIC_IDS}
    role_instances = {role: [] for role in application_ids}
    enabled = {service["serviceTypeName"] for service in services}
    for service in instances:
        if service["serviceTypeName"] not in enabled:
            continue
        provider, consumers = VISION_ACCESS[service["instanceSpecifier"]]
        observed = diagnostics and service["instanceSpecifier"] in ("Vision/Camera", "Vision/Pose")
        if observed:
            consumers = (*consumers, "vision_diagnostics")
        for instance in service["instances"]:
            if observed:
                # The observer reserves one four-sample subscription per service.
                for event in instance["events"]:
                    event["maxSubscribers"] += 1
                    event["numberOfSampleSlots"] += 4
            authorize(instance, role_uids[provider], (role_uids[role] for role in consumers))
        for role in (provider, *consumers):
            role_instances[role].append(service)
    manifests = {}
    for role, application_id in application_ids.items():
        allowed_types = {entry["serviceTypeName"] for entry in role_instances[role]}
        if role == "camera_provider":
            # Preserve the shared Camera/Pose type set in existing manifests.
            allowed_types.add("/Vision/Pose")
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
        service_ids = random_vision_ids(vision, managed=False, diagnostics=diagnostics)
    uids = dict.fromkeys(APPLICATION_IDS, uid)
    if diagnostics:
        uids.update(dict.fromkeys(DIAGNOSTIC_IDS, uid))
    roles = vision_manifests(vision, service_ids, uids, managed=False, diagnostics=diagnostics)
    return serialize_manifests(roles)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="new directory for the role manifests")
    parser.add_argument(
        "--diagnostics", action="store_true", help="include the optional diagnostics publisher and SOVD gateway"
    )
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
