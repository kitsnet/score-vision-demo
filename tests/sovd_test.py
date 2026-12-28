# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Read the local OpenSOVD app while standalone LoLa providers restart."""

from http.client import HTTPConnection
import json
from pathlib import Path
import socket
import tempfile
import unittest

from generate_manifests import APPLICATION_IDS, SERVICE_TEMPLATE
from tests.restart import RestartScenario
from tests.support.local_target import LocalTarget

RESOURCE = "/sovd/v1/apps/vision/data/pipeline.status"


class LocalHTTP(HTTPConnection):
    def __init__(self, path):
        super().__init__("localhost", timeout=3)
        self.path = path

    def connect(self):
        self.sock = socket.socket(socket.AF_UNIX)
        self.sock.settimeout(self.timeout)
        self.sock.connect(str(self.path))


class VisionDiagnosticsTest(unittest.TestCase):
    def request(self, path, method="GET", expected=200):
        connection = LocalHTTP(self.socket)
        try:
            body = None if method == "GET" else '{"data":{}}'
            connection.request(method, path, body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            content = response.read()
            self.assertEqual(response.status, expected, content)
            return json.loads(content)
        finally:
            connection.close()

    def status(self):
        result = self.request(RESOURCE)
        self.assertEqual(result["id"], "pipeline.status")
        data = result["data"]
        self.assertEqual(set(data), {"camera", "pose"})
        camera, pose = data["camera"], data["pose"]
        if camera:
            self.assertEqual(set(camera), {"epoch", "sequence", "age_ms"})
            self.assertIsInstance(camera["epoch"], str)
            self.assertIsInstance(camera["sequence"], str)
            self.assertLess(camera["age_ms"], 1000)
        if pose:
            self.assertIsNotNone(camera)
            self.assertEqual(set(pose), {"estimator_epoch", "sequence", "age_ms", "inference_us"})
            self.assertIsInstance(pose["estimator_epoch"], str)
            self.assertIsInstance(pose["sequence"], str)
            self.assertLessEqual(int(pose["sequence"]), int(camera["sequence"]))
            self.assertLess(pose["age_ms"], 1000)
            self.assertGreater(pose["inference_us"], 0)
        return camera, pose

    def test_standalone_recovery(self):
        self.assertNotEqual(LocalTarget.uid, 0)
        with tempfile.TemporaryDirectory(dir="/tmp") as work:
            directory = Path(work)
            executables = {role: Path("apps") / role / role for role in APPLICATION_IDS}
            demo = RestartScenario(
                LocalTarget(),
                executables,
                directory,
                SERVICE_TEMPLATE,
                Path("deploy/lifecycle/standalone_logging"),
                None,
                diagnostics=True,
            )
            log = directory / "observer.log"
            self.socket = directory / "private/vision.sock"
            observer = LocalTarget.start(
                ["apps/vision_diagnostics/vision_diagnostics", demo.configs["vision_diagnostics"], self.socket.parent],
                log,
                env={"MW_LOG_CONFIG_FILE": "apps/vision_diagnostics/logging.json"},
            )
            demo.processes["vision_diagnostics"] = observer
            try:
                self.check_pipeline(demo)
                observer.terminate()
                self.assertEqual(observer.wait(timeout=5), 0)
                del demo.processes["vision_diagnostics"]
                self.assertFalse(self.socket.parent.exists())
                for service in ("Camera", "Pose"):
                    self.assertEqual(log.read_text().count(f"SUBSCRIBED {service} {observer.pid}"), 1)
                before = len(demo.viewer_records("OVERLAY"))
                demo.wait_for(lambda: demo.overlay_after(before), "vision continues after diagnostics exits")
            finally:
                if observer.poll() is None:
                    observer.kill()
                    observer.wait(timeout=5)
                demo.close()
                print(log.read_text())

    def check_pipeline(self, demo):
        demo.wait_for(self.socket.is_socket, "local socket created before any provider starts")
        self.assertEqual(self.socket.parent.stat().st_mode & 0o777, 0o700)
        self.assertEqual([app["id"] for app in self.request("/sovd/v1/apps")["items"]], ["vision"])
        self.assertEqual(self.status(), (None, None))
        schema = self.request(RESOURCE + "?include-schema=true")["schema"]
        self.assertEqual(set(schema["properties"]["data"]["properties"]), {"camera", "pose"})
        self.request(RESOURCE, "PUT", 405)

        def active():
            camera, pose = self.status()
            return pose and (camera, pose)

        def published(camera, pose):
            epoch = int(camera["epoch"])
            frame = (epoch, int(camera["sequence"]), 0)
            result = (epoch, int(pose["sequence"]), int(pose["estimator_epoch"]))
            return frame in demo.records(demo.logs["camera_provider"][-1], "FRAME") and result in demo.records(
                demo.logs["pose_estimator"][-1], "POSE"
            )

        demo.start("pose_viewer")
        demo.start("pose_estimator")
        demo.start("camera_provider")
        first = demo.wait_for(active, "live snapshot")
        demo.wait_for(lambda: published(*first), "reported IDs match Camera and Pose publication records")
        demo.wait_for(lambda: demo.overlay_after(0), "viewer receives the same streams alongside diagnostics")
        demo.kill("pose_estimator")

        def camera_only():
            camera, pose = self.status()
            return camera and not pose and int(camera["sequence"]) > int(first[0]["sequence"])

        demo.wait_for(camera_only, "pose expires while camera advances")
        demo.start("pose_estimator")
        second = demo.wait_for(active, "estimator resumes")
        self.assertEqual(second[0]["epoch"], first[0]["epoch"])
        self.assertNotEqual(second[1]["estimator_epoch"], first[1]["estimator_epoch"])
        demo.wait_for(lambda: published(*second), "replacement estimator IDs match")
        demo.kill("camera_provider")
        demo.wait_for(lambda: self.status() == (None, None), "camera outage clears both samples")
        demo.start("camera_provider")
        third = demo.wait_for(active, "camera resumes")
        self.assertNotEqual(third[0]["epoch"], second[0]["epoch"])
        self.assertEqual(third[1]["estimator_epoch"], second[1]["estimator_epoch"])
        demo.wait_for(lambda: published(*third), "replacement camera IDs match")
        demo.wait_for(
            lambda: demo.overlay_after(0, lambda frame: frame.camera_epoch == int(third[0]["epoch"])),
            "viewer recovers alongside diagnostics",
        )


if __name__ == "__main__":
    unittest.main()
