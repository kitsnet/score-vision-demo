# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise Pi image selection failures on Linux without the QNX SDK."""

import tempfile
import unittest
from pathlib import Path

from deploy.qnx.rpi5.audit.image_audit import (
    PackedImage,
    check_authorization_probe,
    check_hailo,
    check_policy,
    check_sovd,
)

POLICY = "/proc/boot/secpol.bin"
BASELINE = "/proc/boot/secpol-collection.bin"
CONFIG = "/etc/secpolgenerate-rpi5.cfg"
COLLECTOR = {
    "/proc/boot/secpolgenerate": b"generator",
    "/proc/boot/libsecpol-gen.so.1": b"library",
    "/lib/dll/secpol-preload.so": b"preload",
    BASELINE: b"baseline",
    CONFIG: b"multimedia",
}
ELF = b"\x7fELF"
ESTIMATOR = "/opt/score-vision/lifecycle/bin/pose_estimator"
LAUNCH = "/opt/score-vision/lifecycle/etc/launch_manager_config.bin"
LIVE = {
    ESTIMATOR: ELF + b"vision-hailo\0",
    LAUNCH: b"--hailo\0",
    "/bin/hailo_worker": ELF,
    "/bin/hailo_supervisor": ELF,
    "/sbin/hailo8-qnx-pcie-driver": ELF,
    "/lib/libhailort.so.4.14.0": ELF,
    "/etc/yolov8s_pose.hef": b"model",
    "/lib/firmware/hailo/hailo8_fw.bin": b"firmware",
}


class ImageAuditTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.policy = self.root / "compiled"
        self.policy.write_bytes(b"reviewed")
        self.baseline = self.root / "baseline"
        self.baseline.write_bytes(b"baseline")
        self.config = self.root / "multimedia.cfg"
        self.config.write_bytes(b"multimedia")

    def image(self, files, links=None):
        entries = {}
        for path, data in files.items():
            file = self.root / path.lstrip("/")
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(data)
            entries[path] = ["", "", "555", "0", "0", "", "", "", "digest"]
        for path, target in (links or {}).items():
            entries[path] = ["", "", "777", "0", "0", "", "", target, "digest"]
        return PackedImage(self.root, entries)

    def test_only_the_authorization_image_contains_the_probe(self):
        path = "/opt/score-vision/tests/authorization_probe"
        check_authorization_probe(self.image({}), False)
        check_authorization_probe(self.image({path: ELF}), True)
        with self.assertRaises(ValueError):
            check_authorization_probe(self.image({path: ELF}), False)
        for image in (self.image({}), self.image({path: b"#!sh"}), self.image({}, {path: "/bin/sh"})):
            with self.assertRaises(ValueError):
                check_authorization_probe(image, True)

    def test_sovd_payload_is_complete_and_opt_in(self):
        root = "/opt/score-vision/lifecycle"
        files = {f"{root}/bin/start-sovd": b"#!/bin/sh", "/proc/boot/curl": ELF}
        for role in ("vision_diagnostics", "sovd_gateway"):
            files[f"{root}/bin/{role}"] = ELF
            files[f"{root}/etc/{role}.json"] = b"manifest"
            files[f"{root}/etc/logging/{role}.json"] = b"logging"
        self.assertIn(f"{root}/bin/sovd_gateway", check_sovd(self.image(files), True))
        self.assertFalse(check_sovd(self.image({}), False))
        for path in files:
            with self.subTest(missing=path), self.assertRaises(ValueError):
                check_sovd(self.image({k: v for k, v in files.items() if k != path}), True)
            with self.subTest(unexpected=path), self.assertRaises(ValueError):
                check_sovd(self.image({}, {path: "/bin/sh"}), False)
        with self.assertRaises(ValueError):
            check_sovd(self.image(files | {f"{root}/bin/sovd_gateway": b"#!/bin/sh"}), True)

    def test_enforced_policy_must_match_compiler_output(self):
        check_policy(self.image({POLICY: b"reviewed"}), self.policy)
        with self.assertRaisesRegex(ValueError, "secpol.bin differs"):
            check_policy(self.image({POLICY: b"other"}), self.policy)

    def test_links_resolve_inside_the_image_and_cycles_fail(self):
        image = self.image({"/bin/ksh": ELF}, {"/bin/sh": "ksh", "/usr/bin/sh": "/bin/sh", "/loop": "/loop"})
        self.assertEqual(image.resolve("/usr/bin/sh"), "/bin/ksh")
        self.assertIsNone(image.resolve("/usr/bin/absent"))
        with self.assertRaisesRegex(ValueError, "link loop"):
            image.resolve("/loop")

    def test_enforced_image_rejects_each_collection_path_even_as_a_link(self):
        for path in COLLECTOR:
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "enforced image"):
                check_policy(self.image({POLICY: b"reviewed"}, {path: POLICY}), self.policy)

    def test_collection_requires_both_policies_and_its_own_profile(self):
        files = {POLICY: b"reviewed", **COLLECTOR}
        check_policy(self.image(files), self.policy, self.baseline, self.config)
        for path in (POLICY, BASELINE, CONFIG):
            with self.subTest(path=path), self.assertRaisesRegex(ValueError, "differs"):
                check_policy(self.image(files | {path: b"other"}), self.policy, self.baseline, self.config)
        for path in COLLECTOR:
            with self.subTest(missing=path), self.assertRaisesRegex(ValueError, "missing regular file"):
                remaining = {key: value for key, value in files.items() if key != path}
                check_policy(self.image(remaining), self.policy, self.baseline, self.config)

    def test_live_requires_every_component_and_excludes_the_diagnostic_probe(self):
        check_hailo(self.image(LIVE), "live", collection=False, movenet=False)
        for path in LIVE:
            with self.subTest(missing=path), self.assertRaises(ValueError):
                remaining = {key: value for key, value in LIVE.items() if key != path}
                check_hailo(self.image(remaining), "live", collection=False, movenet=False)
        image = self.image(LIVE | {"/bin/hailo_probe": ELF})
        check_hailo(image, "live", collection=True, movenet=False)
        with self.assertRaisesRegex(ValueError, "unexpected Hailo input"):
            check_hailo(image, "live", collection=False, movenet=False)

    def test_probe_keeps_the_standard_estimator(self):
        files = LIVE | {ESTIMATOR: ELF, LAUNCH: b"--movenet", "/bin/hailo_probe": ELF}
        del files["/bin/hailo_worker"], files["/bin/hailo_supervisor"]
        image = self.image(files)
        check_hailo(image, "probe", collection=True, movenet=True)
        with self.assertRaisesRegex(ValueError, "estimator client"):
            check_hailo(image, "live", collection=True, movenet=False)
        with self.assertRaisesRegex(ValueError, "unexpected Hailo input"):
            check_hailo(image, "none", collection=True, movenet=True)

    def test_live_rejects_an_entirely_standard_payload(self):
        image = self.image({ESTIMATOR: ELF, LAUNCH: b"dummy"})
        check_hailo(image, "none", collection=False, movenet=False)
        with self.assertRaisesRegex(ValueError, "estimator client"):
            check_hailo(image, "live", collection=False, movenet=False)


if __name__ == "__main__":
    unittest.main()
