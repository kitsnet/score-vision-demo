# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Check the generated manifests and managed process identities without middleware."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from deploy.lifecycle.manifests import lifecycle_manifests, managed_manifests
from deploy.lifecycle.prepare import linux_lola_service_ids
from generate_manifests import DEPLOYMENT_VISION_IDS, SERVICE_TEMPLATE, role_manifests

DIRECTORY = Path(__file__).parent
CONTROL_TEMPLATE = DIRECTORY / "templates/lifecycle_control.json"
ROLES = ("camera_provider", "pose_estimator", "pose_viewer", "mw_com_config", "vision_state_manager", "vision_control")
CAMERA = "Vision/Camera"
POSE = "Vision/Pose"
STATUS = "Vision/Status"
PIPELINE = "Vision/PipelineStatus"
OFFER_CONTROL = "LaunchManager/StateManager/Instance"
USE_CONTROL = "StateManager/LaunchManager/Instance"


class ManifestTest(unittest.TestCase):
    def setUp(self):
        self.identities = json.loads((DIRECTORY / "identities.json").read_text())

    def check_manifests(self, manifests, camera_id, control_id, status_id=None):
        self.assertEqual(set(manifests), set(ROLES))
        uids = {role: identity["uid"] for role, identity in self.identities.items()}
        expected_access = {
            CAMERA: ([uids["camera_provider"]], [uids["pose_estimator"], uids["pose_viewer"]]),
            POSE: ([uids["pose_estimator"]], [uids["pose_viewer"]]),
            STATUS: ([uids["vision_state_manager"]], [uids["pose_viewer"]]),
            OFFER_CONTROL: ([0], [uids["vision_state_manager"], uids["vision_control"]]),
            USE_CONTROL: ([0], [uids["vision_state_manager"], uids["vision_control"]]),
        }
        expected_instances = [
            (CAMERA,),
            (CAMERA, POSE),
            (CAMERA, POSE, STATUS),
            (OFFER_CONTROL,),
            (STATUS, USE_CONTROL),
            (USE_CONTROL,),
        ]
        for role, application_id, instances in zip(ROLES, range(11001, 11007), expected_instances):
            with self.subTest(role=role):
                manifest = json.loads(manifests[role])
                self.assertEqual(manifest["global"], {"asil-level": "QM", "applicationID": application_id})
                types = {
                    entry["serviceTypeName"]: entry["bindings"][0]["serviceId"] for entry in manifest["serviceTypes"]
                }
                expected_types = (
                    {"/Vision/Camera": camera_id, "/Vision/Pose": camera_id + 1}
                    if role in ROLES[:3]
                    else {"/score/mw/lifecycle/LmControlService": control_id}
                )
                if STATUS in instances:
                    expected_types["/Vision/Status"] = status_id if status_id is not None else camera_id + 2
                self.assertEqual(types, expected_types)
                entries = {entry["instanceSpecifier"]: entry for entry in manifest["serviceInstances"]}
                self.assertEqual(tuple(entries), instances)
                for specifier, entry in entries.items():
                    provider, consumers = expected_access[specifier]
                    (instance,) = entry["instances"]
                    self.assertEqual(instance["instanceId"], 1)
                    self.assertEqual(instance["permission-checks"], "strict")
                    self.assertEqual(instance["allowedProvider"], {"QM": provider})
                    self.assertCountEqual(instance["allowedConsumer"]["QM"], consumers)

    def test_compose_from_reusable_templates(self):
        vision = json.loads(SERVICE_TEMPLATE.read_text())
        control = json.loads(CONTROL_TEMPLATE.read_text())
        roles = managed_manifests(vision, control, self.identities, DEPLOYMENT_VISION_IDS, 50003)
        self.assertEqual(vision, json.loads(SERVICE_TEMPLATE.read_text()))
        self.assertEqual(control, json.loads(CONTROL_TEMPLATE.read_text()))
        self.assertEqual(set(roles), set(ROLES))
        self.assertEqual(
            [entry["instanceSpecifier"] for entry in roles["vision_state_manager"]["serviceInstances"]],
            [STATUS, USE_CONTROL],
        )
        self.assertEqual(
            roles["mw_com_config"]["serviceInstances"][0]["instances"][0]["events"][0]["maxSubscribers"], 2
        )

    def test_build_outputs(self):
        with patch("secrets.randbelow", side_effect=AssertionError("deployment generator used randomness")):
            manifests = dict(
                lifecycle_manifests(SERVICE_TEMPLATE, CONTROL_TEMPLATE, self.identities, deterministic=True)
            )
        self.check_manifests(manifests, 50001, 50003, 50006)
        for role, content in manifests.items():
            self.assertEqual((DIRECTORY / "manifests" / f"{role}.json").read_text(), content)

    def test_managed_diagnostics_isolates_gateway(self):
        uid = self.identities["vision_diagnostics"]["uid"]
        gateway_uid = self.identities["sovd_gateway"]["uid"]
        self.assertFalse(self.identities["vision_diagnostics"]["managed"])
        self.assertFalse(self.identities["sovd_gateway"]["managed"])
        directory = DIRECTORY / "sovd_manifests"
        self.assertEqual(
            {path.stem for path in directory.glob("*.json")}, {*ROLES, "vision_diagnostics", "sovd_gateway"}
        )
        observer = json.loads((directory / "vision_diagnostics.json").read_text())
        self.assertEqual(observer["global"], {"asil-level": "QM", "applicationID": 11007})
        self.assertEqual(
            [entry["instanceSpecifier"] for entry in observer["serviceInstances"]], [CAMERA, POSE, PIPELINE]
        )
        self.assertEqual(
            [entry["serviceTypeName"] for entry in observer["serviceTypes"]],
            ["/Vision/Camera", "/Vision/Pose", "/Vision/PipelineStatus"],
        )
        gateway = json.loads((directory / "sovd_gateway.json").read_text())
        self.assertEqual(gateway["global"], {"asil-level": "QM", "applicationID": 11008})
        self.assertEqual(gateway["serviceTypes"], observer["serviceTypes"][-1:])
        self.assertEqual(gateway["serviceInstances"], observer["serviceInstances"][-1:])
        self.assertEqual(gateway["serviceTypes"][0]["bindings"][0]["serviceId"], 50007)
        (pipeline,) = gateway["serviceInstances"][0]["instances"]
        self.assertEqual(pipeline["permission-checks"], "strict")
        self.assertEqual(pipeline["allowedProvider"], {"QM": [uid]})
        self.assertEqual(pipeline["allowedConsumer"], {"QM": [gateway_uid]})
        for role in ROLES:
            with self.subTest(role=role):
                expected = json.loads((DIRECTORY / "manifests" / f"{role}.json").read_text())
                for service in expected["serviceInstances"]:
                    if service["instanceSpecifier"] not in (CAMERA, POSE):
                        continue
                    (instance,) = service["instances"]
                    allowed = instance["allowedConsumer"]["QM"]
                    instance["allowedConsumer"]["QM"] = sorted([*allowed, uid])
                    (event,) = instance["events"]
                    event["maxSubscribers"] += 1
                    event["numberOfSampleSlots"] += 4
                    self.assertIn(service, observer["serviceInstances"])
                self.assertEqual(json.loads((directory / f"{role}.json").read_text()), expected)

    def test_isolated_managed_mode_rejects_retained_ids(self):
        for service_id in (50001, 50002, 50003, 50006):
            with self.subTest(service_id=service_id), self.assertRaisesRegex(ValueError, "already in use"):
                dict(
                    lifecycle_manifests(
                        SERVICE_TEMPLATE,
                        CONTROL_TEMPLATE,
                        self.identities,
                        deterministic=True,
                        occupied_service_ids={service_id},
                    )
                )

    def test_pipeline_service_id_is_reserved_only_with_diagnostics(self):
        def generate(diagnostics):
            return dict(
                lifecycle_manifests(
                    SERVICE_TEMPLATE,
                    CONTROL_TEMPLATE,
                    self.identities,
                    deterministic=True,
                    diagnostics=diagnostics,
                    occupied_service_ids={50007},
                )
            )

        self.assertEqual(set(generate(False)), set(ROLES))
        with self.assertRaisesRegex(ValueError, "already in use"):
            generate(True)

    def test_randomized_managed_mode(self):
        with patch("secrets.randbelow", side_effect=[13, 57]):
            manifests = dict(lifecycle_manifests(SERVICE_TEMPLATE, CONTROL_TEMPLATE, self.identities))
        self.check_manifests(manifests, 60013, 51057)

    def test_isolated_standalone_service_ids(self):
        with patch("secrets.randbelow", side_effect=AssertionError("isolated target used randomness")):
            manifests = dict(role_manifests(SERVICE_TEMPLATE, 22000, service_ids=DEPLOYMENT_VISION_IDS))
        self.assertEqual(set(manifests), set(ROLES[:3]))
        for content in manifests.values():
            services = json.loads(content)["serviceTypes"]
            self.assertEqual(
                {service["serviceTypeName"]: service["bindings"][0]["serviceId"] for service in services},
                {"/Vision/Camera": 50001, "/Vision/Pose": 50002},
            )

    def test_standalone_omits_managed_status(self):
        manifests = dict(role_manifests(SERVICE_TEMPLATE, 1000))
        self.assertEqual(set(manifests), set(ROLES[:3]))
        for manifest in manifests.values():
            self.assertNotIn(STATUS, manifest)

    def test_standalone_diagnostics_gateway_receives_only_pipeline_status(self):
        roles = {role: json.loads(data) for role, data in role_manifests(SERVICE_TEMPLATE, 1000, diagnostics=True)}
        observer = roles["vision_diagnostics"]
        self.assertEqual(observer["global"]["applicationID"], 11007)
        self.assertEqual(len({role["global"]["applicationID"] for role in roles.values()}), 5)
        gateway = roles["sovd_gateway"]
        self.assertEqual(gateway["global"]["applicationID"], 11008)
        self.assertEqual(observer["serviceTypes"], roles["pose_viewer"]["serviceTypes"] + gateway["serviceTypes"])
        self.assertEqual(gateway["serviceInstances"], observer["serviceInstances"][-1:])
        self.assertEqual(len({t["bindings"][0]["serviceId"] for t in observer["serviceTypes"]}), 3)
        self.assertEqual(
            [entry["instanceSpecifier"] for entry in observer["serviceInstances"]], [CAMERA, POSE, PIPELINE]
        )
        for role in roles.values():
            for service in role["serviceInstances"]:
                (instance,) = service["instances"]
                self.assertEqual(instance["allowedConsumer"], {"QM": [1000]})
                (event,) = instance["events"]
                expected = {CAMERA: (3, 16), POSE: (2, 12), PIPELINE: (1, 8)}[service["instanceSpecifier"]]
                self.assertEqual((event["maxSubscribers"], event["numberOfSampleSlots"]), expected)

    def test_linux_managed_mode_avoids_retained_lola_ids(self):
        with TemporaryDirectory() as work:
            partial_restart = Path(work) / "partial_restart"
            shm = Path(work) / "shm"
            partial_restart.mkdir()
            shm.mkdir()
            marker = partial_restart / "usage-0000000000060000-00001"
            shared_memory = shm / "lola-data-0000000000060002-00001"
            marker.touch()
            shared_memory.touch()
            (shm / "lifecycle_health_123").touch()
            occupied_service_ids = linux_lola_service_ids(partial_restart, shm)

            with patch("secrets.randbelow", side_effect=[0, 57]):
                manifests = dict(
                    lifecycle_manifests(
                        SERVICE_TEMPLATE, CONTROL_TEMPLATE, self.identities, occupied_service_ids=occupied_service_ids
                    )
                )
            self.check_manifests(manifests, 60003, 51057)
            self.assertEqual(occupied_service_ids, {60000, 60002})
            self.assertTrue(marker.exists())
            self.assertTrue(shared_memory.exists())

    def test_logging_configs(self):
        expected_ids = {
            "camera_provider": "CAM",
            "pose_estimator": "POSE",
            "pose_viewer": "VIEW",
            "vision_state_manager": "VSM",
            "vision_control": "CTRL",
            "launch_manager": "LCLM",
            "datarouter": "DR",
            "vision_diagnostics": "VDIA",
            "sovd_gateway": "SOVD",
        }
        directory = DIRECTORY / "logging"
        self.assertEqual({path.stem for path in directory.glob("*.json")}, set(expected_ids))
        for role, app_id in expected_ids.items():
            with self.subTest(role=role):
                config = json.loads((directory / f"{role}.json").read_text())
                self.assertEqual(config["appId"], app_id)
                self.assertIn(config["logMode"], {"kConsole", "kConsole|kRemote"})
                if "kRemote" in config["logMode"]:
                    self.assertTrue(self.identities[role]["managed"])
                    self.assertEqual(config["datarouterUid"], self.identities["datarouter"]["uid"])
                    self.assertFalse(config["dynamicDatarouterIdentifiers"])

    def test_launch_config(self):
        self.assertEqual(
            set(self.identities),
            (set(ROLES) - {"mw_com_config"}) | {"datarouter", "vision_diagnostics", "sovd_gateway"},
        )
        for key in ("uid", "gid"):
            ids = [identity[key] for identity in self.identities.values()]
            self.assertTrue(all(1024 <= value < 65534 for value in ids), ids)
            self.assertEqual(len(set(ids)), len(ids))
        types = {identity["security_type"] for identity in self.identities.values()}
        self.assertEqual(len(types), len(self.identities))
        for mode, enforced in (("platform", False), ("autonomous", True)):
            config = json.loads((DIRECTORY / mode / "launch_manager_config.json").read_text())
            self.assertEqual(set(config["components"]), set(ROLES) - {"mw_com_config", "vision_control"})
            profile = config["defaults"]["component_properties"]["application_profile"]
            self.assertEqual(profile["application_type"], "Reporting_And_Supervised")
            alive = profile["alive_supervision"]
            self.assertEqual(
                alive,
                {"reporting_cycle_ms": 2000, "failed_cycles_tolerance": 3, "min_indications": 1, "max_indications": 12},
            )
            self.assertEqual(config["alive_supervision"]["evaluation_cycle_ms"], 250)
            defaults = config["defaults"]["deployment_config"]
            self.assertEqual(defaults["ready_timeout_ms"], 15000)
            self.assertEqual(defaults["shutdown_timeout_ms"], 5000)
            self.assertEqual(config["run_targets"]["Off"]["transition_timeout_ms"], 6000)
            state_manager = config["components"]["vision_state_manager"]["deployment_config"]
            self.assertEqual(state_manager["environmental_variables"]["VISION_RECOVERY_DELAY_MS"], "3000")
            self.assertEqual(alive["reporting_cycle_ms"] % config["alive_supervision"]["evaluation_cycle_ms"], 0)
            for role, component in config["components"].items():
                with self.subTest(role=role, mode=mode):
                    deployment = component["deployment_config"]
                    sandbox = deployment["sandbox"]
                    environment = deployment["environmental_variables"]
                    interval = int(environment["VISION_ALIVE_INTERVAL_MS"])
                    log_config = Path(environment["MW_LOG_CONFIG_FILE"])
                    self.assertEqual(log_config.parts[-3:], ("etc", "logging", f"{role}.json"))
                    profile_override = component["component_properties"].get("application_profile", {})
                    reporting_cycle = {**alive, **profile_override.get("alive_supervision", {})}["reporting_cycle_ms"]
                    self.assertEqual(reporting_cycle, 2000)
                    self.assertEqual(reporting_cycle % config["alive_supervision"]["evaluation_cycle_ms"], 0)
                    self.assertEqual(interval, (reporting_cycle + 7) // 8)
                    identity = self.identities[role]
                    self.assertEqual((sandbox["uid"], sandbox["gid"]), (identity["uid"], identity["gid"]))
                    self.assertEqual(sandbox["supplementary_group_ids"], [])
                    self.assertEqual(sandbox.get("security_policy"), identity["security_type"] if enforced else None)

    def test_hailo_config_selects_live_estimator_only(self):
        config = json.loads((DIRECTORY / "hailo" / "launch_manager_config.json").read_text())
        estimator = config["components"]["pose_estimator"]
        self.assertEqual(estimator["component_properties"]["process_arguments"], ["etc/pose_estimator.json", "--hailo"])
        self.assertNotIn("VISION_TFLITE_LIBRARY", estimator["deployment_config"]["environmental_variables"])
        self.assertEqual(estimator["deployment_config"]["sandbox"]["security_policy"], "vision_estimator_t")

    def test_multimedia_config_preserves_managed_lifecycle(self):
        default = json.loads((DIRECTORY / "autonomous" / "launch_manager_config.json").read_text())
        multimedia = json.loads((DIRECTORY / "multimedia" / "launch_manager_config.json").read_text())
        components = multimedia["components"]
        camera = components["camera_provider"]["deployment_config"]["environmental_variables"]
        estimator = components["pose_estimator"]
        viewer = components["pose_viewer"]
        environment = viewer["deployment_config"]["environmental_variables"]
        self.assertEqual(camera.pop("VISION_CAMERA_BACKEND"), "imx708")
        self.assertEqual(environment.pop("VISION_VIEWER_BACKEND"), "screen")
        self.assertEqual(environment.pop("VISION_VIEWER_MODE"), "live")
        # A diagnostic build may retain the original dummy estimator.
        arguments = estimator["component_properties"]["process_arguments"]
        if len(arguments) == 2:
            path = "/opt/score-vision/lifecycle/etc/movenet-multipose.tflite"
            self.assertEqual(arguments.pop(), path)
            settings = estimator["deployment_config"]["environmental_variables"]
            self.assertEqual(settings.pop("VISION_TFLITE_LIBRARY"), "/usr/lib/libtensorflowlite_c.so")
            self.assertIn(int(settings.pop("VISION_MOVENET_LONG_EDGE")), range(32, 257, 32))
            self.assertIn(int(settings.pop("VISION_MOVENET_THREADS")), range(1, 5))
        self.assertEqual(viewer["component_properties"]["process_arguments"], ["etc/pose_viewer.json"])
        viewer["component_properties"]["process_arguments"].append("render/latest.ppm")
        self.assertEqual(multimedia, default)


if __name__ == "__main__":
    unittest.main()
