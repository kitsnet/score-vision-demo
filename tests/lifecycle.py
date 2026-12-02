"""Exercise Launch Manager recovery and its effect on the LoLa vision pipeline."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shlex
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

from tests.restart import FrameRecord, LocalTarget, PPM_HEADER

CAMERA = "camera_provider"
ESTIMATOR = "pose_estimator"
VIEWER = "pose_viewer"
STATE_MANAGER = "vision_state_manager"
ROLES = {CAMERA, ESTIMATOR, VIEWER, STATE_MANAGER}
PROCESS = re.compile(r"\b(START|READY) (\w+) (\d+)\b")
CREDENTIALS = re.compile(r"\bREADY (\w+) (\d+) uid=(\d+) gid=(\d+) supplementary_groups=(\d+)\b")
FRAME = re.compile(r"\b(FRAME|POSE|RAW|OVERLAY) (\d+) (\d+) (\d+)\b")
GREEN = b"\x14\xff\x32"
# The synthetic head pose is between rows 85 and 100. Read a prefix to
# avoid transferring an entire 900 KiB image on every QNX SSH poll.
IMAGE_PREFIX = len(PPM_HEADER) + 110 * 640 * 3


def without_pose_service(manifest):
    deployment = json.loads(manifest)
    deployment["serviceInstances"] = [
        instance for instance in deployment["serviceInstances"] if instance["instanceSpecifier"] != "Vision/Pose"
    ]
    return json.dumps(deployment) + "\n"


class LifecycleScenario:
    def __init__(self, target, directory, platform, identities):
        self.target = target
        self.directory = directory
        self.log = directory / "lifecycle.log"
        self.output = directory / "render/latest.ppm"
        self.identities = identities
        self.platform = platform
        self.lines = []
        self.ready = {}
        self.starts = {}
        self.frames = {}
        self.manager = None

    def start(self, launch_manager, config):
        command = f"cd {shlex.quote(str(self.directory))} && ulimit -c 0 && exec {shlex.join([str(launch_manager), '-c', str(config)])}"
        self.manager = self.target.start_manager(["/bin/sh", "-c", command], self.log)

    def update(self):
        content = self.target.read(self.log) or b""
        self.lines = content.rpartition(b"\n")[0].decode(errors="replace").splitlines()
        self.ready.clear()
        self.starts.clear()
        self.frames.clear()
        for index, line in enumerate(self.lines):
            for event, role, pid in PROCESS.findall(line):
                events = self.ready if event == "READY" else self.starts
                events.setdefault(role, []).append((index, int(pid)))
            for event, epoch, sequence, estimator in FRAME.findall(line):
                frame = FrameRecord(int(epoch), int(sequence), int(estimator))
                self.frames.setdefault(event, []).append((index, frame))

    def wait(self, predicate, description, timeout=60):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            status = self.manager.poll()
            assert status is None, f"Launch Manager exited with status {status}"
            self.update()
            result = predicate()
            if result:
                print(f"PASS: {description}", flush=True)
                return result
            time.sleep(0.05)
        raise AssertionError(description)

    def saw(self, text, after=0):
        return any(text in line for line in self.lines[after:])

    def latest_pids(self):
        return {role: events[-1][1] for role, events in self.ready.items()}

    def verify_credentials(self):
        logged = {
            (role, int(pid)): tuple(map(int, (uid, gid, groups)))
            for line in self.lines
            for role, pid, uid, gid, groups in CREDENTIALS.findall(line)
        }
        for role, pid in self.latest_pids().items():
            identity = self.identities[role]
            uid, gid = identity["uid"], identity["gid"]
            assert logged[role, pid] == (uid, gid, 0), (role, pid, logged[role, pid])
            self.target.verify_credentials(pid, identity)
            print(f"PASS: {role} PID {pid} has UID {uid}, GID {gid}, and no supplementary groups", flush=True)

    def rendered(self, overlay):
        data = self.target.read(self.output, IMAGE_PREFIX)
        return bool(
            data
            and len(data) == IMAGE_PREFIX
            and data.startswith(PPM_HEADER)
            and (GREEN in data[len(PPM_HEADER) :]) == overlay
        )

    def matching_overlay(self, after, condition):
        camera = {record[:2] for _, record in self.frames.get("FRAME", ())}
        poses = {record for _, record in self.frames.get("POSE", ())}
        return next(
            (
                frame
                for index, frame in self.frames.get("OVERLAY", ())
                if index >= after and condition(frame) and frame[:2] in camera and frame in poses
            ),
            None,
        )

    def initial_overlay(self):
        self.wait(
            lambda: set(self.ready) == ROLES and self.saw("RUN_TARGET FullVision initial"),
            "Launch Manager accepted all readiness reports and settled into FullVision",
        )
        self.verify_credentials()
        return self.wait(
            lambda: self.matching_overlay(0, lambda frame: True) if self.rendered(True) else None,
            "FullVision renders a green overlay for matching published Camera and Pose events",
        )

    def raw_video(self, after, camera_epoch):
        records = [
            frame
            for index, frame in self.frames.get("RAW", ())
            if index >= after and frame.camera_epoch == camera_epoch
        ]
        return len({frame.sequence for frame in records}) >= 2 and self.rendered(False)

    def assert_subscriptions(self, pids):
        for role, port in ((ESTIMATOR, "Camera"), (VIEWER, "Camera"), (VIEWER, "Pose")):
            if role in pids:
                marker = re.compile(rf"\bSUBSCRIBED {port} {pids[role]}\b")
                assert sum(len(marker.findall(line)) for line in self.lines) == 1, (role, port, pids[role])

    def kill_and_recover(self, role, before):
        pids = self.latest_pids()
        after = len(self.lines)
        started_at = time.monotonic()
        self.target.send_signal(pids[role], signal.SIGKILL)
        observed = {}
        saw_raw = False

        def recovered():
            nonlocal saw_raw
            now = time.monotonic()
            if any("unexpected termination of process" in line and role in line for line in self.lines[after:]):
                observed.setdefault("detection", now)
            if any(index >= after and pid != pids[role] for index, pid in self.starts.get(role, ())):
                observed.setdefault("startup", now)
            current = self.latest_pids()
            if current.get(role) != pids[role]:
                observed.setdefault("readiness", now)
            if role == ESTIMATOR and not saw_raw:
                saw_raw = self.raw_video(after, before.camera_epoch)
            overlay = self.matching_overlay(
                after,
                lambda frame: (
                    frame.estimator_epoch != before.estimator_epoch
                    and (frame.camera_epoch != before.camera_epoch) == (role == CAMERA)
                ),
            )
            if overlay:
                observed.setdefault("overlay", now)
            if (
                overlay
                and self.saw("RUN_TARGET FullVision request", after)
                and self.saw("RUN_TARGET fallback_run_target recovery", after)
                and self.rendered(True)
            ):
                return overlay
            return None

        overlay = self.wait(recovered, f"automatic {role} recovery restores synchronized rendered overlays")
        current = self.latest_pids()
        assert {"detection", "startup", "readiness", "overlay"} <= observed.keys(), observed
        assert current[role] != pids[role]
        assert current[ESTIMATOR] != pids[ESTIMATOR]
        assert current[STATE_MANAGER] == pids[STATE_MANAGER]
        survivors = {name: pids[name] for name in (CAMERA, VIEWER) if name != role}
        assert all(current[name] == pid for name, pid in survivors.items())
        assert not self.target.alive(pids[role])
        assert all(self.target.alive(pid) for pid in current.values())
        self.assert_subscriptions(current)
        self.verify_credentials()
        if role == ESTIMATOR:
            assert saw_raw, "the viewer must render advancing raw video during estimator downtime"
        timings = " ".join(f"{key}={(value - started_at) * 1000:.0f}ms" for key, value in observed.items())
        print(f"{self.platform} {role} SIGKILL to observation: {timings}", flush=True)
        return overlay

    def request_target(self, controller, name):
        argv = [str(controller), str(self.directory / "etc/vision_control.json"), name]
        client = self.target.start_as(argv, self.directory / f"{name}.log", self.identities["vision_control"])
        assert client.wait(timeout=15) == 0, self.target.read(self.directory / f"{name}.log")

    def explicit_transition(self, controller, before):
        pids = self.latest_pids()
        after = len(self.lines)
        self.request_target(controller, "RawVision")
        self.wait(
            lambda: self.saw("RUN_TARGET RawVision request", after) and self.raw_video(after, before.camera_epoch),
            "explicit RawVision transition stops inference while rendering raw video",
        )
        assert not self.target.alive(pids[ESTIMATOR])
        self.request_target(controller, "FullVision")
        overlay = self.wait(
            lambda: (
                self.matching_overlay(
                    after,
                    lambda frame: (
                        frame.camera_epoch == before.camera_epoch and frame.estimator_epoch != before.estimator_epoch
                    ),
                )
                if self.saw("RUN_TARGET FullVision request", after) and self.rendered(True)
                else None
            ),
            "explicit FullVision transition restores synchronized overlays",
        )
        current = self.latest_pids()
        assert all(current[role] == pids[role] for role in (CAMERA, VIEWER, STATE_MANAGER))
        assert current[ESTIMATOR] != pids[ESTIMATOR]
        self.assert_subscriptions(current)
        self.verify_credentials()
        return overlay

    def initialization_failure(self):
        self.wait(
            lambda: self.saw("RECOVERY_EXHAUSTED"),
            "failed estimator initialization reaches the bounded recovery limit",
            timeout=150,
        )
        assert ESTIMATOR not in self.ready
        assert len(self.starts[ESTIMATOR]) == 5
        self.verify_credentials()
        assert sum("RECOVERY_REQUEST FullVision" in line for line in self.lines) == 4
        assert self.saw("could not create skeleton for Vision/Pose")
        assert not self.saw("RUN_TARGET FullVision")
        assert all(len(self.ready[role]) == 1 for role in (CAMERA, VIEWER, STATE_MANAGER))
        camera_epoch = self.frames["FRAME"][-1][1].camera_epoch
        after = len(self.lines)
        self.wait(lambda: self.raw_video(after, camera_epoch), "latest fallback continues to render raw video")
        time.sleep(4)
        self.update()
        assert len(self.starts[ESTIMATOR]) == 5

    def close(self, verify):
        self.update()
        pids = {pid for events in self.starts.values() for _, pid in events}
        try:
            if self.manager.poll() is None:
                self.manager.send_signal(signal.SIGTERM)
            status = self.manager.wait(timeout=25)
            if verify:
                assert status == 0, f"Launch Manager shut down with status {status}"
                self.update()
                assert self.saw("Launch Manager completed with exit code value: 0")
                assert not self.saw("did not respond to SIGTERM")
                assert not self.saw("Transition to Off Run Target timed out")
                assert all(not self.target.alive(pid) for pid in pids)
                print("PASS: Launch Manager shut down all managed applications", flush=True)
        except subprocess.TimeoutExpired:
            self.manager.send_signal(signal.SIGKILL)
            self.manager.wait(timeout=5)
            raise
        finally:
            # Keep failures from leaving child processes in a native test environment.
            for pid in pids:
                if self.target.alive(pid):
                    self.target.send_signal(pid, signal.SIGKILL)


def verify_lifecycle(target, directory, binaries, config, platform, identities, *, initialization_failure=False):
    scenario = LifecycleScenario(target, directory, platform, identities)
    scenario.start(binaries / "launch_manager", config)
    with observed_lifecycle(scenario):
        if initialization_failure:
            scenario.initialization_failure()
        else:
            verify_recovery(scenario, binaries / STATE_MANAGER, scenario.initial_overlay())


def verify_recovery(scenario, controller, overlay):
    for _ in range(2):
        overlay = scenario.kill_and_recover(ESTIMATOR, overlay)
    overlay = scenario.explicit_transition(controller, overlay)
    overlay = scenario.kill_and_recover(CAMERA, overlay)
    scenario.kill_and_recover(VIEWER, overlay)


@contextmanager
def observed_lifecycle(scenario):
    verified = False
    try:
        yield
        verified = True
    finally:
        try:
            scenario.close(verified)
        finally:
            if not verified or sys.exc_info()[0]:
                scenario.update()
                relevant = [line for line in scenario.lines if not FRAME.search(line)]
                lifecycle = [
                    line for line in relevant if re.search(r"LCLM|\b(START|READY|RUN_TARGET|RECOVERY_\w+)\b", line)
                ]
                print("\n".join(lifecycle[-120:] + relevant[-20:]), flush=True)


class LocalLifecycleTarget(LocalTarget):
    start_manager = staticmethod(LocalTarget.start)

    @staticmethod
    def verify_credentials(pid, identity):
        uid, gid = identity["uid"], identity["gid"]
        status = Path(f"/proc/{pid}/status").read_text().splitlines()
        records = {key: values.split() for key, _, values in (line.partition(":") for line in status)}
        assert records["Uid"] == [str(uid)] * 4, records["Uid"]
        assert records["Gid"] == [str(gid)] * 4, records["Gid"]
        assert records["Groups"] == [], records["Groups"]

    @staticmethod
    def start_as(argv, log, identity):
        with log.open("w") as output:
            return subprocess.Popen(
                argv,
                stdout=output,
                stderr=subprocess.STDOUT,
                user=identity["uid"],
                group=identity["gid"],
                extra_groups=[],
            )

    @staticmethod
    def send_signal(pid, sig):
        os.kill(pid, sig)

    @staticmethod
    def alive(pid):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        return True


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--platform", default="native Linux")
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Launch Manager needs privileges to apply the deployment's process credentials")
    for failure in (False, True):
        with tempfile.TemporaryDirectory(prefix="vision-lifecycle-") as work:
            directory = Path(work)
            with tarfile.open(args.bundle) as bundle:
                bundle.extractall(directory, filter="data")
            subprocess.run([sys.executable, directory / "prepare.py"], check=True)
            identities = json.loads((directory / "identities.json").read_text())
            if failure:
                manifest = directory / "etc/pose_estimator.json"
                manifest.write_text(without_pose_service(manifest.read_text()))
            verify_lifecycle(
                LocalLifecycleTarget(),
                directory,
                directory / "bin",
                directory / "etc/launch_manager_config.bin",
                args.platform,
                identities,
                initialization_failure=failure,
            )


if __name__ == "__main__":
    main()
