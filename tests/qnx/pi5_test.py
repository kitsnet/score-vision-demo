# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Replay bounded UART responses without needing a board or QNX SDK."""

from itertools import combinations
import json
from pathlib import Path
import re
import unittest
from unittest.mock import Mock, call, patch

from deploy.qnx.rpi5.tryboot import console
from tests.qnx.authorization import CANNOT_OPEN_SHM, ETC, PROBE_DIR
from tests.qnx.pi5_authorization import PiAuthorization, PROBE, ProbeTarget
from tests.qnx.pi5 import BIN, main, observe
from tests.qnx import pi5_sovd

FAULTS = {
    "--kill-estimator": ("pose_estimator", "SIGKILL"),
    "--exhaust-recovery-budget": ("pose_estimator", "recovery budget"),
    "--stop-estimator": ("pose_estimator", "SIGSTOP"),
    "--stall-estimator": ("pose_estimator", "loop stall"),
    "--kill-camera": ("camera_provider", "SIGKILL"),
    "--stop-camera": ("camera_provider", "SIGSTOP"),
    "--kill-viewer": ("pose_viewer", "SIGKILL"),
    "--stop-viewer": ("pose_viewer", "SIGSTOP"),
    "--stop-state-manager": ("vision_state_manager", "SIGSTOP"),
}
STALL = "58:POSE DIAG log warn verbose 5 ESTIMATOR_STALL 802 10 104 123456\n"
POLICY = "VISION_BOOT immutable security policy active (id=123)"
BOOT = f"""TRYBOOT_A_B_MODE
Trying partition: 3
Read ifs-rpi5.bin bytes 12345 hnd 0x46
{POLICY}
VISION_BOOT launch_manager pid=702
VISION_BOOT starting serial shell
"""


