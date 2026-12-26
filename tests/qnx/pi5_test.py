# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Replay bounded UART responses without needing a board or QNX SDK."""

import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from deploy.qnx.rpi5.tryboot import console
from tests.qnx.pi5 import BIN, observe

POLICY = "VISION_BOOT immutable security policy active (id=123)"
BOOT = f"""TRYBOOT_A_B_MODE
Trying partition: 3
Read ifs-rpi5.bin bytes 12345 hnd 0x46
{POLICY}
VISION_BOOT launch_manager pid=702
VISION_BOOT starting serial shell
"""


class ObserverTest(unittest.TestCase):
    def setUp(self):
        self.policy = POLICY
        self.log = ""
        self.users = {}
        self.tree = f"  702 2 vision_launch_manager_t {BIN}/launch_manager\n"
        self.health = "VSM DIAG log info verbose 3 RUN_TARGET FullVision initial\n"
        identities = json.loads(Path("deploy/lifecycle/identities.json").read_text())
        for role, pid, ports in (
            ("camera_provider", 801, ()),
            ("pose_estimator", 802, ("Camera",)),
            ("pose_viewer", 803, ("Camera", "Pose")),
            ("vision_state_manager", 804, ()),
        ):
            identity = identities[role]
            uid, gid = identity["uid"], identity["gid"]
            prefix = f"{identity['log_app_id']} DIAG log info verbose 3 "
            self.log += f"{prefix}START {role} {pid}\n"
            self.log += f"{prefix}READY {role} {pid} uid={uid} gid={gid} supplementary_groups=0\n"
            for port in ports:
                self.log += f"{prefix}SUBSCRIBED {port} {pid}\n"
            self.users[pid] = f"  {pid} bin/{role}" + f" {uid} {gid}" * 3 + "\n"
            self.tree += f"  {pid} 702 {identity['security_type']} {BIN[1:]}/{role}\n"
            self.health += f"Alive Supervision ( {role} ) switched to OK.\n"
        self.uart = Mock()
        self.uart.shell.side_effect = self.shell

    def shell(self, command):
        if command.startswith('test "$(cat /var/score-vision/launch_manager.pid)" = 702 && '):
            self.assertIn("test ! -e /var/score-vision/launch_manager.exit", command)
            self.assertTrue(command.endswith("/policy_exec"))
            output = self.policy
        elif command.startswith("grep -E ") and command.endswith("/lifecycle.log | head -n 12"):
            output = self.log
        elif command.startswith("pidin -p "):
            output = self.users[int(command.split()[2])]
        elif command.startswith("pidin -F "):
            output = self.tree
        else:
            self.fail(f"unexpected observer command {command}")
        return f"# {command}; echo TRIAL_'DONE'_$?\n{output}\nTRIAL_DONE_0\n"

    def test_observe_current_session(self):
        result = observe(self.uart, BOOT, 702)
        self.assertIn("Policy 123, Launch Manager 702", result)
        self.assertEqual(self.uart.shell.call_count, 7)
        self.uart.wait.assert_not_called()

    def test_reject_stale_boot_or_changed_policy(self):
        for boot in (BOOT + BOOT, BOOT.replace("702", "703"), BOOT.replace(POLICY, "") + POLICY):
            with self.subTest(boot=boot), self.assertRaises(AssertionError):
                observe(self.uart, boot, 702)
        self.uart.shell.assert_not_called()
        self.policy = POLICY.replace("123", "124")
        with self.assertRaises(AssertionError):
            observe(self.uart, BOOT, 702)

    def test_reject_wrong_credentials_parent_executable_type_and_duplicates(self):
        tree = self.tree
        for bad in (
            tree.replace("802 702", "802 703"),
            tree.replace("vision_estimator_t", "vision_viewer_t"),
            tree.replace("vision_launch_manager_t", "vision_development_t"),
            tree.replace("bin/pose_viewer", "bin/pose_viewer_other"),
            tree + tree.splitlines(keepends=True)[1],
            tree + f" 900 702 - {BIN}/camera_provider\n",
            tree + f" 901 1 - {BIN}/bounded_log\n" * 7,
        ):
            with self.subTest(tree=bad), self.assertRaises(AssertionError):
                self.tree = bad
                observe(self.uart, BOOT, 702)
        self.tree = tree
        self.users[802] = self.users[802].replace("21002", "0", 1)
        with self.assertRaises(AssertionError):
            observe(self.uart, BOOT, 702)

    def test_reject_restarts_and_missing_or_duplicate_subscriptions(self):
        original = self.log
        for old, new in (
            ("START pose_viewer 803", "START pose_viewer 805"),
            ("READY pose_estimator", "missing"),
            ("supplementary_groups=0", "supplementary_groups=1"),
            ("SUBSCRIBED Pose 803", "SUBSCRIBED Camera 803"),
            ("SUBSCRIBED Camera 802", "SUBSCRIBED Camera 888"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.log = original.replace(old, new)
                observe(self.uart, BOOT, 702)
        self.log = original + original.splitlines(keepends=True)[0]
        with self.assertRaises(AssertionError):
            observe(self.uart, BOOT, 702)

    @patch.object(console.time, "sleep")
    def test_observer_result_and_failure_preserve_trial_teardown(self, _sleep):
        overlays = [f"VIEW DIAG log debug verbose 4 OVERLAY 1 {n} 3\n" for n in (10, 20)]
        for fail in (False, True):
            with self.subTest(fail=fail):
                uart = Mock()
                uart.wait.side_effect = [BOOT, "Trying partition: 1\nBooting Linux"]
                uart.shell.side_effect = ["", *overlays, self.health, ""]
                observer = Mock(return_value="checked child identities")
                if fail:
                    observer.side_effect = AssertionError("bad tree")
                    with self.assertRaisesRegex(AssertionError, "bad tree"):
                        console.trial(uart, 12345, observer=observer)
                else:
                    self.assertIn("checked child identities", console.trial(uart, 12345, observer=observer))
                observer.assert_called_once_with(uart, BOOT, 702)
                self.assertIn("launch_manager.exit", uart.shell.call_args.args[0])
                uart.wait.assert_called_with("Booting Linux", 90, "shutdown -S reboot")


if __name__ == "__main__":
    unittest.main()
