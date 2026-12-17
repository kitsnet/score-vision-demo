# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise Launch Manager recovery and its effect on the LoLa vision pipeline."""

import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
import time

from tests.dlt import MulticastDiagnostics
from tests.support.diagnostics import LOG_APP_IDS, complete_lines, diagnostic
from tests.support.frames import FRAME, PPM_HEADER, frame_records
from tests.support.local_target import LocalTarget

CAMERA = "camera_provider"
ESTIMATOR = "pose_estimator"
VIEWER = "pose_viewer"
STATE_MANAGER = "vision_state_manager"
ROLES = {CAMERA, ESTIMATOR, VIEWER, STATE_MANAGER}
PROCESS = re.compile(r"\b(START|READY) (\w+) (\d+)\b")
CREDENTIALS = re.compile(r"\bREADY (\w+) (\d+) uid=(\d+) gid=(\d+) supplementary_groups=(\d+)\b")
SUPERVISION_ACTIVE = re.compile(r"Alive Supervision \( (\w+) \) switched to OK")
SUPERVISION_KILL = re.compile(r"Component: (\w+) pid: (\d+) alive supervision failed, stopping the resource forcefully")
APPLICATION_ERROR = re.compile(r"\b(?:CAM|POSE|VIEW|VSM)\s+\S+ log (?:error|fatal)\b")
GREEN = b"\x14\xff\x32"
# The synthetic head pose is between rows 85 and 100. Read a prefix to
# avoid transferring an entire 900 KiB image on every QNX SSH poll.
IMAGE_PREFIX = len(PPM_HEADER) + 110 * 640 * 3


