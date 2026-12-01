"""Generate the role and control manifests for one lifecycle deployment."""

import argparse
import json
from pathlib import Path
import secrets

from generate_manifests import role_manifests

DEPLOYMENT_VISION_IDS = {"/Vision/Camera": 50001, "/Vision/Pose": 50002}
DEPLOYMENT_CONTROL_ID = 50003


def lifecycle_manifests(vision_template, control_template, uid, *, deterministic=False):
    """Use one service ID per service and a fixed application ID per participant."""
    yield from role_manifests(vision_template, uid, service_ids=DEPLOYMENT_VISION_IDS if deterministic else None)
    deployment = json.loads(control_template.read_text())
    control_id = DEPLOYMENT_CONTROL_ID if deterministic else 51000 + secrets.randbelow(8000)
    deployment["serviceTypes"][0]["bindings"][0]["serviceId"] = control_id
    provider, consumer = deployment.pop("serviceInstances")
    for instance in (provider, consumer):
        instance["instances"][0]["allowedConsumer"] = {"QM": [uid]}
        instance["instances"][0]["allowedProvider"] = {"QM": [uid]}
    provider["instances"][0]["events"][0]["maxSubscribers"] = 2
    for role, application_id, instance in (
        ("mw_com_config", 11004, provider),
        ("vision_state_manager", 11005, consumer),
        ("vision_control", 11006, consumer),
    ):
        deployment["serviceInstances"] = [instance]
        deployment["global"] = {"asil-level": "QM", "applicationID": application_id}
        yield role, json.dumps(deployment, indent=2) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path, default=Path(__file__).parent)
    args = parser.parse_args()
    directory = args.directory
    filenames = lifecycle_manifests(
        directory / "templates/vision.json",
        directory / "templates/lifecycle_control.json",
        0,
    )
    files = [(directory / "etc" / (role + ".json"), content) for role, content in filenames]
    if any(path.exists() for path, _ in files):
        parser.error("this deployment already has manifests")
    for path, content in files:
        with path.open("x") as stream:
            stream.write(content)


if __name__ == "__main__":
    main()
