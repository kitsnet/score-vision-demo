#!/usr/bin/env python3
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Shared three-process restart scenario and direct Linux runner."""

import argparse
from pathlib import Path
import signal
import subprocess
import sys
import tempfile
import time

# Direct script launches start with tests/ on the import path. ITF imports this module.
if __name__ == "__main__" and not __package__:
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from generate_manifests import APPLICATION_IDS, DEPLOYMENT_VISION_IDS, SERVICE_TEMPLATE, role_manifests
from tests.support.diagnostics import complete_lines, diagnostic
from tests.support.frames import FrameRecord, PPM_HEADER
from tests.support.local_target import LocalTarget


class RestartScenario:
    def __init__(
        self, target, executables, directory, manifest_path, logging_config, service_ids, *, diagnostics=False
    ):
        self.target = target
        self.executables = executables
        self.directory = directory
        self.output = directory / "latest.ppm"
        self.processes = {}
        self.logs = {role: [] for role in executables}
        self.configs = {}
        for role, content in role_manifests(
            manifest_path, target.uid, service_ids=service_ids, diagnostics=diagnostics
        ):
            path = directory / f"{role}.json"
            target.write(path, content)
            self.configs[role] = path
            target.write(self.logging_path(role), (logging_config / f"{role}.json").read_text())

    def logging_path(self, role):
        return self.directory / f"logging-{role}.json"

    def start(self, role, *args):
        log = self.directory / f"{role}-{len(self.logs[role])}.log"
        self.logs[role].append(log)
        argv = [str(self.executables[role]), str(self.configs[role]), *map(str, args)]
        if role == "pose_viewer":
            argv.append(str(self.output))
        self.processes[role] = self.target.start(argv, log, env={"MW_LOG_CONFIG_FILE": str(self.logging_path(role))})

    def lines(self, log):
        return complete_lines(self.target.read(log))

    def records(self, log, kind):
        for line in self.lines(log):
            _, payload = diagnostic(line)
            fields = payload.split()
            if len(fields) == 4 and fields[0] == kind:
                yield FrameRecord(*map(int, fields[1:]))

    def viewer_records(self, kind):
        return list(self.records(self.logs["pose_viewer"][-1], kind))

    def overlay_after(self, index, predicate=lambda record: True):
        return next(
            (record for record in self.viewer_records("OVERLAY")[index:] if predicate(record)),
            None,
        )

    def offline_count(self):
        return sum(diagnostic(line) == ("VIEW", "CAMERA_OFFLINE") for line in self.lines(self.logs["pose_viewer"][-1]))

    def wait_for(self, predicate, description, timeout=15):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            for role, process in self.processes.items():
                status = process.poll()
                if status is not None:
                    raise RuntimeError(f"{role} (PID {process.pid}) exited with status {status}")
            value = predicate()
            if value:
                print(f"PASS: {description}", flush=True)
                return value
            time.sleep(0.05)
        raise AssertionError(description)

    def kill(self, role):
        process = self.processes[role]
        assert process.poll() is None, f"{role} exited before SIGKILL"
        process.send_signal(signal.SIGKILL)
        status = process.wait(timeout=5)
        del self.processes[role]
        assert status == -signal.SIGKILL, f"{role} exited with status {status} after SIGKILL"

    def close(self):
        for role in ("sovd_gateway", "vision_diagnostics", "pose_viewer", "pose_estimator", "camera_provider"):
            process = self.processes.pop(role, None)
            if process is None:
                continue
            if process.poll() is None:
                process.send_signal(signal.SIGTERM)
            try:
                process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                process.send_signal(signal.SIGKILL)
                process.wait(timeout=5)

    def run(self):
        self.start("pose_viewer")
        self.start("pose_estimator")
        self.wait_for(self.offline_count, "consumers start before camera")
        self.start("camera_provider")
        first = self.wait_for(lambda: self.overlay_after(0), "initial synchronized overlay")
        self.wait_for(
            lambda: self.target.read(self.output, len(PPM_HEADER)) == PPM_HEADER,
            "valid rendered PPM",
        )

        camera = self.processes["camera_provider"].pid
        viewer = self.processes["pose_viewer"].pid
        before = len(self.viewer_records("OVERLAY"))
        self.kill("pose_estimator")
        time.sleep(0.8)
        raw_count = len(self.viewer_records("RAW"))
        self.wait_for(
            lambda: len(self.viewer_records("RAW")) > raw_count,
            "raw video continues after estimator SIGKILL",
        )
        self.start("pose_estimator")
        second = self.wait_for(
            lambda: self.overlay_after(
                before,
                lambda record: (
                    record.estimator_epoch != first.estimator_epoch and record.camera_epoch == first.camera_epoch
                ),
            ),
            "estimator restart recovers with new epoch",
        )
        assert self.processes["camera_provider"].pid == camera
        assert self.processes["pose_viewer"].pid == viewer

        estimator = self.processes["pose_estimator"].pid
        before = len(self.viewer_records("OVERLAY"))
        offline_count = self.offline_count()
        self.kill("camera_provider")
        self.wait_for(
            lambda: self.offline_count() > offline_count and self.target.read(self.output, 0) is None,
            "camera loss expires old output",
        )
        self.start("camera_provider")
        third = self.wait_for(
            lambda: self.overlay_after(
                before,
                lambda record: (
                    record.camera_epoch != second.camera_epoch and record.estimator_epoch == second.estimator_epoch
                ),
            ),
            "camera restart recovers with new stream epoch",
        )
        assert self.processes["pose_estimator"].pid == estimator
        assert self.processes["pose_viewer"].pid == viewer

        camera = self.processes["camera_provider"].pid
        self.kill("pose_viewer")
        self.start("pose_viewer")
        fourth = self.wait_for(
            lambda: self.overlay_after(
                0,
                lambda record: (
                    record.camera_epoch == third.camera_epoch and record.estimator_epoch == third.estimator_epoch
                ),
            ),
            "viewer restart resubscribes",
        )
        assert self.processes["camera_provider"].pid == camera
        assert self.processes["pose_estimator"].pid == estimator

        overlays = {first, second, third, fourth}

        def published():
            frames = {frame[:2] for log in self.logs["camera_provider"] for frame in self.records(log, "FRAME")}
            poses = {pose for log in self.logs["pose_estimator"] for pose in self.records(log, "POSE")}
            return all(record[:2] in frames and record in poses for record in overlays)

        self.wait_for(published, "each recovered overlay matches a published camera frame and pose")


def verify_restarts(
    target, bin_dir, directory, logging_config, manifest=SERVICE_TEMPLATE, *, bazel_layout=False, isolated_target=False
):
    executables = {role: bin_dir / "apps" / role / role if bazel_layout else bin_dir / role for role in APPLICATION_IDS}
    service_ids = DEPLOYMENT_VISION_IDS if isolated_target else None
    scenario = RestartScenario(target, executables, directory, manifest, logging_config, service_ids)
    try:
        scenario.run()
    except Exception:
        for logs in scenario.logs.values():
            for log in logs:
                print(log, "\n".join(scenario.lines(log)[-20:]))
        raise
    finally:
        # Release viewer and estimator proxies before the camera stops offering.
        scenario.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    binaries = parser.add_mutually_exclusive_group(required=True)
    binaries.add_argument("--bin-dir", type=Path, help="directory with the three executables")
    binaries.add_argument("--bazel-bin", type=Path, help="Bazel output directory containing the apps subtree")
    parser.add_argument("--logging-config", type=Path)
    parser.add_argument("--manifest", type=Path, default=SERVICE_TEMPLATE, help="override the LoLa deployment template")
    parser.add_argument(
        "--isolated-target", action="store_true", help="use fixed service IDs on a fresh private target"
    )
    args = parser.parse_args()
    logging_config = args.logging_config or (args.bazel_bin or Path("bazel-bin")) / (
        "deploy/lifecycle/standalone_logging"
    )
    with tempfile.TemporaryDirectory(prefix="vision-test-") as directory:
        verify_restarts(
            LocalTarget(),
            (args.bazel_bin or args.bin_dir).resolve(),
            Path(directory),
            logging_config,
            args.manifest,
            bazel_layout=args.bazel_bin is not None,
            isolated_target=args.isolated_target,
        )


if __name__ == "__main__":
    main()
