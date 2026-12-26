# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Replay bounded UART responses without needing a board or QNX SDK."""

import json
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

from deploy.qnx.rpi5.tryboot import console
from tests.qnx.pi5 import BIN, main, observe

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
        self.reset_board()

    def reset_board(self):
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
        elif command.startswith("grep -E ") and command.endswith(
            ("/lifecycle.log | head -n 12", "/lifecycle.log | head -n 15")
        ):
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

    @patch("tests.qnx.pi5.run.cli")
    def test_explicit_fault_options(self, cli):
        base = ["pi5", "--card", "aabbccdd", "--port", "COM5"]
        with patch("sys.argv", base):
            main()
        self.assertIs(cli.call_args.kwargs["observer"], observe)
        for option, fault in (("--kill-estimator", "SIGKILL"), ("--stop-estimator", "SIGSTOP")):
            for profile in ("synthetic", "movenet-headless"):
                with patch("sys.argv", base + ["--profile", profile, option]):
                    main()
                self.assertEqual(cli.call_args.kwargs["observer"].keywords, {"fault": fault, "profile": profile})
            cli.reset_mock()
            for options in (
                ["--check"],
                ["--profile", "movenet-button"],
                ["--profile", "movenet-timeout"],
                ["--profile", "movenet"],
            ):
                with patch("sys.argv", base + options + [option]), patch("sys.stderr"), self.assertRaises(SystemExit):
                    main()
            cli.assert_not_called()
        for options in (["--kill"], ["--stop"], ["--stop-estimator", "--kill-estimator"]):
            with patch("sys.argv", base + options), patch("sys.stderr"), self.assertRaises(SystemExit):
                main()
        cli.assert_not_called()

    def test_failed_identity_check_prevents_fault(self):
        self.tree = self.tree.replace("802 702", "802 703")
        for fault in ("SIGKILL", "SIGSTOP"):
            with self.assertRaises(AssertionError):
                observe(self.uart, BOOT, 702, fault=fault, profile="synthetic")
        self.assertFalse(any("kill -" in call.args[0] for call in self.uart.shell.call_args_list))

    def test_ambiguous_signal_is_never_retried(self):
        def shell(command):
            if command.startswith("grep -n ' POSE"):
                return "55:POSE DIAG log debug verbose 4 POSE 10 101 20\n"
            if "kill -" in command:
                raise TimeoutError("lost reply")
            return self.shell(command)

        self.uart.shell.side_effect = shell
        for fault in ("SIGKILL", "SIGSTOP"):
            self.uart.reset_mock()
            with self.assertRaisesRegex(TimeoutError, "lost reply"):
                observe(self.uart, BOOT, 702, fault=fault, profile="synthetic")
            self.assertEqual(sum("kill -" in call.args[0] for call in self.uart.shell.call_args_list), 1)

    def recovery(self, profile="synthetic", *, fault="SIGKILL", change=lambda text: text):
        self.reset_board()
        if fault == "SIGSTOP":
            for cycle, state in enumerate(
                ("switched to FAILED", "next cycle FAILED", "next cycle FAILED", "switched to EXPIRED"), 1
            ):
                self.health += (
                    f"Alive Supervision ( pose_estimator ) {state} , due to 0 reported alive indication(s) "
                    f"(expected >= 1 ). Failed supervision cycles: {cycle} / 3\n"
                )
            self.health += (
                "Component: pose_estimator pid: 802 alive supervision failed, stopping the resource forcefully\n"
            )
        history = (
            self.health
            + """Component: pose_estimator pid: 802 terminated while ready (unexpected), wait status: 9
VSM DIAG log info verbose 3 RUN_TARGET fallback_run_target recovery
VSM DIAG log info verbose 2 RECOVERY_REQUEST FullVision 1
VSM DIAG log info verbose 3 RUN_TARGET FullVision request
Alive Supervision ( pose_estimator ) switched to OK.
"""
        )
        history = "".join(f"{n * 10}:{line}\n" for n, line in enumerate(history.splitlines(), 1))
        live = profile == "movenet-headless"
        view = "RAW" if live else "OVERLAY"
        fallback = 120 if fault == "SIGSTOP" else 70
        replies = {
            "grep -n ' POSE": "55:POSE DIAG log debug verbose 4 POSE 10 101 20\n",
            "grep -n 'RUN_TARGET": f"{fallback + 20}:RUN_TARGET FullVision request\n",
            "! kill -0 802": "",
            "grep -nE 'RUN_TARGET": history,
            f"tail -n +{fallback} ": "2:VIEW DIAG log debug verbose 4 RAW 10 110 0\n3:VIEW DIAG log debug verbose 4 RAW 10 111 0\n",
            "grep -nE ' POSE": "154:POSE DIAG log debug verbose 4 POSE 10 200 30\n155:POSE DIAG log debug verbose 4 POSE 10 201 30\n",
            "grep -nE ' (RAW|OVERLAY)": "".join(
                f"{n}:VIEW DIAG log debug verbose 4 {view} 10 {n + 50} {0 if live else 30}\n" for n in (156, 157)
            ),
            "grep -nE ' MOVENET": "".join(
                f"{n}:POSE INFR log debug verbose 11 MOVENET_FRAME_NS 30 10 {n + 50} 0 11 12 1 1 1 25\n"
                for n in (158, 159)
            ),
        }

        if fault == "SIGSTOP":
            replies["kill -0 802"] = ""
            replies["tail -n +60 "] = (
                "2:VIEW DIAG log debug verbose 4 RAW 10 105 0\n3:VIEW DIAG log debug verbose 4 RAW 10 106 0\n"
            )

        def shell(command):
            if "&& kill -" in command:
                self.assertIn("pidin -p 802", command)
                self.assertIn("802 +702 +vision_estimator_t", command)
                self.assertTrue(command.endswith(f"/pose_estimator *$' && kill -{fault[3:]} 802"))
                self.users[805] = self.users[802].replace("802 ", "805 ")
                self.tree = change(self.tree.replace("802 ", "805 "))
                self.log += change(
                    "".join(line.replace("802", "805") for line in self.log.splitlines(True) if "802" in line)
                )
                return ""
            for prefix, reply in replies.items():
                if command.startswith(prefix):
                    return change(reply)
            return self.shell(command)

        self.uart.shell.side_effect = shell
        with patch("tests.qnx.pi5_recovery.time.sleep"):
            result = observe(self.uart, BOOT, 702, fault=fault, profile=profile)
        signals = [
            call.args[0].split("kill -")[-1] for call in self.uart.shell.call_args_list if "kill -" in call.args[0]
        ]
        expected = ["STOP 802", "0 802"] if fault == "SIGSTOP" else ["KILL 802"]
        self.assertEqual(signals, [*expected, "0 802 2>/dev/null"])
        return result

    def test_crash_and_empty_scene(self):
        self.assertIn("802 -> 805", self.recovery())
        self.assertIn("raw, zero people", self.recovery("movenet-headless"))

    def test_suspension_and_empty_scene(self):
        self.assertIn("SIGSTOP 802 -> 805, raw 105 to 106 before Alive expiry", self.recovery(fault="SIGSTOP"))
        self.assertIn("raw, zero people", self.recovery("movenet-headless", fault="SIGSTOP"))

    def test_crash_and_supervision_are_distinct(self):
        def remove_supervision(text):
            return "".join(
                line
                for line in text.splitlines(True)
                if "reported alive" not in line and "alive supervision failed" not in line
            )

        with self.assertRaises(AssertionError):
            self.recovery(fault="SIGSTOP", change=remove_supervision)
        with self.assertRaises(AssertionError):
            self.recovery(
                change=lambda text: text.replace(
                    "60:Component",
                    "58:Component: pose_estimator pid: 802 alive supervision failed, stopping the resource forcefully\n60:Component",
                )
            )

    def test_reject_wrong_supervision_cause_pid_order_or_video(self):
        for old, new in (
            ("switched to EXPIRED", "next cycle FAILED"),
            ("0 reported", "13 reported"),
            ("3 / 3", "2 / 3"),
            ("4 / 3", "4 / 4"),
            ("pid: 802 alive", "pid: 806 alive"),
            ("pose_estimator pid: 802 alive", "pose_viewer pid: 802 alive"),
            ("alive supervision failed", "unrelated"),
            ("100:Component", "89:Component"),
            ("55:POSE", "65:POSE"),
            ("3:VIEW DIAG log debug verbose 4 RAW 10 106", "32:VIEW DIAG log debug verbose 4 RAW 10 106"),
            ("RAW 10 106", "RAW 11 106"),
            ("RAW 10 106", "RAW 10 105"),
            ("RAW 10 106", "RAW 10 110"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.recovery(fault="SIGSTOP", change=lambda text: text.replace(old, new))

    def test_reject_incomplete_or_incorrect_recovery(self):
        for old, new in (
            ("pid: 802", "pid: 806"),
            ("wait status: 9", "wait status: 15"),
            ("switched to OK", "switched to EXPIRED"),
            ("RECOVERY_REQUEST FullVision 1", "RECOVERY_REQUEST FullVision 2"),
            ("2:VIEW", "15:VIEW"),
            ("RAW 10 111", "RAW 10 110"),
            ("POSE 10 201", "POSE 11 201"),
            (" 30\n", " 20\n"),
            ("OVERLAY 10 206 30", "RAW 10 206 0"),
            ("805 702", "805 777"),
            ("803 702", "806 702"),
            ("SUBSCRIBED Camera 805", "SUBSCRIBED Pose 803"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.recovery(change=lambda text: text.replace(old, new))
        with self.assertRaises(AssertionError):
            self.recovery("movenet-headless", change=lambda text: text.replace(" 0 11 12 ", " 1 11 12 "))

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