def injects_fault(command):
    return any(token in command for token in ("kill -KILL", "kill -STOP", ".fault-stall-estimator."))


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
            tuple(f"/lifecycle.log | head -n {n}" for n in (12, 15, 17, 19, 22))
        ):
            if command.endswith("head -n 22"):
                self.assertIn("|terminated while ready|RUN_TARGET|RECOVERY_REQUEST", command)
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
    def test_sovd_requires_explicit_headless_profile_and_fault(self, cli):
        base = ["pi5", "--card", "aabbccdd", "--port", "COM5", "--sovd"]
        profile = ["--profile", "movenet-headless"]
        for options in ([], ["--kill-estimator"]):
            with patch("sys.argv", base + profile + options):
                main()
            self.assertTrue(cli.call_args.kwargs["args"].sovd)
            self.assertEqual(
                cli.call_args.kwargs["observer"].keywords["fault"], FAULTS[options[0]] if options else None
            )
        cli.reset_mock()
        for options in (
            [],
            ["--profile", "movenet"],
            profile + ["--check"],
            profile + ["--authorization"],
            profile + ["--kill-camera"],
        ):
            with patch("sys.argv", base + options), patch("sys.stderr"), self.assertRaises(SystemExit):
                main()
        cli.assert_not_called()

    @patch("tests.qnx.pi5.run.cli")
    def test_sovd_http_selects_host_reads(self, cli):
        base = ["pi5", "--card", "aabbccdd", "--port", "COM5", "--profile", "movenet-headless", "--sovd-http"]
        with patch("sys.argv", base):
            main()
        self.assertEqual(cli.call_args.kwargs["observer"].keywords["sovd"], "http")
        self.assertIsNone(cli.call_args.kwargs["args"].fault)
        for option in ("--sovd", "--authorization", "--check", "--kill-camera"):
            with patch("sys.argv", base + [option]), patch("sys.stderr"), self.assertRaises(SystemExit):
                main()
        cli.assert_called_once()

    def test_sovd_http_uses_one_board_address(self):
        self.uart.shell.side_effect = None
        row = "    inet 192.0.2.2 netmask 0xffffff00 broadcast 192.0.2.255\n"
        self.uart.shell.return_value = "cgem0: flags=8843\n" + row
        self.assertEqual(pi5_sovd.ethernet_address(self.uart), "192.0.2.2")
        self.uart.shell.assert_called_once_with("ifconfig cgem0")
        for value in ("", row * 2, row.replace("192.0.2.2 ", "127.0.0.1 ")):
            self.uart.shell.return_value = value
            with self.assertRaises(ValueError):
                pi5_sovd.ethernet_address(self.uart)

    def test_sovd_requires_both_publisher_records(self):
        scenario = Mock(log="/var/score-vision/lifecycle.log")
        scenario.identities = json.loads(Path("deploy/lifecycle/identities.json").read_text())
        response = {
            "id": "pipeline.status",
            "data": {
                "camera": {"epoch": "10", "sequence": "120", "age_ms": 8},
                "pose": {"estimator_epoch": "20", "sequence": "117", "age_ms": 105, "inference_us": 71234},
            },
        }
        body = "# tty echo\nSOVD_BEGIN\n" + json.dumps(response) + "\n200\nTRIAL_DONE_0\n"
        pose = "40:POSE DIAG log debug verbose 4 POSE 10 117 20\n"
        frame = "41:CAM DIAG log debug verbose 4 FRAME 10 120 0\n"
        self.uart.shell.side_effect = [body, pose + frame]
        self.assertEqual(pi5_sovd.reading(self.uart, scenario), (10, 120, 20, 117))
        request = self.uart.shell.call_args_list[0].args[0]
        self.assertIn("--unix-socket " + str(pi5_sovd.SOCKET), request)
        self.assertIn("on -T sovd_gateway_t -u 21008:21008", request)
        with patch.object(pi5_sovd, "read_status", return_value=response) as get:
            self.uart.shell.side_effect = [pose + frame]
            self.assertEqual(pi5_sovd.reading(self.uart, scenario, "192.0.2.2"), (10, 120, 20, 117))
            get.assert_called_once_with("192.0.2.2", 8080)
        for records in (frame, pose, pose + frame + frame, pose.replace("117", "116") + frame):
            self.uart.shell.side_effect = [body, records]
            with self.assertRaises(AssertionError):
                pi5_sovd.reading(self.uart, scenario)

    @patch("tests.qnx.pi5_sovd.verify_recovery")
    @patch("tests.qnx.pi5_sovd.reading", side_effect=AssertionError("missing publisher record"))
    def test_failed_sovd_read_stops_both_roles_without_injection(self, read, recover):
        identities = json.loads(Path("deploy/lifecycle/identities.json").read_text())
        initial = Mock(identities=identities)
        self.uart.shell.side_effect = [
            "40:POSE DIAG log debug verbose 4 POSE 10 117 20\n",
            "",
            "",
            "",
            f"  805 vision_diagnostics_t    {BIN}/vision_diagnostics    \n",
            "805 vision_diagnostics" + " 21007 21007" * 3,
            " SUBSCRIBED Camera 805\n SUBSCRIBED Pose 805\n",
            "",
            "",
            f"  806 sovd_gateway_t    {BIN}/sovd_gateway    \n",
            "806 sovd_gateway" + " 21008 21008" * 3,
            " SUBSCRIBED PipelineStatus 806\n",
            "",
            "",
            "",
        ]
        with self.assertRaisesRegex(AssertionError, "missing publisher record"):
            pi5_sovd.verify_sovd(self.uart, 702, initial, Mock(), FAULTS["--kill-estimator"])
        recover.assert_not_called()
        read.assert_called_once()
        stop_gateway, stop_publisher = self.uart.shell.call_args_list[-2:]
        self.assertIn("kill -TERM 806", stop_gateway.args[0])
        self.assertIn("kill -TERM 805", stop_publisher.args[0])

    def test_sovd_process_requires_unique_identity(self):
        identity = json.loads(Path("deploy/lifecycle/identities.json").read_text())["sovd_gateway"]
        row = f"  805 sovd_gateway_t    {BIN[1:]}/sovd_gateway    \n"
        users = "  805 bin/sovd_gateway" + " 21008 21008" * 3 + "\n"
        self.uart.shell.side_effect = [row, users]
        self.assertEqual(pi5_sovd.process(self.uart, "sovd_gateway", identity), 805)
        for table, detail in (
            (row + row, users),
            (row.replace("_t ", "_wrong "), users),
            (row, users.replace("21008", "21007")),
        ):
            self.uart.shell.side_effect = [table, detail]
            with self.assertRaises(AssertionError):
                pi5_sovd.process(self.uart, "sovd_gateway", identity)

    @patch("tests.qnx.pi5.run.cli")
    def test_explicit_fault_options(self, cli):
        base = ["pi5", "--card", "aabbccdd", "--port", "COM5"]
        with patch("sys.argv", base):
            main()
        self.assertIs(cli.call_args.kwargs["observer"], observe)
        for option, fault in FAULTS.items():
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
        abbreviated = [
            (arg,)
            for arg in (
                "--kill",
                "--kill-cam",
                "--kill-view",
                "--exhaust",
                "--stop",
                "--stop-cam",
                "--stop-view",
                "--stop-state",
                "--stall",
            )
        ]
        for options in [*abbreviated, *combinations(FAULTS, 2)]:
            with patch("sys.argv", [*base, *options]), patch("sys.stderr"), self.assertRaises(SystemExit):
                main()
        cli.assert_not_called()

    @patch("tests.qnx.pi5.run.cli")
    def test_authorization_is_explicit_and_synthetic_only(self, cli):
        base = ["pi5", "--card", "aabbccdd", "--port", "COM5"]
        for options in ([], ["--kill-estimator"]):
            with patch("sys.argv", base + ["--authorization", *options]):
                main()
            self.assertTrue(cli.call_args.kwargs["args"].authorization)
            self.assertEqual(
                cli.call_args.kwargs["observer"].keywords,
                {
                    "authorization": True,
                    "profile": "synthetic",
                    "fault": FAULTS["--kill-estimator"] if options else None,
                },
            )
        cli.reset_mock()
        invalid = [["--auth"], ["--authorization", "--check"]]
        invalid.extend(["--authorization", flag] for flag in FAULTS if flag != "--kill-estimator")
        for profile in ("movenet", "movenet-headless", "movenet-button", "movenet-timeout"):
            invalid.append(["--authorization", "--profile", profile])
        for options in invalid:
            with patch("sys.argv", base + options), patch("sys.stderr"), self.assertRaises(SystemExit):
                main()
        cli.assert_not_called()

    @patch("tests.qnx.pi5.PiAuthorization")
    def test_authorization_brackets_verified_recovery(self, probes):
        verify = probes.return_value.verify
        verify.side_effect = ["boot checks", "post-recovery checks"]
        result = self.recovery(authorization=True)
        self.assertIn("boot checks", result)
        self.assertIn("post-recovery checks", result)
        before, after = verify.call_args_list
        self.assertEqual(before.args[0].latest_pids()["pose_estimator"], 802)
        self.assertEqual(after.args[0].latest_pids()["pose_estimator"], 805)
        self.assertEqual(after.kwargs, {"after_recovery": True})

    @patch("tests.qnx.pi5.PiAuthorization")
    def test_probe_failure_prevents_fault(self, probes):
        probes.return_value.verify.side_effect = AssertionError("unexpected grant")
        with self.assertRaisesRegex(AssertionError, "unexpected grant"):
            observe(self.uart, BOOT, 702, fault=FAULTS["--kill-estimator"], profile="synthetic", authorization=True)
        self.assertFalse(any(injects_fault(call.args[0]) for call in self.uart.shell.call_args_list))

    def test_failed_identity_check_prevents_fault(self):
        self.tree = self.tree.replace("802 702", "802 703")
        for fault in FAULTS.values():
            with self.assertRaises(AssertionError):
                observe(self.uart, BOOT, 702, fault=fault, profile="synthetic")
        self.assertFalse(any(injects_fault(call.args[0]) for call in self.uart.shell.call_args_list))

    def test_ambiguous_injection_is_never_retried(self):
        def shell(command):
            if command.startswith("grep -nE 'RUN_TARGET|"):
                startup = ["POSE DIAG log info verbose 3 START pose_estimator 802", *self.health.splitlines()]
                return "".join(f"{n}:{line}\n" for n, line in enumerate(startup, 1))
            if command.startswith("grep -n ' POSE"):
                return "55:POSE DIAG log debug verbose 4 POSE 10 101 20\n"
            if injects_fault(command):
                raise TimeoutError("lost reply")
            return self.shell(command)

        self.uart.shell.side_effect = shell
        for fault in FAULTS.values():
            self.uart.reset_mock()
            with self.assertRaisesRegex(TimeoutError, "lost reply"):
                observe(self.uart, BOOT, 702, fault=fault, profile="synthetic")
            self.assertEqual(sum(injects_fault(call.args[0]) for call in self.uart.shell.call_args_list), 1)

    def budget(self, profile="synthetic", *, change=lambda step, text: text, lost=None):
        """Replay a growing log so every query can also find records from earlier recoveries."""
        self.reset_board()
        log = (self.log + self.health).splitlines()
        estimator = [line for line in log if " 802" in line]
        pids = [802, 805, 806, 807, 808]
        self.killed = []
        live = profile == "movenet-headless"

        def video(sequence, epoch=0):
            log.append(f"CAM DIAG log debug verbose 4 FRAME 10 {sequence} 0")
            if epoch:
                log.append(f"POSE DIAG log debug verbose 4 POSE 10 {sequence} {epoch}")
                if live:
                    log.append(
                        f"POSE INFR log debug verbose 11 MOVENET_FRAME_NS {epoch} 10 {sequence} 0 11 12 1 1 1 25"
                    )
            if live or not epoch:
                log.append(f"VIEW DIAG log debug verbose 4 RAW 10 {sequence} 0")
            else:
                log.append(f"VIEW DIAG log debug verbose 4 OVERLAY 10 {sequence} {epoch}")

        video(101, 20)

        def crash(command):
            pid = pids[len(self.killed)]
            self.assertIn(f"pidin -p {pid} ", command)
            self.assertIn(f"{pid} +702 +vision_estimator_t +", command)
            self.assertTrue(command.endswith(f"/pose_estimator *$' && kill -KILL {pid}"))
            self.killed.append(pid)
            step = len(self.killed)
            if step == lost:
                raise TimeoutError("lost reply")
            log.append(f"Component: pose_estimator pid: {pid} terminated while ready (unexpected), wait status: 9")
            log.append("VSM DIAG log info verbose 3 RUN_TARGET fallback_run_target recovery")
            if step == 5:
                self.tree = "".join(line for line in self.tree.splitlines(True) if "pose_estimator" not in line)
                log.append("VSM DIAG log warn verbose 1 RECOVERY_EXHAUSTED")
            video(step * 100 + 10)
            video(step * 100 + 11)
            if step < 5:
                new = pids[step]
                self.users[new] = self.users[802].replace("802 ", f"{new} ")
                self.tree = self.tree.replace(f" {pid} ", f" {new} ")
                log.append(f"VSM DIAG log info verbose 2 RECOVERY_REQUEST FullVision {step}")
                log.extend(line.replace("802", str(new)) for line in estimator)
                log.append("VSM DIAG log info verbose 3 RUN_TARGET FullVision request")
                log.append("Alive Supervision ( pose_estimator ) switched to OK.")
                video(step * 100 + 80, 20 + step)
                video(step * 100 + 81, 20 + step)

        def sleep(seconds):
            if seconds == 4:
                self.assertEqual(len(self.killed), 5)
                video(630)
                video(631)
            if seconds == 0.5:
                video(645)
                video(646)

        def shell(command):
            if injects_fault(command):
                crash(command)
                return ""
            if command.startswith("! kill -0 "):
                self.assertEqual(command, f"! kill -0 {self.killed[-1]} 2>/dev/null")
                return ""
            step = len(self.killed)
            if command.startswith(("grep ", "tail ")):
                # Model the observer's bounded grep queries without running a shell.
                match = re.fullmatch(
                    r"(?:tail -n \+(\d+) /var/score-vision/lifecycle.log \| )?"
                    r"grep (-nE|-n|-E) '([^']+)'(?: /var/score-vision/lifecycle.log)? \| (head|tail) -n (\d+)",
                    command,
                )
                self.assertIsNotNone(match, command)
                start, flags, pattern, select, count = match.groups()
                lines = change(step, "\n".join(log)).splitlines()[int(start or 1) - 1 :]
                rows = [
                    f"{n}:{line}" if "n" in flags else line
                    for n, line in enumerate(lines, 1)
                    if re.search(pattern, line)
                ]
                rows = rows[: int(count)] if select == "head" else rows[-int(count) :]
                return "\n".join(rows) + "\n"
            return change(step, self.shell(command))

        self.uart.shell.side_effect = shell
        with (
            patch("tests.qnx.pi5_budget.time.sleep", side_effect=sleep),
            patch("tests.qnx.pi5_budget.time.monotonic", side_effect=range(0, 1000, 10)),
        ):
            return observe(self.uart, BOOT, 702, fault=FAULTS["--exhaust-recovery-budget"], profile=profile)

    def test_budget_recovers_four_times_then_keeps_raw_video(self):
        for profile in ("synthetic", "movenet-headless"):
            result = self.budget(profile)
            self.assertEqual(self.killed, [802, 805, 806, 807, 808])
            self.assertEqual(result.count("Request "), 4)
            self.assertEqual(result.count("(raw, zero people)" if profile == "movenet-headless" else "(overlay)"), 4)
            self.assertIn(
                "RECOVERY_EXHAUSTED after 4 requests, raw 510 to 511, after 4s raw 630 to 646, no estimator", result
            )

    def test_budget_lost_reply_stops_further_injections(self):
        with self.assertRaisesRegex(TimeoutError, "lost reply"):
            self.budget(lost=3)
        self.assertEqual(self.killed, [802, 805, 806])

    def test_budget_stops_at_first_unverified_recovery(self):
        for step, old, new in (
            (1, "pid: 802 terminated", "pid: 803 terminated"),
            (1, "wait status: 9", "wait status: 15"),
            (2, "806 702", "806 777"),
            (2, " 806", " 802"),
            (2, " 804 702", " 809 702"),
            (2, "READY pose_estimator 806", "READY pose_estimator 805"),
            (2, "SUBSCRIBED Camera 806", "SUBSCRIBED Camera 805"),
            (2, "RECOVERY_REQUEST FullVision 2", "RECOVERY_REQUEST FullVision 1"),
            (2, "RECOVERY_REQUEST FullVision 1", "RECOVERY_REQUEST FullVision 3"),
            (2, "POSE 10 281 22", "POSE 10 281 20"),
            (2, " 22", " 20"),
            (2, "FRAME 10 211", "FRAME 11 211"),
            (2, "RAW 10 210", "RAW 10 211"),
            (3, "OVERLAY 10 381", "OVERLAY 10 380"),
            (3, "pose_estimator ) switched to OK", "pose_estimator ) switched to FAILED"),
            (4, "RUN_TARGET FullVision request", "RECOVERY_EXHAUSTED"),
        ):
            with self.subTest(step=step, old=old):
                with self.assertRaises(AssertionError):
                    self.budget(change=lambda n, text: text.replace(old, new) if n == step else text)
                self.assertEqual(len(self.killed), step)

    def test_budget_requires_stable_exhaustion_and_no_extra_attempt(self):
        marker = "VSM DIAG log warn verbose 1 RECOVERY_EXHAUSTED"
        for old, new in (
            (marker, "VSM DIAG log info verbose 3 RUN_TARGET FullVision request"),
            (marker, marker.replace("VSM", "POSE")),
            (marker, marker + "\nVSM DIAG log info verbose 2 RECOVERY_REQUEST FullVision 5"),
            (marker, marker + "\nPOSE DIAG log info verbose 3 START pose_estimator 809"),
            ("RAW 10 630 0", "OVERLAY 10 630 24"),
            ("RAW 10 631 0", "RAW 10 511 0"),
            ("RAW 10 64", "missing"),
            ("FRAME 10 630", "FRAME 11 630"),
            ("RAW 10 631 0", "RAW 10 631 0\nPOSE DIAG log debug verbose 4 POSE 10 631 25"),
            (" 803 702", " 809 702"),
            (" 801 702", " 810 702"),
            (" 804 702", " 811 702"),
            (
                " 702 2 vision_launch_manager_t",
                f" 809 702 vision_estimator_t {BIN}/pose_estimator\n 702 2 vision_launch_manager_t",
            ),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(AssertionError):
                self.budget("movenet-headless", change=lambda n, text: text.replace(old, new) if n == 5 else text)

    def test_previous_fullvision_cannot_satisfy_next_wait(self):
        def drop_second(step, text):
            if step == 2:
                prefix, marker, rest = text.rpartition("RUN_TARGET FullVision request")
                if marker:
                    return prefix + rest
            return text

        with self.assertRaisesRegex(TimeoutError, "no new RUN_TARGET"):
            self.budget(change=drop_second)
        self.assertEqual(self.killed, [802, 805])

    def recovery(
        self,
        profile="synthetic",
        *,
        fault="SIGKILL",
        role="pose_estimator",
        change=lambda text: text,
        authorization=False,
    ):
        self.reset_board()
        camera = role == "camera_provider"
        pid, kind = {
            "camera_provider": (801, "camera"),
            "pose_estimator": (802, "estimator"),
            "pose_viewer": (803, "viewer"),
            "vision_state_manager": (804, "state_manager"),
        }[role]
        fallback_member = role != "pose_estimator"
        if fault != "SIGKILL":
            for cycle, state in enumerate(
                ("switched to FAILED", "next cycle FAILED", "next cycle FAILED", "switched to EXPIRED"), 1
            ):
                self.health += (
                    f"Alive Supervision ( {role} ) {state} , due to 0 reported alive indication(s) "
                    f"(expected >= 1 ). Failed supervision cycles: {cycle} / 3\n"
                )
            self.health += f"Component: {role} pid: {pid} alive supervision failed, stopping the resource forcefully\n"
        crash = f"Component: {role} pid: {pid} terminated while ready (unexpected), wait status: 9\n"
        history = self.health + crash
        if fallback_member:
            history += (
                "Component: pose_estimator pid: 802 terminated after being stopped (expected)\n"
                f"Alive Supervision ( {role} ) switched to OK.\n"
            )
        history += """VSM DIAG log info verbose 3 RUN_TARGET fallback_run_target recovery
VSM DIAG log info verbose 2 RECOVERY_REQUEST FullVision 1
VSM DIAG log info verbose 3 RUN_TARGET FullVision request
Alive Supervision ( pose_estimator ) switched to OK.
"""
        lines = history.splitlines()
        numbers = list(range(10, 10 * len(lines) + 1, 10))
        if fallback_member and fault == "SIGSTOP":
            # Keep fallback at line 90 for all suspended fallback members.
            numbers = [10, 20, 30, 40, 50, 60, 63, 66, 69, 70, 72, 75, 80, 90, 100, 110, 120]
        history = "".join(f"{n}:{line}\n" for n, line in zip(numbers, lines, strict=True))
        if fault == "loop stall":
            history = history.replace("60:Alive", STALL + "60:Alive")
        live = profile == "movenet-headless"
        view = "RAW" if live else "OVERLAY"
        fallback = 90 if fallback_member else 70 if fault == "SIGKILL" else 120
        epoch, first_raw = (11, 1) if camera else (10, 110)
        replies = {
            "grep -n ' POSE": "55:POSE DIAG log debug verbose 4 POSE 10 101 20\n",
            "grep -n 'RUN_TARGET": f"{fallback + 20}:RUN_TARGET FullVision request\n",
            "! kill -0 802": "",
            "grep -nE 'RUN_TARGET": history,
            f"tail -n +{fallback} /var/score-vision/lifecycle.log | grep -n ' RAW ' | head -n 2": (
                f"2:VIEW DIAG log debug verbose 4 RAW {epoch} {first_raw} 0\n"
                f"3:VIEW DIAG log debug verbose 4 RAW {epoch} {first_raw + 1} 0\n"
            ),
            "grep -nE ' POSE [0-9]'": (
                f"154:POSE DIAG log debug verbose 4 POSE {epoch} 200 30\n"
                f"155:POSE DIAG log debug verbose 4 POSE {epoch} 201 30\n"
            ),
            "grep -nE ' (RAW|OVERLAY) [0-9]'": "".join(
                f"{n}:VIEW DIAG log debug verbose 4 {view} {epoch} {n + 50} {0 if live else 30}\n" for n in (156, 157)
            ),
            "grep -nE ' MOVENET": "".join(
                f"{n}:POSE INFR log debug verbose 11 MOVENET_FRAME_NS 30 {epoch} {n + 49} 0 11 12 1 1 1 25\n"
                for n in (158, 159)
            ),
        }

        if fallback_member:
            replies[f"! kill -0 {pid}"] = ""
            # Live video and inference overlap on frame 207 only.
            video_ids = f"{first_raw}|{first_raw + 1}|206|207" + ("|208" if live else "")
            pose_ids = "207|208" if live else "206|207"
            pattern = f" (FRAME {epoch} ({video_ids}) 0|POSE {epoch} ({pose_ids}) 30)( |$)"
            replies[f"grep -nE '{pattern}' /var/score-vision/lifecycle.log | head -n {8 if live else 7}"] = (
                f"88:CAM DIAG log debug verbose 4 FRAME {epoch} {first_raw} 0\n"
                f"91:CAM DIAG log debug verbose 4 FRAME {epoch} {first_raw + 1} 0\n"
                f"140:CAM DIAG log debug verbose 4 FRAME {epoch} 206 0\n"
                f"141:CAM DIAG log debug verbose 4 FRAME {epoch} 207 0\n"
                + (
                    f"142:CAM DIAG log debug verbose 4 FRAME {epoch} 208 0\n"
                    f"156:POSE DIAG log debug verbose 4 POSE {epoch} 207 30\n"
                    f"157:POSE DIAG log debug verbose 4 POSE {epoch} 208 30\n"
                    if live
                    else f"152:POSE DIAG log debug verbose 4 POSE {epoch} 206 30\n"
                    f"153:POSE DIAG log debug verbose 4 POSE {epoch} 207 30\n"
                )
            )
            replies["grep -nE ' FRAME [0-9]'"] = (
                f"160:CAM DIAG log debug verbose 4 FRAME {epoch} 211 0\n"
                f"161:CAM DIAG log debug verbose 4 FRAME {epoch} 212 0\n"
            )

        if role == "pose_viewer" and live:
            window = "VIEW DIAG log info verbose 5 SCREEN_READY display_w display_h buffer_w buffer_h 1024 600 768 432"
            replies["grep -n ' SCREEN_READY ' /var/score-vision/lifecycle.log | head -n 3"] = (
                f"40:{window}\n85:{window}\n"
            )
            for start, seq, select in ((55, 102, "tail"), (90, 110, "head"), (110, 211, "tail")):
                command = (
                    f"tail -n +{start} /var/score-vision/lifecycle.log | grep -n ' SCREEN_POST_NS ' | {select} -n 2"
                )
                replies[command] = "".join(
                    f"{i + 2}:VIEW DIAG log debug verbose 7 SCREEN_POST_NS 10 {n} 0 {n * 10} {n * 10 + 1} 0\n"
                    for i, n in enumerate((seq, seq + 1))
                )
                pattern = f" (FRAME|RAW|OVERLAY) 10 ({seq}|{seq + 1}) "
                replies[f"grep -nE '{pattern}' /var/score-vision/lifecycle.log | head -n 5"] = "".join(
                    f"{start + 2 * i}:CAM DIAG log debug verbose 4 FRAME 10 {n} 0\n"
                    f"{start + 2 * i + 1}:VIEW DIAG log debug verbose 4 RAW 10 {n} 0\n"
                    for i, n in enumerate((seq, seq + 1))
                )

        if camera:

            def capture(n):
                return (
                    f"{n}:CAM DIAG log info verbose 5 IMX708_STARTED 2 1536 864 30.000000\n"
                    f"{n + 1}:CAM DIAG log info verbose 4 IMX708_LAYOUT y_stride uv_stride uv_offset 1536 1536 1327104\n"
                )

            exit_line = 72 if fault == "SIGSTOP" else 60
            replies["grep -nE ' IMX708"] = capture(40) + f"{exit_line}:" + crash + capture(85)

        if fault != "SIGKILL":
            replies[f"kill -0 {pid}"] = ""
        if camera and fault == "SIGSTOP":
            replies["tail -n +55 /var/score-vision/lifecycle.log | grep -nE ' CAMERA_OFFLINE( |$)' | head -n 2"] = (
                "5:VIEW DIAG log info verbose 1 CAMERA_OFFLINE\n"
            )
            replies["grep -nE ' (RAW|OVERLAY) 10 ' /var/score-vision/lifecycle.log | tail -n 1"] = (
                f"58:VIEW DIAG log debug verbose 4 {view} 10 103 {0 if live else 20}\n"
            )
            replies["tail -n +59 /var/score-vision/lifecycle.log | grep -nE ' (RAW|OVERLAY) [0-9]' | head -n 1"] = (
                "34:VIEW DIAG log debug verbose 4 RAW 11 1 0\n"
            )
        elif role == "pose_viewer" and fault == "SIGSTOP":
            replies[
                "tail -n +60 /var/score-vision/lifecycle.log | grep -nE ' (RAW|OVERLAY|SCREEN_POST_NS) |terminated while ready' | head -n 1"
            ] = "13:" + crash
            replies["head -n 69 /var/score-vision/lifecycle.log | grep -n ' POSE [0-9]' | tail -n 2"] = (
                "64:POSE DIAG log debug verbose 4 POSE 10 105 20\n68:POSE DIAG log debug verbose 4 POSE 10 108 20\n"
            )
            replies["grep -nE ' FRAME 10 (105|108) 0( |$)' /var/score-vision/lifecycle.log | head -n 3"] = (
                "61:CAM DIAG log debug verbose 4 FRAME 10 105 0\n67:CAM DIAG log debug verbose 4 FRAME 10 108 0\n"
            )
        elif role == "vision_state_manager":
            prefix = "head -n 69 /var/score-vision/lifecycle.log | grep -nE"
            pattern = "(RAW|OVERLAY)" if live else "OVERLAY"
            replies[f"{prefix} ' {pattern} [0-9]' | tail -n 2"] = (
                f"65:VIEW DIAG log debug verbose 4 {view} 10 105 {0 if live else 20}\n"
                f"68:VIEW DIAG log debug verbose 4 {view} 10 108 {0 if live else 20}\n"
            )
            a = 104 if live else 105
            poses = (
                f"64:POSE DIAG log debug verbose 4 POSE 10 {a} 20\n67:POSE DIAG log debug verbose 4 POSE 10 108 20\n"
            )
            if live:
                replies[f"{prefix} ' POSE [0-9]' | tail -n 2"] = poses
            ids = "104|105|108" if live else "105|108"
            pattern = f" (FRAME 10 ({ids}) 0|POSE 10 ({a}|108) 20)( |$)"
            replies[f"grep -nE '{pattern}' /var/score-vision/lifecycle.log | head -n {6 if live else 5}"] = (
                ("61:CAM DIAG log debug verbose 4 FRAME 10 104 0\n" if live else "")
                + "62:CAM DIAG log debug verbose 4 FRAME 10 105 0\n66:CAM DIAG log debug verbose 4 FRAME 10 108 0\n"
                + poses
            )
        elif fault != "SIGKILL":
            replies["tail -n +60 "] = (
                "2:VIEW DIAG log debug verbose 4 RAW 10 105 0\n3:VIEW DIAG log debug verbose 4 RAW 10 106 0\n"
            )

        if fault == "loop stall":
            replies["grep -nE ' POSE [0-9]+ [0-9]+ 20( |$)' /var/score-vision/lifecycle.log | tail -n 1"] = (
                "57:POSE DIAG log debug verbose 4 POSE 10 103 20\n"
            )

        def replace_child(old, new):
            self.users[new] = self.users[old].replace(f"{old} ", f"{new} ")
            self.tree = self.tree.replace(f"{old} ", f"{new} ")
            records = [line for line in self.log.splitlines(True) if str(old) in line]
            return "".join(records).replace(str(old), str(new))

        def shell(command):
            if injects_fault(command):
                self.assertIn(f"pidin -p {pid}", command)
                self.assertIn(f"{pid} +702 +vision_{kind}_t", command)
                replacement = ""
                if fallback_member:
                    self.assertTrue(command.endswith(f"/{role} *$' && kill -{fault[3:]} {pid}"))
                    replacement = replace_child(pid, 806)
                elif fault == "loop stall":
                    self.assertIn("/pose_estimator *$' && (m=/var/score-vision/.fault-stall-estimator.802.20;", command)
                    self.assertIn('set -C && : >"$m" && ', command)
                    self.assertIn('rm "$m" && test ! -e "$m"', command)
                else:
                    self.assertTrue(command.endswith(f"/pose_estimator *$' && kill -{fault[3:]} 802"))
                estimator = replace_child(802, 805)
                if role == "vision_state_manager":
                    initial, activated, request, full = [line + "\n" for line in lines if line.startswith("VSM ")]
                    self.log += change(initial + crash + replacement + activated + request + estimator + full)
                else:
                    self.log += change(replacement + estimator)
                self.tree = change(self.tree)
                return ""
            if "grep rpi5_screen_t" in command:
                screen = "  708 rpi5_screen_t      sbin/screen  "
                return change(screen) if 806 in self.users else screen
            if "grep rpi5_sensor_t" in command:
                sensor = "  707 rpi5_sensor_t      usr/bin/sensor  "
                return change(sensor) if 806 in self.users else sensor
            if command.startswith("grep -nE 'RUN_TARGET"):
                self.assertIn("| ESTIMATOR_STALL ", command)
            for prefix, reply in replies.items():
                if command.startswith(prefix):
                    return change(reply)
            return self.shell(command)

        self.uart.shell.side_effect = shell
        with patch("tests.qnx.pi5_recovery.time.sleep"):
            result = observe(self.uart, BOOT, 702, fault=(role, fault), profile=profile, authorization=authorization)
        signals = [
            call.args[0].split("kill -")[-1] for call in self.uart.shell.call_args_list if "kill -" in call.args[0]
        ]
        expected = {"SIGSTOP": ["STOP 802", "0 802"], "SIGKILL": ["KILL 802"], "loop stall": ["0 802"]}[fault]
        self.assertEqual(sum(injects_fault(call.args[0]) for call in self.uart.shell.call_args_list), 1)
        if fallback_member:
            expected = [f"STOP {pid}", f"0 {pid}"] if fault == "SIGSTOP" else [f"KILL {pid}"]
            expected.append(f"0 {pid} 2>/dev/null")
        self.assertEqual(signals, [*expected, "0 802 2>/dev/null"])
        return result

    def test_crash_and_empty_scene(self):
        self.assertIn("802 -> 805", self.recovery())
        self.assertIn("raw, zero people", self.recovery("movenet-headless"))

    def test_state_manager_suspension_preserves_vision_until_expiry(self):
        for profile in ("synthetic", "movenet-headless"):
            result = self.recovery(profile, role="vision_state_manager", fault="SIGSTOP")
            self.assertIn("State Manager SIGSTOP 804 -> 806, estimator 802 -> 805", result)
            self.assertIn("viewer 105 to 108", result)
            first = 104 if profile == "movenet-headless" else 105
            self.assertIn(f"matched frames and poses {first} to 108 before Alive expiry", result)
            self.assertIn("camera epoch 10, estimator epoch 20 -> 30", result)
            self.assertIn("raw, zero people" if profile == "movenet-headless" else "(overlay)", result)

    def test_state_manager_must_be_replaced_and_restore_fullvision(self):
        for old, new in (
            ("vision_state_manager ) next cycle", "camera_provider ) next cycle"),
            ("pid: 804 alive", "pid: 806 alive"),
            ("pid: 802 terminated after", "pid: 804 terminated after"),
            ("80:Alive", "105:Alive"),
            ("806 702", "804 702"),
            ("806 702 vision_state_manager_t", "806 702 vision_estimator_t"),
            ("803 702", "807 702"),
            ("801 702", "808 702"),
            ("READY vision_state_manager 806", "READY vision_state_manager 804"),
            ("VSM DIAG log info verbose 2 RECOVERY_REQUEST", "POSE DIAG log info verbose 2 RECOVERY_REQUEST"),
            ("VSM DIAG log info verbose 3 RUN_TARGET fallback", "VIEW DIAG log info verbose 3 RUN_TARGET fallback"),
            ("RECOVERY_REQUEST FullVision 1", "RECOVERY_REQUEST FullVision 2"),
            ("SUBSCRIBED Camera 805", "SUBSCRIBED Camera 802"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.recovery(role="vision_state_manager", fault="SIGSTOP", change=lambda text: text.replace(old, new))

    def test_state_manager_must_be_ready_before_fallback_and_request_before_estimator_restart(self):
        for earlier, later in (
            ("terminated while ready", "START vision_state_manager 806"),
            ("READY vision_state_manager 806", "RUN_TARGET fallback_run_target"),
            ("RECOVERY_REQUEST FullVision", "START pose_estimator 805"),
        ):

            def swap(text):
                # Preserve the individual PID and transition histories, but
                # break their relative order in the combined snapshot.
                if "START vision_state_manager 806" not in text:
                    return text
                rows = text.splitlines(True)
                a, b = (next(i for i, line in enumerate(rows) if marker in line) for marker in (earlier, later))
                rows[a], rows[b] = rows[b], rows[a]
                return "".join(rows)

            with self.subTest(earlier=earlier), self.assertRaises(AssertionError):
                self.recovery(role="vision_state_manager", fault="SIGSTOP", change=swap)

    def test_state_manager_suspension_requires_progress_with_original_epochs(self):
        for profile in ("synthetic", "movenet-headless"):
            for old, new in (
                ("65:VIEW", "60:VIEW"),
                ("68:VIEW", "69:VIEW"),
                ("62:CAM", "60:CAM"),
                ("66:CAM", "missing"),
                ("67:POSE", "69:POSE"),
                ("POSE 10 108 20", "POSE 10 108 30"),
                ("FRAME 10 105 0", "FRAME 11 105 0"),
                ("RAW 10 108 0", "RAW 10 105 0")
                if profile == "movenet-headless"
                else ("OVERLAY 10 108 20", "RAW 10 108 0"),
            ):
                with self.subTest(profile=profile, old=old), self.assertRaises(AssertionError):
                    self.recovery(
                        profile,
                        role="vision_state_manager",
                        fault="SIGSTOP",
                        change=lambda text: text.replace(old, new),
                    )

    def test_viewer_crash_replaces_both_consumers(self):
        for profile in ("synthetic", "movenet-headless"):
            result = self.recovery(profile, role="pose_viewer")
            self.assertIn("Viewer SIGKILL 803 -> 806, estimator 802 -> 805", result)
            self.assertIn("camera epoch 10, estimator epoch 20 -> 30", result)
            self.assertIn("matched video and pose publications", result)
            if profile == "movenet-headless":
                self.assertIn("window reopened on Screen PID 708", result)
                self.assertIn("fallback posts 110 to 111, FullVision posts 211 to 212", result)
                self.assertIn("raw, zero people", result)
            else:
                self.assertIn("viewer 206 to 207 (overlay)", result)

    def test_viewer_suspension_preserves_producer_progress_until_expiry(self):
        for profile in ("synthetic", "movenet-headless"):
            result = self.recovery(profile, role="pose_viewer", fault="SIGSTOP")
            self.assertIn("Viewer SIGSTOP 803 -> 806, estimator 802 -> 805", result)
            self.assertIn("viewer output paused, matched frames and poses 105 to 108 before Alive expiry", result)
            self.assertIn("camera epoch 10, estimator epoch 20 -> 30", result)
            if profile == "movenet-headless":
                self.assertIn("window reopened on Screen PID 708", result)
                self.assertIn("raw, zero people", result)
            else:
                self.assertIn("viewer 206 to 207 (overlay)", result)

    def test_viewer_suspension_requires_output_gap_and_matching_producers(self):
        for old, new in (
            ("pose_viewer ) next cycle", "camera_provider ) next cycle"),
            ("pid: 803 alive", "pid: 806 alive"),
            ("4 / 3", "3 / 3"),
            ("13:Component", "missing"),
            ("13:Component", "12:Component"),
            ("13:Component: pose_viewer pid: 803 terminated while ready", "13:unrelated"),
            ("13:Component", "5:VIEW DIAG log debug verbose 4 RAW 10 105 0"),
            ("13:Component", "7:VIEW DIAG log debug verbose 4 OVERLAY 10 105 20"),
            ("13:Component", "8:VIEW DIAG log debug verbose 7 SCREEN_POST_NS 10 105 0 1050 1051 0"),
            ("64:POSE", "60:POSE"),
            ("68:POSE", "69:POSE"),
            ("POSE 10 105 20", "POSE 11 105 20"),
            ("POSE 10 105 20", "POSE 10 105 30"),
            ("POSE 10 108 20", "POSE 10 105 20"),
            ("61:CAM", "60:CAM"),
            ("67:CAM", "69:CAM"),
            ("67:CAM", "missing"),
            ("FRAME 10 108 0", "FRAME 10 107 0"),
            ("FRAME 10 105 0", "FRAME 11 105 0"),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(AssertionError):
                self.recovery(
                    "movenet-headless", role="pose_viewer", fault="SIGSTOP", change=lambda text: text.replace(old, new)
                )

    def test_viewer_requires_replacement_subscriptions_and_original_camera(self):
        for old, new in (
            ("pose_viewer pid: 803", "camera_provider pid: 801"),
            ("pid: 802 terminated after", "pid: 803 terminated after"),
            ("80:Alive", "105:Alive"),
            ("801 702", "807 702"),
            ("806 702", "803 702"),
            ("READY pose_viewer 806", "READY pose_viewer 803"),
            ("SUBSCRIBED Camera 806", "SUBSCRIBED Camera 803"),
            ("SUBSCRIBED Pose 806", "SUBSCRIBED Camera 806"),
            ("SUBSCRIBED Pose 806", "SUBSCRIBED Pose 806\nVIEW DIAG log info verbose 3 SUBSCRIBED Pose 806"),
            ("RAW 10 110", "RAW 11 110"),
            ("FRAME 10 110", "FRAME 10 109"),
            ("POSE 10 207", "POSE 10 208"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.recovery(role="pose_viewer", change=lambda text: text.replace(old, new))

    def test_no_live_viewer_fault_without_initial_screen_progress(self):
        for fault in ("SIGKILL", "SIGSTOP"):
            with self.subTest(fault=fault), self.assertRaises(AssertionError):
                self.recovery(
                    "movenet-headless",
                    role="pose_viewer",
                    fault=fault,
                    change=lambda text: text.replace("103 0 1030", "102 0 1030"),
                )
            self.assertFalse(any(injects_fault(call.args[0]) for call in self.uart.shell.call_args_list))

    def test_viewer_requires_screen_window_and_fresh_posts(self):
        for old, new in (
            ("708 rpi5_screen_t", "709 rpi5_screen_t"),
            ("sbin/screen", "sbin/other"),
            ("85:VIEW", "missing"),
            ("85:VIEW", "59:VIEW"),
            ("85:VIEW", "101:VIEW"),
            ("85:VIEW", "85:CAM"),
            ("768 432", "640 480"),
            ("SCREEN_POST_NS 10 110 0", "SCREEN_POST_NS 10 110 20"),
            (
                "3:VIEW DIAG log debug verbose 7 SCREEN_POST_NS 10 111",
                "11:VIEW DIAG log debug verbose 7 SCREEN_POST_NS 10 111",
            ),
            ("SCREEN_POST_NS 10 211", "SCREEN_POST_NS 11 211"),
            ("SCREEN_POST_NS 10 211", "SCREEN_POST_NS 10 111"),
            ("212 0 2120 2121 0", "212 20 2120 2121 2000"),
            ("212 0 2120 2121 0", "212 0 2120 2121 2000"),
            ("212 0 2120 2121 0", "212 0 2120 2110 0"),
            ("SCREEN_POST_NS 10 212", "missing"),
            ("FRAME 10 212", "FRAME 10 213"),
            ("RAW 10 211", "RAW 11 211"),
            ("RAW 10 212", "OVERLAY 10 212 20"),
            ("212 0 2120 2121 0", "212 30 2120 2121 2000"),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(AssertionError):
                self.recovery("movenet-headless", role="pose_viewer", change=lambda text: text.replace(old, new))

    def test_viewer_screen_can_drop_an_expired_pose(self):
        def overlay(text):
            return (
                text.replace("RAW 10 211 0", "OVERLAY 10 211 30")
                .replace("RAW 10 212 0", "OVERLAY 10 212 30")
                .replace("212 0 2120 2121 0", "212 30 2120 2121 2000")
            )

        self.assertIn(
            "FullVision posts 211 to 212", self.recovery("movenet-headless", role="pose_viewer", change=overlay)
        )

    def test_camera_crash_replaces_both_producers(self):
        self.assertIn("Camera SIGKILL 801 -> 806, estimator 802 -> 805", self.recovery(role="camera_provider"))
        result = self.recovery("movenet-headless", role="camera_provider")
        self.assertIn("IMX708 reopened", result)
        self.assertIn("matched video and pose publications", result)
        self.assertIn("camera epoch 10 -> 11", result)
        self.assertIn("raw, zero people", result)

    def test_camera_suspension_and_empty_scene(self):
        for profile in ("synthetic", "movenet-headless"):
            result = self.recovery(profile, role="camera_provider", fault="SIGSTOP")
            self.assertIn("Camera SIGSTOP 801 -> 806, estimator 802 -> 805", result)
            self.assertIn("CAMERA_OFFLINE after frame 103 before Alive expiry, resumed on frame 1", result)
            self.assertIn("matched video and pose publications", result)
            if profile == "movenet-headless":
                self.assertIn("IMX708 reopened", result)
                self.assertIn("raw, zero people", result)

    def test_camera_suspension_requires_viewer_outage_and_camera_expiry(self):
        marker = "5:VIEW DIAG log info verbose 1 CAMERA_OFFLINE\n"
        for old, new in (
            (marker, ""),
            (marker, marker * 2),
            ("5:VIEW", "5:CAM"),
            ("5:VIEW", "1:VIEW"),
            ("5:VIEW", "15:VIEW"),
            ("58:VIEW", "61:VIEW"),
            ("OVERLAY 10 103 20", "OVERLAY 10 103 30"),
            ("34:VIEW", "12:VIEW"),
            ("34:VIEW", "42:VIEW"),
            ("34:VIEW", "missing"),
            ("34:VIEW DIAG log debug verbose 4 RAW 11", "34:VIEW DIAG log debug verbose 4 RAW 10"),
            ("camera_provider ) next cycle", "pose_estimator ) next cycle"),
            ("pid: 801 alive", "pid: 806 alive"),
            ("4 / 3", "3 / 3"),
            ("stopped (expected)", "stopped (unexpected)"),
        ):
            with self.subTest(old=old, new=new), self.assertRaises(AssertionError):
                self.recovery(role="camera_provider", fault="SIGSTOP", change=lambda text: text.replace(old, new))

    def test_camera_recovery_requires_matching_publications(self):
        for profile in ("synthetic", "movenet-headless"):
            for old, new in (
                ("88:CAM", "59:CAM"),
                ("91:CAM", "101:CAM"),
                ("140:CAM", "109:CAM"),
                ("FRAME 11 206 ", "FRAME 11 207 "),
                ("FRAME 11 207 ", "DROP 11 207 "),
                ("FRAME 11 2 ", "FRAME 10 2 "),
                ("141:CAM", "141:VIEW"),
                ("POSE 11 207 30", "POSE 11 207 20"),
                ("141:CAM", "141:CAM DIAG log debug verbose 4 FRAME 11 207 0\n142:CAM"),
                ("POSE 11 208" if profile == "movenet-headless" else "POSE 11 206", "POSE 11 205"),
            ):
                with self.subTest(profile=profile, old=old), self.assertRaises(AssertionError):
                    self.recovery(profile, role="camera_provider", change=lambda text: text.replace(old, new))

    def test_camera_crash_rejects_missing_or_stale_recovery(self):
        for old, new in (
            ("camera_provider pid: 801", "pose_estimator pid: 802"),
            ("pid: 802 terminated after", "pid: 805 terminated after"),
            ("stopped (expected)", "stopped (unexpected)"),
            ("80:Alive", "105:Alive"),
            ("RAW 11 1 ", "RAW 10 1 "),
            (" 11 ", " 10 "),
            ("FRAME 11 211", "FRAME 10 211"),
            ("FRAME 11 212", "FRAME 11 211"),
            ("MOVENET_FRAME_NS 30 11", "MOVENET_FRAME_NS 30 10"),
            ("707 rpi5_sensor_t", "708 rpi5_sensor_t"),
            ("usr/bin/sensor", "usr/bin/other"),
            ("85:CAM", "58:CAM"),
            ("85:CAM", "52:CAM"),
            ("86:CAM", "116:CAM"),
            ("IMX708_STARTED 2 1536", "IMX708_STARTED 2 640"),
            ("IMX708_LAYOUT", "missing"),
            ("806 702", "801 702"),
            ("READY camera_provider 806", "READY camera_provider 801"),
            ("SUBSCRIBED Camera 805", "SUBSCRIBED Camera 803"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.recovery("movenet-headless", role="camera_provider", change=lambda text: text.replace(old, new))

    def test_invalid_fault_target_never_injects(self):
        for role, fault in (
            ("camera_provider", "SIGCONT"),
            ("pose_viewer", "SIGCONT"),
            ("pose_viewer", "loop stall"),
            ("vision_state_manager", "SIGKILL"),
            ("camera_provider", "loop stall"),
        ):
            with self.assertRaises(ValueError):
                observe(self.uart, BOOT, 702, fault=(role, fault), profile="synthetic")
        self.assertFalse(any(injects_fault(call.args[0]) for call in self.uart.shell.call_args_list))

    def test_suspension_and_empty_scene(self):
        self.assertIn("SIGSTOP 802 -> 805, raw 105 to 106 before Alive expiry", self.recovery(fault="SIGSTOP"))
        self.assertIn("raw, zero people", self.recovery("movenet-headless", fault="SIGSTOP"))

    def test_loop_stall_and_empty_scene(self):
        self.assertIn("loop stall 802 -> 805, stalled before inference on frame 104", self.recovery(fault="loop stall"))
        self.assertIn("raw, zero people", self.recovery("movenet-headless", fault="loop stall"))

    def test_requires_instance_specific_stall_and_no_later_poses(self):
        for old, new in (
            (STALL, ""),
            (STALL, STALL.replace("58:", "57:") + STALL),
            ("58:POSE", "58:VIEW"),
            ("58:POSE", "54:POSE"),
            ("ESTIMATOR_STALL 802", "ESTIMATOR_STALL 805"),
            ("802 10 104", "802 11 104"),
            ("802 10 104", "802 10 103"),
            ("802 10 104", "802 10 105"),
            ("104 123456", "104 0"),
            ("57:POSE", "59:POSE"),
            ("57:POSE", "missing"),
            ("POSE 10 103 20", "POSE 10 103 30"),
        ):
            with self.subTest(old=old), self.assertRaises(AssertionError):
                self.recovery(fault="loop stall", change=lambda text: text.replace(old, new))
        for fault in ("SIGKILL", "SIGSTOP"):
            with self.subTest(fault=fault), self.assertRaises(AssertionError):
                self.recovery(fault=fault, change=lambda text: text.replace("60:", STALL + "60:"))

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


class AuthorizationTest(unittest.TestCase):
    def setUp(self):
        self.uart = Mock()
        self.target = ProbeTarget(self.uart)

    def test_require_one_framed_response_and_real_exit_status(self):
        reply = "# echo PROBE_CREDENTIALS 1 1 0\nAUTH_BEGIN\nreason\n\nAUTH_END 3\nTRIAL_DONE_0\n"
        self.uart.shell.return_value = reply
        self.assertEqual(self.target.command_result("probe"), (3, "reason\n", ""))
        for bad in (reply + reply, reply.replace("AUTH_BEGIN", ""), reply.replace("3\n", "bad\n")):
            self.uart.shell.return_value = bad
            with self.assertRaises(AssertionError):
                self.target.command_result("probe")

    def test_json_staging_checks_contents_and_limits_serial_lines(self):
        text = json.dumps({"name": "a'b" * 250})
        with patch.object(self.target, "read", return_value=b"{}"), self.assertRaises(AssertionError):
            self.target.write(PROBE_DIR / "Camera.json", text)
        self.assertEqual(self.uart.shell.call_count, 3)
        for request in self.uart.shell.call_args_list:
            self.assertLess(len(request.args[0]), 1024)

    def probes(self):
        identities = json.loads(Path("deploy/lifecycle/identities.json").read_text())
        with patch.object(ProbeTarget, "write"):
            return PiAuthorization(self.uart, identities)

    def test_post_recovery_subset_and_continued_output(self):
        def overlay(seq, epoch=30):
            return "".join(f"{n}:VIEW DIAG log debug verbose 4 OVERLAY 10 {n} {epoch}\n" for n in (seq - 1, seq))

        probes = self.probes()
        checks = Mock()
        scenario = Mock(log=Path("/var/score-vision/lifecycle.log"))
        for name in ("security_policy", "logging_endpoints", "filesystem", "consumer", "control", "provider"):
            setattr(probes, name, getattr(checks, name))
        self.uart.shell.side_effect = [overlay(10), overlay(55), overlay(80, 31), overlay(99, 31)]
        probes.verify(scenario, 702)
        probes.verify(scenario, 702, after_recovery=True)
        self.assertEqual(
            checks.mock_calls,
            [
                call.security_policy("boot"),
                call.logging_endpoints(),
                call.filesystem(scenario, 702),
                call.consumer(),
                call.control(),
                call.provider(),
                call.security_policy("after-recovery"),
                call.consumer(),
                call.control(),
            ],
        )
        for end in (overlay(10), overlay(11, 31), overlay(20).replace("OVERLAY", "RAW"), ""):
            self.uart.shell.side_effect = [overlay(10), end]
            with self.assertRaises(AssertionError):
                probes.verify(scenario, 702)

    def test_deny_requires_right_identity_status_and_specific_reason(self):
        probes = self.probes()
        output = (
            "PROBE_CREDENTIALS 21002 21002 0\nPROBE_SECURITY_TYPE vision_estimator_t\n"
            "DISCOVERED Status\nCould not open Shared Memory object: Permission denied\nPROXY_REJECTED Status\n"
        )

        def receive():
            probes.run(
                "pose_estimator",
                "receive",
                ETC / "pose_viewer.json",
                "Status",
                status=3,
                evidence=("DISCOVERED Status", CANNOT_OPEN_SHM, "PROXY_REJECTED Status"),
            )

        self.uart.shell.return_value = f"\nAUTH_BEGIN\n{output}\nAUTH_END 3\n"
        receive()
        self.assertIn(f"on -T vision_estimator_t -u 21002:21002 {PROBE}", self.uart.shell.call_args.args[0])
        for old, new in (
            ("21002", "21001"),
            ("estimator_t", "viewer_t"),
            ("AUTH_END 3", "AUTH_END 0"),
            ("Permission denied", "not found"),
            ("DISCOVERED", "missing"),
            ("PROXY_REJECTED", "other"),
        ):
            self.uart.shell.return_value = f"\nAUTH_BEGIN\n{output}\nAUTH_END 3\n".replace(old, new)
            with self.assertRaises(AssertionError):
                receive()

    def test_server_cleanup_checks_type_path_and_pid_on_client_failure(self):
        probes = self.probes()
        argv, credentials = probes.command(
            "camera_provider", "channel-server", "-", security_type="vision_development_t"
        )
        ready = re.compile(r"^PROBE_CHANNEL (\d+) (\d+)$", re.M)
        log = PROBE_DIR / "channel-server-boot.log"
        output = "\n".join((*credentials, "PROBE_CHANNEL 805 1", ""))
        with (
            patch.object(ProbeTarget, "read", return_value=output.encode()),
            self.assertRaisesRegex(ValueError, "client"),
        ):
            with probes.running_probe(argv, credentials, log, ready):
                raise ValueError("client")
        stop = self.uart.shell.call_args.args[0]
        self.assertIn("805 +vision_development_t +/?opt/score-vision/tests/authorization_probe", stop)
        self.assertIn("&& kill -TERM 805", stop)
        self.assertIn(f'test "$(cat {log}.exit)" = 0', stop)
        for bad in (output.replace("805", "1"), output + output, output.replace("21001", "21002")):
            self.uart.reset_mock()
            with patch.object(ProbeTarget, "read", return_value=bad.encode()), self.assertRaises(AssertionError):
                with probes.running_probe(argv, credentials, log, ready):
                    raise RuntimeError("unverified server")
            self.assertFalse(any("kill -" in call.args[0] for call in self.uart.shell.call_args_list))


if __name__ == "__main__":
    unittest.main()