def configured_recovery_delay(config_path):
    config = json.loads(config_path.read_text())
    environment = config["components"][STATE_MANAGER]["deployment_config"]["environmental_variables"]
    return int(environment["VISION_RECOVERY_DELAY_MS"]) / 1000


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
        self.remote = None
        self.verify_hud = False
        self.snapshot_count = 0
        self.snapshot_seconds = 0.0

    def start(self, launch_manager, config):
        logging_config = launch_manager.parent.parent / "etc/logging/launch_manager.json"
        command = (
            f"cd {shlex.quote(str(self.directory))} && ulimit -c 0 && "
            f"test -r {shlex.quote(str(logging_config))} && "
            f"export MW_LOG_CONFIG_FILE={shlex.quote(str(logging_config))} && "
            f"exec {shlex.join([str(launch_manager), '-c', str(config)])}"
        )
        self.manager = self.target.start_manager(["/bin/sh", "-c", command], self.log)

    def update(self):
        if self.remote:
            self.remote.drain()
        started = time.monotonic()
        self.lines = complete_lines(self.target.read(self.log))
        self.ready.clear()
        self.starts.clear()
        self.frames.clear()
        for index, line in enumerate(self.lines):
            app_id, payload = diagnostic(line)
            for event, role, pid in PROCESS.findall(payload):
                assert app_id == LOG_APP_IDS[role], line
                events = self.ready if event == "READY" else self.starts
                events.setdefault(role, []).append((index, int(pid)))
            for event, frame in frame_records(app_id, payload):
                self.frames.setdefault(event, []).append((index, frame))
        self.snapshot_count += 1
        self.snapshot_seconds += time.monotonic() - started

    def verify_remote(self, observer):
        expected = {("CAM", "FRAME"), ("POSE", "POSE"), ("VIEW", "OVERLAY"), ("VSM", "RUN_TARGET")}
        estimator = self.latest_pids()[ESTIMATOR]

        def received():
            observer.drain()
            return expected <= observer.observed and ("POSE", estimator) in observer.ready

        self.wait(received, "decoded multicast DLTv1 DIAG from all four apps, including the replacement estimator", 5)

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
            time.sleep(self.target.lifecycle_poll_interval)
        raise AssertionError(description)

    def saw(self, text, after=0):
        return any(text in line for line in self.lines[after:])

    def latest_pids(self):
        return {role: events[-1][1] for role, events in self.ready.items()}

    def verify_credentials(self):
        logged = {
            (role, int(pid)): tuple(map(int, (uid, gid, groups)))
            for line in self.lines
            for role, pid, uid, gid, groups in CREDENTIALS.findall(diagnostic(line)[1])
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

    def rendered_overlay(self, after, condition):
        overlay = self.matching_overlay(after, condition)
        return overlay if overlay and self.rendered(True) else None

    def initial_overlay(self, *, boot_started=None):
        self.wait(
            lambda: set(self.ready) == ROLES and self.saw("RUN_TARGET FullVision initial"),
            "Launch Manager accepted all readiness reports and settled into FullVision",
        )
        if boot_started is not None:
            print(f"Host boot-to-observed readiness: {time.monotonic() - boot_started:.2f}s", flush=True)
        overlay = self.wait(
            lambda: self.rendered_overlay(0, lambda frame: True),
            "FullVision renders a green overlay for matching published Camera and Pose events",
        )
        if boot_started is not None:
            print(f"Host boot-to-observed rendered overlay: {time.monotonic() - boot_started:.2f}s", flush=True)
        self.verify_credentials()
        self.require_supervision(ROLES)
        return overlay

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

    def require_supervision(self, roles, after=0):
        self.wait(
            lambda: roles <= {role for line in self.lines[after:] for role in SUPERVISION_ACTIVE.findall(line)},
            "Launch Manager activated supervision for " + ", ".join(sorted(roles)),
        )

    def inject_fault(self, role, pid, fault, estimator_epoch):
        if fault == "SIGKILL":
            self.target.send_signal(pid, signal.SIGKILL)
        elif fault == "SIGSTOP":
            self.target.send_signal(pid, signal.SIGSTOP)
            assert self.target.alive(pid), f"{role} PID {pid} must survive SIGSTOP"
        else:
            assert fault == "loop stall" and role == ESTIMATOR
            self.target.write(self.directory / f".fault-stall-estimator.{pid}.{estimator_epoch}", "")
            assert self.target.alive(pid), f"{role} PID {pid} must survive loop stall injection"

    def supervision_killed(self, role, pid, after):
        return any((role, str(pid)) in SUPERVISION_KILL.findall(line) for line in self.lines[after:])

    def fault_and_recover(self, role, before, fault="SIGKILL"):
        pids = self.latest_pids()
        self.assert_subscriptions(pids)
        after = len(self.lines)
        started_at = time.monotonic()
        self.inject_fault(role, pids[role], fault, before.estimator_epoch)
        observed = {}
        saw_raw = False

        def recovered():
            nonlocal saw_raw
            now = time.monotonic()
            if fault != "SIGKILL":
                if self.saw(f"Alive Supervision ( {role} ) switched to EXPIRED", after):
                    observed.setdefault("detection", now)
                if self.supervision_killed(role, pids[role], after):
                    observed.setdefault("termination", now)
            if self.saw(
                f"Component: {role} pid: {pids[role]} terminated while ready (unexpected), wait status: {signal.SIGKILL} ",
                after,
            ):
                observed.setdefault("exit", now)
            if any(index >= after and pid != pids[role] for index, pid in self.starts.get(role, ())):
                observed.setdefault("startup", now)
            current = self.latest_pids()
            if current.get(role) != pids[role]:
                observed.setdefault("readiness", now)
            if role == ESTIMATOR and not saw_raw:
                saw_raw = self.raw_video(after, before.camera_epoch)
                if saw_raw:
                    observed["raw"] = now
            if fault == "loop stall" and self.saw(f"ESTIMATOR_STALL {pids[role]} ", after):
                observed.setdefault("stall", now)
            if self.saw("RUN_TARGET FullVision request", after) and self.saw(
                "RUN_TARGET fallback_run_target recovery", after
            ):
                overlay = self.rendered_overlay(
                    after,
                    lambda frame: (
                        frame.estimator_epoch != before.estimator_epoch
                        and (frame.camera_epoch != before.camera_epoch) == (role == CAMERA)
                    ),
                )
                if overlay:
                    observed["overlay"] = time.monotonic()
                    return overlay
            return None

        overlay = self.wait(
            recovered,
            f"automatic {role} recovery restores synchronized rendered overlays",
            timeout=60 if fault == "SIGKILL" else 110,
        )
        current = self.latest_pids()
        assert {"exit", "startup", "readiness", "overlay"} <= observed.keys(), observed
        if fault != "SIGKILL":
            assert {"detection", "termination"} <= observed.keys(), observed
            assert {
                (name, int(pid)) for line in self.lines[after:] for name, pid in SUPERVISION_KILL.findall(line)
            } == {(role, pids[role])}, "a healthy process failed supervision"
            self.require_supervision({role, ESTIMATOR}, after)
            if fault == "loop stall":
                assert "stall" in observed
                stall_line = next(i for i, line in enumerate(self.lines) if f"ESTIMATOR_STALL {pids[role]} " in line)
                assert all(
                    frame.estimator_epoch != before.estimator_epoch
                    for i, frame in self.frames.get("POSE", ())
                    if i > stall_line
                ), "the stalled estimator published another pose"
            if role == CAMERA:
                assert self.saw("CAMERA_OFFLINE", after)
        assert current[role] != pids[role]
        assert current[ESTIMATOR] != pids[ESTIMATOR]
        survivors = {name: pids[name] for name in (CAMERA, VIEWER, STATE_MANAGER) if name != role}
        assert all(current[name] == pid for name, pid in survivors.items())
        assert not self.target.alive(pids[role])
        assert all(self.target.alive(pid) for pid in current.values())
        self.assert_subscriptions(current)
        self.verify_credentials()
        if role == ESTIMATOR:
            assert saw_raw, "the viewer must render advancing raw video during estimator downtime"
            if self.verify_hud:
                reason = "UNEXPECTED PROCESS EXIT" if fault == "SIGKILL" else "ALIVE SUPERVISION FAILURE"

                requests = sum("RECOVERY_REQUEST FullVision" in line for line in self.lines)
                assert 1 <= requests <= 4

                def records():
                    return [line for line in self.lines[after:] if " HUD_STATUS " in line]

                self.wait(
                    lambda: any(
                        re.search(
                            rf" FULLVISION ESTIMATOR: .* LAST: {reason} [0-9]+\.[0-9]+ S   RECOVERY REQUESTS {requests} ",
                            line,
                        )
                        for line in records()
                    ),
                    f"the HUD retains the {reason} reason, duration and request counter in FullVision",
                    timeout=5,
                )
                assert any(
                    f"RAWVISION / RECOVERY WAIT ESTIMATOR: UNAVAILABLE LAST: {reason}" in line for line in records()
                )
        events = ("stall", "raw", "detection", "termination", "exit", "startup", "readiness", "overlay")
        timings = " ".join(
            f"{event}={(observed[event] - started_at) * 1000:.0f}ms" for event in events if event in observed
        )
        print(f"{self.platform} {role} {fault} to host observation: {timings}", flush=True)
        return overlay

    def persistent_stall(self, before, recovery_delay):
        pids = self.latest_pids()
        after = len(self.lines)
        self.inject_fault(ESTIMATOR, pids[ESTIMATOR], "loop stall", before.estimator_epoch)
        self.wait(
            lambda: self.saw("RECOVERY_EXHAUSTED", after) and self.raw_video(after, before.camera_epoch),
            "fifth supervision failure leaves RawVision running with recovery budget exhausted",
        )
        assert self.saw(f"ESTIMATOR_STALL {pids[ESTIMATOR]} ", after)
        assert self.supervision_killed(ESTIMATOR, pids[ESTIMATOR], after)
        assert not self.target.alive(pids[ESTIMATOR])
        survivors = {role: pid for role, pid in pids.items() if role != ESTIMATOR}
        self.observe_exhaustion(recovery_delay, survivors, before.camera_epoch)
        self.assert_subscriptions(survivors)

    def observe_exhaustion(self, recovery_delay, survivors, camera_epoch):
        # Observe beyond a complete recovery timer, allowing another second
        # for the State Manager's timer evaluation and guest scheduling.
        deadline = time.monotonic() + recovery_delay + 1
        after = len(self.lines)

        def stable():
            assert len(self.starts[ESTIMATOR]) == 5
            assert sum("RECOVERY_REQUEST FullVision" in line for line in self.lines) == 4
            assert all(self.latest_pids()[role] == pid for role, pid in survivors.items())
            return time.monotonic() >= deadline and self.raw_video(after, camera_epoch)

        self.wait(
            stable, "RawVision stays active beyond the recovery delay without another attempt", recovery_delay + 16
        )
        assert all(self.target.alive(pid) for pid in survivors.values())

    def request_target(self, controller, name):
        argv = [str(controller), str(self.directory / "etc/vision_control.json"), name]
        client = self.target.start_as(
            argv,
            self.directory / f"{name}.log",
            self.identities["vision_control"],
            env={"MW_LOG_CONFIG_FILE": str(controller.parent.parent / "etc/logging/vision_control.json")},
        )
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
                self.rendered_overlay(
                    after,
                    lambda frame: (
                        frame.camera_epoch == before.camera_epoch and frame.estimator_epoch != before.estimator_epoch
                    ),
                )
                if self.saw("RUN_TARGET FullVision request", after)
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

    def initialization_failure(self, recovery_delay):
        started = time.monotonic()
        requests = []

        def exhausted():
            count = sum("RECOVERY_REQUEST FullVision" in line for line in self.lines)
            requests.extend([time.monotonic() - started] * (count - len(requests)))
            return self.saw("RECOVERY_EXHAUSTED")

        self.wait(exhausted, "failed estimator initialization reaches the bounded recovery limit", timeout=150)
        print(
            "Host FullVision request observations after scenario start: "
            + ", ".join(f"{elapsed:.2f}s" for elapsed in requests),
            flush=True,
        )
        assert ESTIMATOR not in self.ready
        self.require_supervision(ROLES - {ESTIMATOR})
        assert not any(ESTIMATOR in SUPERVISION_ACTIVE.findall(line) for line in self.lines)
        assert len(self.starts[ESTIMATOR]) == 5
        self.verify_credentials()
        assert sum("RECOVERY_REQUEST FullVision" in line for line in self.lines) == 4
        assert self.saw("could not create skeleton for Vision/Pose")
        assert not self.saw("RUN_TARGET FullVision")
        assert all(len(self.ready[role]) == 1 for role in (CAMERA, VIEWER, STATE_MANAGER))
        camera_epoch = self.frames["FRAME"][-1][1].camera_epoch
        after = len(self.lines)
        self.wait(lambda: self.raw_video(after, camera_epoch), "latest fallback continues to render raw video")
        self.observe_exhaustion(recovery_delay, self.latest_pids(), camera_epoch)
        assert ESTIMATOR not in self.ready
        assert not any(ESTIMATOR in SUPERVISION_ACTIVE.findall(line) for line in self.lines)
        assert not any(SUPERVISION_KILL.search(line) for line in self.lines)
        assert not self.saw("RUN_TARGET FullVision")
        print(f"Host bounded initialization-failure observation: {time.monotonic() - started:.2f}s", flush=True)

    def close(self, verify):
        self.update()
        pids = {pid for events in self.starts.values() for _, pid in events}
        after = len(self.lines)
        shutdown_started = None
        try:
            if self.manager.poll() is None:
                shutdown_started = time.monotonic()
                self.manager.send_signal(signal.SIGTERM)
            status = self.manager.wait(timeout=25)
            if verify:
                assert shutdown_started is not None, "Launch Manager exited before the shutdown request"
                shutdown_elapsed = time.monotonic() - shutdown_started
                assert status == 0, f"Launch Manager shut down with status {status}"
                self.update()
                assert self.saw("Launch Manager completed with exit code value: 0")
                assert not any(SUPERVISION_KILL.search(line) for line in self.lines[after:])
                assert not self.saw("did not terminate within the shutdown timeout, stopping it forcefully")
                assert not self.saw("Transition to Off Run Target timed out")
                assert all(not self.target.alive(pid) for pid in pids)
                print("PASS: Launch Manager shut down all managed applications", flush=True)
                print(f"Host SIGTERM-to-observed Launch Manager exit: {shutdown_elapsed:.2f}s", flush=True)
        except subprocess.TimeoutExpired:
            self.manager.send_signal(signal.SIGKILL)
            self.manager.wait(timeout=5)
            raise
        finally:
            # Keep failures from leaving child processes in a native test environment.
            for pid in pids:
                if self.target.alive(pid):
                    self.target.send_signal(pid, signal.SIGKILL)


def verify_lifecycle(
    target,
    directory,
    binaries,
    config,
    platform,
    identities,
    *,
    recovery_delay,
    initialization_failure=False,
    supervision=False,
    remote=None,
    verify_hud=False,
):
    scenario = LifecycleScenario(target, directory, platform, identities)
    scenario.remote = remote
    scenario.verify_hud = verify_hud
    scenario.start(binaries / "launch_manager", config)
    with observed_lifecycle(scenario):
        if initialization_failure:
            scenario.initialization_failure(recovery_delay)
        elif supervision:
            overlay = scenario.initial_overlay()
            overlay = scenario.fault_and_recover(ESTIMATOR, overlay, "SIGSTOP")
            for _ in range(3):
                overlay = scenario.fault_and_recover(ESTIMATOR, overlay, "loop stall")
            scenario.persistent_stall(overlay, recovery_delay)
        else:
            verify_recovery(scenario, binaries / STATE_MANAGER, scenario.initial_overlay())
            if remote:
                scenario.verify_remote(remote)


def verify_recovery(scenario, controller, overlay):
    for _ in range(2):
        overlay = scenario.fault_and_recover(ESTIMATOR, overlay)
    overlay = scenario.explicit_transition(controller, overlay)
    overlay = scenario.fault_and_recover(CAMERA, overlay)
    scenario.fault_and_recover(VIEWER, overlay)
    assert not any(SUPERVISION_KILL.search(line) for line in scenario.lines)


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
            print(
                f"Host lifecycle log reads and parsing: {scenario.snapshot_seconds:.2f}s "
                f"across {scenario.snapshot_count} snapshots",
                flush=True,
            )
            if not verified or sys.exc_info()[0]:
                log = scenario.target.read(scenario.log) or b""
                relevant = [line for line in log.decode(errors="replace").splitlines() if not FRAME.search(line)]
                lifecycle = [
                    line for line in relevant if re.search(r"LCLM|\b(START|READY|RUN_TARGET|RECOVERY_\w+)\b", line)
                ]
                errors = [line for line in relevant if APPLICATION_ERROR.search(line)]
                excerpt = dict.fromkeys(relevant[:60] + errors[:20] + lifecycle[-120:] + relevant[-20:])
                print("\n".join(excerpt), flush=True)


class LocalLifecycleTarget(LocalTarget):
    lifecycle_poll_interval = 0.05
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
    def start_as(argv, log, identity, *, env=None):
        with log.open("w") as output:
            return subprocess.Popen(
                argv,
                stdout=output,
                stderr=subprocess.STDOUT,
                user=identity["uid"],
                group=identity["gid"],
                extra_groups=[],
                env={**os.environ, **(env or {})},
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


@contextmanager
def observe_linux_remote(directory, target, identities, enabled):
    config = json.loads((directory / "etc/logging/camera_provider.json").read_text())
    if not enabled or "kRemote" not in config["logMode"]:
        yield None
        return
    channels = json.loads((directory / "etc/log-channels.json").read_text())
    channel = channels["channels"][channels["defaultChannel"]]
    observer = MulticastDiagnostics(
        channel["dstAddress"], channel["dstPort"], channel.get("multicastInterface", "0.0.0.0")
    )
    router_log = directory / "datarouter.log"
    router = target.start([sys.executable, str(directory / "run_datarouter.py")], router_log)
    try:
        yield observer
        assert router.poll() is None, router_log.read_text()
        target.verify_credentials(router.pid, identities["datarouter"])
    except AssertionError:
        print(router_log.read_text(), flush=True)
        raise
    finally:
        observer.socket.close()
        if router.poll() is None:
            router.terminate()
            try:
                router.wait(timeout=5)
            except subprocess.TimeoutExpired:
                router.kill()
                router.wait(timeout=5)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bundle", type=Path, required=True)
    parser.add_argument("--platform", default="native Linux")
    scenarios = parser.add_mutually_exclusive_group()
    scenarios.add_argument("--supervision", action="store_true")
    scenarios.add_argument("--recovery", action="store_true", help="run only crash recovery")
    scenarios.add_argument("--initialization-failure", action="store_true", help="run only failed initialization")
    parser.add_argument("--log-dir", type=Path, help="copy complete Launch Manager logs to this directory")
    parser.add_argument(
        "--isolated-target", action="store_true", help="use fixed service IDs on a fresh private target"
    )
    args = parser.parse_args()
    if os.geteuid() != 0:
        parser.error("Launch Manager needs privileges to apply the deployment's process credentials")
    if args.log_dir:
        args.log_dir.mkdir(parents=True, exist_ok=True)
    # Preserve the native command's two deployments unless a single case was requested.
    single_case = args.supervision or args.recovery or args.initialization_failure
    if args.isolated_target and not single_case:
        parser.error("select one scenario per isolated target")
    for failure in (args.initialization_failure,) if single_case else (False, True):
        with tempfile.TemporaryDirectory(prefix="vision-lifecycle-") as work:
            directory = Path(work)
            with tarfile.open(args.bundle) as bundle:
                bundle.extractall(directory, filter="data")
            prepare = [sys.executable, directory / "prepare.py"]
            if args.isolated_target:
                prepare.append("--isolated-target")
            subprocess.run(prepare, check=True)
            identities = json.loads((directory / "identities.json").read_text())
            if failure:
                manifest = directory / "etc/pose_estimator.json"
                manifest.write_text(without_pose_service(manifest.read_text()))
            target = LocalLifecycleTarget()
            generated_config = directory / "etc/launch_manager_config.json"
            viewer = json.loads(generated_config.read_text())["components"]["pose_viewer"]
            environment = viewer["deployment_config"]["environmental_variables"]
            try:
                with observe_linux_remote(directory, target, identities, not (failure or args.supervision)) as remote:
                    verify_lifecycle(
                        target,
                        directory,
                        directory / "bin",
                        directory / "etc/launch_manager_config.bin",
                        args.platform,
                        identities,
                        recovery_delay=configured_recovery_delay(generated_config),
                        initialization_failure=failure,
                        supervision=args.supervision,
                        remote=remote,
                        verify_hud=environment.get("VISION_VIEWER_HUD") == "1",
                    )
            finally:
                lifecycle_log = directory / "lifecycle.log"
                if args.log_dir and lifecycle_log.exists():
                    name = "initialization-failure" if failure else "supervision" if args.supervision else "recovery"
                    shutil.copyfile(lifecycle_log, args.log_dir / f"{name}.log")


if __name__ == "__main__":
    main()
