# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Observe the autonomous Pi 5 deployment during an attended one-shot trial."""

from functools import partial
import json
from pathlib import Path
import re

from deploy.qnx.rpi5.tryboot import run
from tests.lifecycle import CAMERA, ESTIMATOR, LifecycleScenario, ROLES, STATE_MANAGER, VIEWER
from tests.qnx.guest_target import check_users
from tests.qnx.pi5_recovery import verify_recovery
from tests.support.diagnostics import diagnostic

RUNTIME = Path("/var/score-vision")
BIN = "/opt/score-vision/lifecycle/bin"
POLICY = r"VISION_BOOT immutable security policy active \(id=(\d+)\)"
PROCESS = re.compile(rf"^[ \t]*(\d+)[ \t]+(\d+)[ \t]+(\S+)[ \t]+/?{BIN[1:]}/(\S+)[ \t]*$", re.M)


class PiTarget:
    """Expose just the read operations needed by LifecycleScenario on the board."""

    def __init__(self, console, *, replaced=()):
        self.console = console
        # Each estimator subscribes to Camera, each viewer to Camera and Pose.
        self.subscriptions = 3 + (ESTIMATOR in replaced) + 2 * (VIEWER in replaced)
        # START/READY per instance, plus one extra record to catch unexpected restarts.
        self.limit = 2 * (len(ROLES) + len(replaced)) + self.subscriptions + 1
        self.pattern = " (START|READY|SUBSCRIBED) "
        if STATE_MANAGER in replaced:
            # Keep the exit, three activation callbacks and one request in
            # the same ordered snapshot as the two State Manager instances.
            self.pattern += "|terminated while ready|RUN_TARGET|RECOVERY_REQUEST"
            self.limit += 5

    def read(self, path):
        if path != RUNTIME / "lifecycle.log":
            raise ValueError(f"unexpected board log: {path}")
        text = self.console.shell(f"grep -E '{self.pattern}' {path} | head -n {self.limit}")
        return text.encode()

    def verify_credentials(self, pid, identity):
        check_users(pid, identity, self.console.shell(f"pidin -p {pid} users"))


def observe(console, boot, manager, *, fault=None, profile=None):
    """Run after the trial has verified the IFS size, FullVision, Alive and data progress."""
    markers = re.findall(
        r"VISION_BOOT (?:immutable security policy active .*|launch_manager pid=\d+|starting serial shell)", boot
    )
    assert len(markers) == 3 and markers[1:] == [
        f"VISION_BOOT launch_manager pid={manager}",
        "VISION_BOOT starting serial shell",
    ], f"unexpected policy / manager / shell boot order: {markers}"
    active = re.fullmatch(POLICY, markers[0])
    assert active, markers
    policy = active[1]
    identities = json.loads(Path("deploy/lifecycle/identities.json").read_text())
    initial = verify_deployment(console, manager, policy, identities)
    result = f"Policy {policy}, Launch Manager {manager}, four verified child identities, three LoLa subscriptions"
    if fault is not None:
        role, cause = fault
        original = initial.latest_pids()
        evidence = verify_recovery(console, manager, initial, profile, role, cause)
        replaced = {role, ESTIMATOR}
        current = verify_deployment(console, manager, policy, identities, original, replaced).latest_pids()
        if role != ESTIMATOR:
            name = {CAMERA: "Camera", VIEWER: "Viewer", STATE_MANAGER: "State Manager"}[role]
            result += f"\n{name} {cause} {original[role]} -> {current[role]}, estimator"
        else:
            result += f"\nEstimator {cause}"
        result += f" {original[ESTIMATOR]} -> {current[ESTIMATOR]}, {evidence}"
    return result


def verify_state_manager_restart(scenario):
    """Attribute the fallback and first request to the replacement State Manager."""
    events = [
        (i, diagnostic(line))
        for i, line in enumerate(scenario.lines)
        if " RUN_TARGET " in line or " RECOVERY_REQUEST " in line
    ]
    assert [event for _, event in events] == [
        ("VSM", "RUN_TARGET FullVision initial"),
        ("VSM", "RUN_TARGET fallback_run_target recovery"),
        ("VSM", "RECOVERY_REQUEST FullVision 1"),
        ("VSM", "RUN_TARGET FullVision request"),
    ], events
    initial, fallback, request, full = (i for i, _ in events)
    (ready, pid), (replacement_ready, _) = scenario.ready[STATE_MANAGER]
    exits = [
        i
        for i, line in enumerate(scenario.lines)
        if f"Component: {STATE_MANAGER} pid: {pid} terminated while ready (unexpected)" in line
    ]
    assert len(exits) == 1, exits
    assert ready < initial < exits[0] < scenario.starts[STATE_MANAGER][1][0] < replacement_ready < fallback, (
        scenario.lines
    )
    assert fallback < request < scenario.starts[ESTIMATOR][1][0] < full, scenario.lines


