# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Observe the autonomous Pi 5 deployment during an attended one-shot trial."""

import json
from pathlib import Path
import re

from deploy.qnx.rpi5.tryboot import run
from tests.lifecycle import LifecycleScenario, ROLES
from tests.qnx.guest_target import check_users

RUNTIME = Path("/var/score-vision")
BIN = "/opt/score-vision/lifecycle/bin"
POLICY = r"VISION_BOOT immutable security policy active \(id=(\d+)\)"
PROCESS = re.compile(rf"^[ \t]*(\d+)[ \t]+(\d+)[ \t]+(\S+)[ \t]+/?{BIN[1:]}/(\S+)[ \t]*$", re.M)


class PiTarget:
    """Expose just the read operations needed by LifecycleScenario on the board."""

    def __init__(self, console):
        self.console = console

    def read(self, path):
        if path != RUNTIME / "lifecycle.log":
            raise ValueError(f"unexpected board log: {path}")
        # Four START, four READY and three subscriptions. Request one extra
        # record to detect a restart without streaming the entire camera log.
        text = self.console.shell(f"grep -E ' (START|READY|SUBSCRIBED) ' {path} | head -n 12")
        return text.encode()

    def verify_credentials(self, pid, identity):
        check_users(pid, identity, self.console.shell(f"pidin -p {pid} users"))


def observe(console, boot, manager):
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
    status = console.shell(
        f'test "$(cat {RUNTIME}/launch_manager.pid)" = {manager} && '
        f"test ! -e {RUNTIME}/launch_manager.exit && {BIN}/policy_exec"
    )
    assert re.findall(POLICY, status) == [policy], f"expected boot policy {policy}: {status}"

    identities = json.loads(Path("deploy/lifecycle/identities.json").read_text())
    target = PiTarget(console)
    scenario = LifecycleScenario(target, RUNTIME, "QNX 8 Pi 5 autonomous LoLa with secpol", identities)
    scenario.update()
    pids = scenario.latest_pids()
    assert pids.keys() == ROLES == scenario.starts.keys(), (scenario.starts, scenario.ready)
    assert len({manager, *pids.values()}) == 5, pids
    for role, pid in pids.items():
        assert len(scenario.starts[role]) == len(scenario.ready[role]) == 1, role
        start, started_pid = scenario.starts[role][0]
        assert started_pid == pid and start < scenario.ready[role][0][0], role
    assert sum(" SUBSCRIBED " in line for line in scenario.lines) == 3, scenario.lines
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
    return f"Policy {policy}, Launch Manager {manager}, four verified child identities, three LoLa subscriptions"


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("The board observer requires Python assertions enabled")
    run.cli(observer=observe)
