"""Check the actual deployment manifests and the isolated test mode."""

import json
from pathlib import Path
import unittest
from unittest.mock import patch

from deploy.lifecycle.prepare import lifecycle_manifests
from generate_manifests import SERVICE_TEMPLATE

DIRECTORY = Path(__file__).parent
CONTROL_TEMPLATE = DIRECTORY / "templates/lifecycle_control.json"
ROLES = ("camera_provider", "pose_estimator", "pose_viewer", "mw_com_config", "vision_state_manager", "vision_control")


class ManifestTest(unittest.TestCase):
    def test_build_outputs(self):
        with patch("secrets.randbelow", side_effect=AssertionError("deployment generator used randomness")):
            expected = dict(lifecycle_manifests(SERVICE_TEMPLATE, CONTROL_TEMPLATE, 0, deterministic=True))
        self.assertEqual(set(expected), set(ROLES))

        services = {}
        applications = {}
        for role, content in sorted(expected.items()):
            self.assertEqual((DIRECTORY / "manifests" / f"{role}.json").read_text(), content)
            manifest = json.loads(content)
            applications[role] = manifest["global"]["applicationID"]
            services[role] = {
                entry["serviceTypeName"]: entry["bindings"][0]["serviceId"] for entry in manifest["serviceTypes"]
            }
            for entry in manifest["serviceInstances"]:
                for instance in entry["instances"]:
                    self.assertEqual(instance["allowedProvider"], {"QM": [0]})
                    self.assertEqual(instance["allowedConsumer"], {"QM": [0]})
        self.assertEqual(applications, dict(zip(ROLES, range(11001, 11007))))
        for role in ROLES[:3]:
            self.assertEqual(services[role], {"/Vision/Camera": 50001, "/Vision/Pose": 50002})
        for role in ROLES[3:]:
            self.assertEqual(list(services[role].values()), [50003])
            self.assertEqual(services[role], services["mw_com_config"])

    def test_isolated_mode(self):
        with patch("secrets.randbelow", side_effect=[13, 57]):
            manifests = {
                role: json.loads(content)
                for role, content in lifecycle_manifests(SERVICE_TEMPLATE, CONTROL_TEMPLATE, 42)
            }
        self.assertEqual(manifests["camera_provider"]["serviceTypes"][0]["bindings"][0]["serviceId"], 60013)
        self.assertEqual(manifests["mw_com_config"]["serviceTypes"][0]["bindings"][0]["serviceId"], 51057)
        for manifest in manifests.values():
            instance = manifest["serviceInstances"][0]["instances"][0]
            self.assertEqual(instance["allowedProvider"], {"QM": [42]})
            self.assertEqual(instance["allowedConsumer"], {"QM": [42]})


if __name__ == "__main__":
    unittest.main()