def verify_deployment(console, manager, policy, identities, original=None, replaced=()):
    status = console.shell(
        f'test "$(cat {RUNTIME}/launch_manager.pid)" = {manager} && '
        f"test ! -e {RUNTIME}/launch_manager.exit && {BIN}/policy_exec"
    )
    assert re.findall(POLICY, status) == [policy], f"expected boot policy {policy}: {status}"

    target = PiTarget(console, replaced=replaced)
    scenario = LifecycleScenario(target, RUNTIME, "QNX 8 Pi 5 autonomous LoLa with secpol", identities)
    scenario.update()
    pids = scenario.latest_pids()
    assert pids.keys() == ROLES == scenario.starts.keys(), (scenario.starts, scenario.ready)
    assert len({manager, *pids.values()}) == 5, pids
    assert min(manager, *pids.values()) > 1, pids
    for role, pid in pids.items():
        expected = [pid]
        if original is not None:
            if role in replaced:
                assert pid not in original.values(), f"{role} did not get a fresh PID"
                expected.insert(0, original[role])
            else:
                assert original[role] == pid, f"{role} restarted"
        assert [p for _, p in scenario.starts[role]] == [p for _, p in scenario.ready[role]] == expected, role
        for (start, _), (ready, _) in zip(scenario.starts[role], scenario.ready[role]):
            assert start < ready, role
    if STATE_MANAGER in replaced:
        verify_state_manager_restart(scenario)
    assert sum(" SUBSCRIBED " in line for line in scenario.lines) == target.subscriptions, scenario.lines
    if original:
        scenario.assert_subscriptions(original)
    scenario.assert_subscriptions(pids)
    scenario.verify_credentials()

    # Cross-check the logged identities against one live process tree.
    output = console.shell("pidin -F '%a %e %48_ %n' | grep '/lifecycle/bin/' | head -n 12")
    rows = PROCESS.findall(output)
    assert len(rows) < 12, "possibly truncated process tree"
    managers = [(pid, kind) for pid, _, kind, name in rows if name == "launch_manager"]
    assert managers == [(str(manager), "vision_launch_manager_t")], output
    for role, pid in pids.items():
        children = [(child, parent, kind) for child, parent, kind, name in rows if name == role]
        assert children == [(str(pid), str(manager), identities[role]["security_type"])], (role, output)
    return scenario


def main():
    if not __debug__:
        raise SystemExit("The board observer requires Python assertions enabled")
    parser = run.argument_parser()
    parser.description = __doc__
    parser.allow_abbrev = False
    faults = parser.add_mutually_exclusive_group()
    faults.add_argument(
        "--kill-estimator",
        dest="fault",
        action="store_const",
        const=(ESTIMATOR, "SIGKILL"),
        help="authorize one SIGKILL of the verified QNX estimator and check autonomous recovery",
    )
    faults.add_argument(
        "--stop-estimator",
        dest="fault",
        action="store_const",
        const=(ESTIMATOR, "SIGSTOP"),
        help="authorize one SIGSTOP of the verified QNX estimator and check Alive expiry and recovery",
    )
    faults.add_argument(
        "--stall-estimator",
        dest="fault",
        action="store_const",
        const=(ESTIMATOR, "loop stall"),
        help="authorize one pre-inference stall of the verified QNX estimator and check Alive expiry and recovery",
    )
    faults.add_argument(
        "--kill-camera",
        dest="fault",
        action="store_const",
        const=(CAMERA, "SIGKILL"),
        help="authorize one SIGKILL of the verified QNX camera provider and check camera and estimator recovery",
    )
    faults.add_argument(
        "--stop-camera",
        dest="fault",
        action="store_const",
        const=(CAMERA, "SIGSTOP"),
        help="authorize one SIGSTOP of the verified QNX camera provider and check video loss, Alive expiry and recovery",
    )
    faults.add_argument(
        "--kill-viewer",
        dest="fault",
        action="store_const",
        const=(VIEWER, "SIGKILL"),
        help="authorize one SIGKILL of the verified QNX viewer and check viewer and estimator recovery",
    )
    faults.add_argument(
        "--stop-viewer",
        dest="fault",
        action="store_const",
        const=(VIEWER, "SIGSTOP"),
        help="authorize one SIGSTOP of the verified QNX viewer and check producer progress, Alive expiry and recovery",
    )
    faults.add_argument(
        "--stop-state-manager",
        dest="fault",
        action="store_const",
        const=(STATE_MANAGER, "SIGSTOP"),
        help="authorize one SIGSTOP of the Vision State Manager and check Alive expiry and autonomous recovery",
    )
    args = parser.parse_args()
    observer = observe
    if args.fault:
        if args.check or args.profile not in ("synthetic", "movenet-headless"):
            parser.error("faults require a synthetic or movenet-headless trial without --check")
        observer = partial(observe, fault=args.fault, profile=args.profile)
    run.cli(args=args, observer=observer)


if __name__ == "__main__":
    main()
