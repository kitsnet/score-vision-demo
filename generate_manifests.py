"""Prepare a set of LoLa manifests for one run of the demo."""

import argparse
import json
import os
from pathlib import Path
import secrets


SERVICE_TEMPLATE = Path(__file__).parent / "config" / "mw_com_config.json"
APPLICATION_IDS = {
    "camera_provider": 11001,
    "pose_estimator": 11002,
    "pose_viewer": 11003,
}


def role_manifests(template, uid, *, service_ids=None):
    """Yield (role, JSON) pairs sharing service IDs and using distinct application IDs."""
    deployment = json.loads(template.read_text())
    services = deployment["serviceTypes"]
    if service_ids is None:
        base_id = 60000 + secrets.randbelow(5001 - len(services))
        service_ids = {service["serviceTypeName"]: base_id + index for index, service in enumerate(services)}
    for service in services:
        for binding in service["bindings"]:
            if binding["binding"] == "SHM":
                binding["serviceId"] = service_ids[service["serviceTypeName"]]
    for service in deployment["serviceInstances"]:
        for instance in service["instances"]:
            instance["allowedConsumer"] = {"QM": [uid]}
            instance["allowedProvider"] = {"QM": [uid]}
    for role, application_id in APPLICATION_IDS.items():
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
