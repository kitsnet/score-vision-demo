# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Compose managed LoLa manifests for Linux and QNX."""

from copy import deepcopy
import json
import secrets

from generate_manifests import (
    DEPLOYMENT_VISION_IDS,
    SOVD_VISION_IDS,
    authorize,
    random_vision_ids,
    serialize_manifests,
    vision_manifests,
)

DEPLOYMENT_CONTROL_ID = 50003


def deployment_service_ids(diagnostics):
    ids = SOVD_VISION_IDS if diagnostics else DEPLOYMENT_VISION_IDS
    return (*ids.values(), DEPLOYMENT_CONTROL_ID)


def managed_manifests(vision, control, identities, vision_ids, control_id, *, diagnostics=False):
    """Compose the role documents from parsed templates and explicit IDs."""
    uids = {role: credentials["uid"] for role, credentials in identities.items()}
    roles = vision_manifests(vision, vision_ids, uids, managed=True, diagnostics=diagnostics)
    state_manager = roles.pop("vision_state_manager")
    deployment = deepcopy(control)
    deployment["serviceTypes"][0]["bindings"][0]["serviceId"] = control_id
    provider, consumer = deployment.pop("serviceInstances")
    for instance in (provider, consumer):
        authorize(instance["instances"][0], 0, (uids["vision_state_manager"], uids["vision_control"]))
    provider["instances"][0]["events"][0]["maxSubscribers"] = 2
    for role, application_id, instance in (
        ("mw_com_config", 11004, provider),
        ("vision_control", 11006, consumer),
    ):
        roles[role] = {
            **deployment,
            "serviceInstances": [instance],
            "global": {"asil-level": "QM", "applicationID": application_id},
        }
    state_manager["serviceTypes"].extend(deployment["serviceTypes"])
    state_manager["serviceInstances"].append(consumer)
    roles["vision_state_manager"] = state_manager
    return roles


def lifecycle_manifests(
    vision_template, control_template, identities, *, deterministic=False, diagnostics=False, occupied_service_ids=()
):
    """Select IDs once per deployment and serialize each completed role once."""
    if deterministic and set(occupied_service_ids).intersection(deployment_service_ids(diagnostics)):
        raise ValueError("fixed service IDs are already in use on this target")
    vision = json.loads(vision_template.read_text())
    control = json.loads(control_template.read_text())
    if deterministic:
        vision_ids = SOVD_VISION_IDS if diagnostics else DEPLOYMENT_VISION_IDS
        control_id = DEPLOYMENT_CONTROL_ID
    else:
        vision_ids = random_vision_ids(
            vision, managed=True, diagnostics=diagnostics, occupied_service_ids=occupied_service_ids
        )
        control_id = 51000 + secrets.randbelow(8000)
    return serialize_manifests(
        managed_manifests(vision, control, identities, vision_ids, control_id, diagnostics=diagnostics)
    )
