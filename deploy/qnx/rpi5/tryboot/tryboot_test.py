# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Host tests for the scratch-card workflow. Never contact hardware."""

from contextlib import chdir
import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, call, mock_open, patch

from deploy.qnx.rpi5.tryboot import console, install, movenet, run

CARD = "1234abcd"
BOOT = """TRYBOOT_A_B_MODE
Trying partition: 3
Read ifs-rpi5.bin bytes 12345 hnd 0x46
VISION_BOOT immutable security policy active (id=123)
VISION_BOOT launch_manager pid=702
VISION_BOOT starting serial shell"""
HEALTH = """VSM DIAG log info verbose 3 RUN_TARGET FullVision initial
Alive Supervision ( camera_provider ) switched to OK.
Alive Supervision ( pose_estimator ) switched to OK.
Alive Supervision ( pose_viewer ) switched to OK.
Alive Supervision ( vision_state_manager ) switched to OK.
"""
SAMPLE = "VIEW DIAG log debug verbose 4 OVERLAY 123 {} 789\n"


class InstallerTest(unittest.TestCase):
    def setUp(self):
        self.devices = [
            dict(path=f"/dev/mmcblk0p{n}", partuuid=f"{CARD}-0{n}", fstype=fs, label=label, mountpoints=[mount])
            for n, (fs, label, mount) in enumerate(
                [("vfat", "bootfs", "/boot/firmware"), ("ext4", "rootfs", "/"), ("vfat", "QNXTRIAL", None)], 1
            )
        ]

    def test_only_the_expected_unused_slot(self):
        install.check_layout(self.devices, CARD)
        self.devices[-1]["mountpoints"] = []
        install.check_layout(self.devices, CARD)
        for key, wrong in [
            ("partuuid", "deadbeef-03"),
            ("label", "bootfs"),
            ("fstype", "ext4"),
            ("mountpoints", ["/mnt"]),
        ]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                install.check_layout(self.devices[:2] + [dict(self.devices[2], **{key: wrong})], CARD)
        with self.assertRaises(ValueError):
            install.check_layout(self.devices[1:], CARD)
        with self.assertRaises(ValueError):
            install.check_layout(self.devices, "bad")

    def test_fixed_files_and_readback(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / install.IMAGE
            image.write_bytes(b"old")
            manifest = root / "SHA256SUMS"
            manifest.write_bytes(b"old checksums")
            (root / "overlays").mkdir()
            config = root / "config.txt"
            config.write_bytes(b"boot settings")
            fixed = {"config.txt": install.digest(config)}
            with patch.object(install, "FIXED", fixed):
                install.check_assets(root)
                with self.assertRaises(ValueError):
                    install.replace_image(root, io.BytesIO(b"wrong"), "0" * 64)
                self.assertEqual(image.read_bytes(), b"old")
                self.assertEqual(manifest.read_bytes(), b"old checksums")
                sha = install.digest(config)
                install.replace_image(root, io.BytesIO(config.read_bytes()), sha)
                self.assertEqual(install.digest(image), sha)
                self.assertIn(f"{sha}  {install.IMAGE}\n", manifest.read_text())
                install.check_assets(root)
                config.write_bytes(b"changed")
                with self.assertRaises(ValueError):
                    install.check_assets(root)
                (root / "unexpected").touch()
                with self.assertRaisesRegex(ValueError, "contents"):
                    install.check_assets(root)

    def test_failed_unmount_cannot_erase_slot(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / install.IMAGE).write_bytes(b"keep")
            with (
                patch.object(install.tempfile, "mkdtemp", return_value=tmp),
                patch.object(Path, "is_mount", return_value=True),
            ):
                with self.assertRaisesRegex(OSError, "busy"), install.mountpoint():
                    raise OSError("busy")
            self.assertEqual((root / install.IMAGE).read_bytes(), b"keep")

    @patch.object(install, "mounted")
    def test_bad_path_rejected_before_mount(self, mount):
        for path in ["/tmp/a", "/dev/shm/vision-../../etc/passwd"]:
            with self.assertRaises(ValueError):
                install.install(CARD, "id", path, "0" * 64)
        mount.assert_not_called()


STARTUP = """IMX708_STARTED 2 1536 864 30.000000
IMX708_LAYOUT y_stride uv_stride uv_offset 1536 1536 1327104
MOVENET_LOAD_NS 74 192 1 800
MOVENET_FIRST_NS 789 1 2 3
"""
DISPLAY = "SCREEN_READY display_w display_h buffer_w buffer_h 1920 1080 768 432\n"


def live_sample(n, screen=False):
    sample = (
        f"CAM DIAG log debug verbose 4 FRAME 123 {n} 0\n"
        f"POSE INFR log debug verbose 11 MOVENET_FRAME_NS 789 123 {n} 0 {n}00 {n}01 1 2 3 {n}08\n"
        f"VIEW DIAG log debug verbose 4 RAW 123 {n} 0\n"
    )
    if screen:
        sample += f"VIEW DIAG log debug verbose 7 SCREEN_POST_NS 123 {n} 0 {n}00 {n}09 0\n"
    return sample


class MoveNetTest(unittest.TestCase):
    def test_require_physical_connector_independent_of_screen(self):
        board = run.Board(Mock())
        board.ssh = Mock(return_value=Mock(returncode=0, stdout=b"disconnected\nconnected\n"))
        board.require_hdmi()
        for status in (b"disconnected\ndisconnected\n", b"unknown\n", b""):
            board.ssh.return_value.stdout = status
            with self.assertRaisesRegex(ValueError, "HDMI"):
                board.require_hdmi()

    @patch.object(run.subprocess, "run")
    def test_build_profiles(self, invoke):
        for profile in ("movenet", "movenet-headless"):
            self.assertEqual(run.build(None, profile).name, "ifs-rpi5-multimedia.bin")
            self.assertEqual(invoke.call_args.args[0][-1], "//deploy/qnx/rpi5:multimedia_image")
        for profile in ("movenet-button", "movenet-timeout"):
            self.assertEqual(run.build(None, profile).name, "ifs-rpi5-multimedia-return.bin")
            self.assertEqual(invoke.call_args.args[0][-1], "//deploy/qnx/rpi5:multimedia_return_image")
        self.assertEqual(run.build(None, "synthetic").name, "ifs-rpi5.bin")
        self.assertEqual(invoke.call_args.args[0][-1], "//deploy/qnx/rpi5:image")
        self.assertEqual(run.build(None, "synthetic", authorization=True).name, "ifs-rpi5-authorization.bin")
        self.assertEqual(invoke.call_args.args[0][-1], "//deploy/qnx/rpi5:authorization_image")
        with self.assertRaises(ValueError):
            run.build(None, "movenet-headless", authorization=True)

    @patch.object(run.subprocess, "run")
    def test_only_sovd_selects_ferrocene(self, invoke):
        run.build(None, "movenet-headless")
        self.assertIn("--config=qnx-aarch64", invoke.call_args.args[0])
        self.assertEqual(run.build(None, "movenet-headless", sovd=True).name, "ifs-rpi5-multimedia-sovd.bin")
        self.assertIn("--config=sovd-qnx-aarch64", invoke.call_args.args[0])
        self.assertEqual(invoke.call_args.args[0][-1], "//deploy/qnx/rpi5:multimedia_sovd_image")
        with self.assertRaises(ValueError):
            run.build(None, "synthetic", sovd=True)

    def test_headless_allows_empty_scene_but_display_requires_posts(self):
        samples = [live_sample(1), live_sample(2)]
        self.assertIn("MoveNet 1 to 2", movenet.check(STARTUP, samples, True))
        for report in (STARTUP, STARTUP + DISPLAY):
            with self.assertRaisesRegex(ValueError, "Screen"):
                movenet.check(report, samples, False)
        posts = [live_sample(n, True).replace(f"RAW 123 {n} 0", f"OVERLAY 123 {n} 789") for n in (1, 2)]
        self.assertIn("1920x1080", movenet.check(STARTUP + DISPLAY, posts, False))
        self.assertIn("HDMI unverified", movenet.check(STARTUP + DISPLAY, posts, True))
        posts[1] = posts[1].replace("POST_NS 123 2", "POST_NS 123 1")
        with self.assertRaisesRegex(ValueError, "stalled"):
            movenet.check(STARTUP + DISPLAY, posts, False)

    def test_rejects_stalls_wrong_epochs_and_unpublished_frames(self):
        for old, new in [
            ("FRAME 123 2", "FRAME 123 1"),
            ("789 123 2", "789 123 1"),
            ("RAW 123 2", "RAW 123 1"),
            ("RAW 123 2 0", "OVERLAY 123 2 888"),
            ("123", "124"),
            ("789", "790"),
            ("208", "0"),
            ("201", "209"),
        ]:
            with self.subTest(field=old), self.assertRaises(ValueError):
                movenet.check(STARTUP, [live_sample(1), live_sample(2).replace(old, new)], True)
        for tag in ("IMX708_STARTED", "IMX708_LAYOUT", "192 1", "MOVENET_FIRST_NS"):
            with self.subTest(tag=tag), self.assertRaises(ValueError):
                movenet.check(STARTUP.replace(tag, "bad"), [live_sample(1), live_sample(2)], True)

    def test_service_order_and_endpoints(self):
        uart = Mock()
        rows = {
            "22": "rpi5_pci_t sbin/pci-server",
            "14": "rpi5_drm_t sbin/drm-rpi5",
            "13": "rpi5_screen_t sbin/screen",
            "12": "rpi5_i2c6_run_t sbin/i2c-dwc-rpi5",
            "11": "rpi5_i2c4_run_t sbin/i2c-dwc-rpi5",
            "10": "rpi5_sensor_t usr/bin/sensor",
        }

        def shell(cmd, *_):
            if cmd.startswith("pidin"):
                return "".join(f"  {pid} {row}\n" for pid, row in rows.items())
            if cmd.startswith("kill"):
                del rows[cmd.split()[2]]
            return ""

        uart.shell.side_effect = shell
        movenet.stop(uart)
        commands = [call.args[0] for call in uart.shell.call_args_list]
        self.assertEqual([cmd.split()[2] for cmd in commands if cmd.startswith("kill")], ["10", "11", "12", "13", "14"])
        for path in ("sensor", "i2c4", "i2c6", "screen/command", "dri/card0", "dri/card1"):
            self.assertIn(f"test ! -e /dev/{path}", commands[-1])

    def test_ambiguous_or_unexpected_service_never_signalled(self):
        for output in (
            "",
            "1 rpi5_sensor_t /other",
            "1 rpi5_sensor_t /usr/bin/sensor\n2 rpi5_sensor_t /usr/bin/sensor",
        ):
            uart = Mock()
            uart.shell.return_value = output
            with self.assertRaises(RuntimeError):
                movenet.stop(uart)
            self.assertEqual(uart.shell.call_count, 1)

    @patch.object(console.time, "sleep")
    def test_trial_stops_manager_then_services_before_reboot(self, _sleep):
        for failed in (False, True):
            uart = Mock()
            uart.wait.side_effect = [BOOT, "Trying partition: 1\nBooting Linux"]
            uart.shell.side_effect = ["", live_sample(1), live_sample(2), STARTUP, HEALTH, ""]

            def stop(board):
                self.assertIn("launch_manager.exit", board.shell.call_args.args[0])
                self.assertEqual(board.wait.call_count, 1)
                if failed:
                    raise RuntimeError("service still running")

            with patch.object(movenet, "stop", side_effect=stop) as shutdown:
                if failed:
                    with self.assertRaisesRegex(RuntimeError, "service still running"):
                        console.trial(uart, 12345, "movenet-headless")
                    self.assertEqual(uart.wait.call_count, 1)
                else:
                    self.assertIn("MoveNet", console.trial(uart, 12345, "movenet-headless"))
                    uart.wait.assert_called_with("Booting Linux", 90, "shutdown -S reboot")
                shutdown.assert_called_once_with(uart)


class LocalReturnTest(unittest.TestCase):
    READY = "TRIAL_RETURN armed gpio20=input timeout_s=120\n"
    RETURN = """TRIAL_RETURN trigger=button elapsed_ms=41128
TRIAL_RETURN manager=702 status=0
TRIAL_RETURN stopped rpi5_sensor_t
TRIAL_RETURN stopped rpi5_i2c4_run_t
TRIAL_RETURN stopped rpi5_i2c6_run_t
TRIAL_RETURN stopped rpi5_screen_t
TRIAL_RETURN stopped rpi5_drm_t
TRIAL_RETURN endpoints clear, rebooting
MSIX RP1 server exiting
RPi: BOOTSYS
Trying partition: 1
Booting Linux
"""

    @patch.object(console.time, "sleep")
    def test_return_is_local_and_trigger_specific(self, _sleep):
        for trigger, elapsed in (("button", "41128"), ("timeout", "120005")):
            uart = Mock()
            uart.wait.side_effect = [BOOT, self.RETURN.replace("button", trigger).replace("41128", elapsed)]
            uart.shell.side_effect = ["", live_sample(1), live_sample(2), STARTUP, HEALTH, self.READY]
            result = console.trial(uart, 12345, "movenet-" + trigger)
            self.assertIn(f"Local {trigger} after {elapsed} ms", result)
            self.assertEqual(uart.shell.call_args.args, ("cat /var/score-vision/trial-return.ready",))
            self.assertEqual(len(uart.wait.call_args.args), 2)  # No host reboot command.
            uart.wait_for_quiet.assert_called_once_with()

    def test_timeout_cannot_pass_as_press_or_vice_versa(self):
        with self.assertRaises(ValueError):
            console.verify_return(self.READY + self.RETURN, "702", "timeout")
        with self.assertRaises(ValueError):
            console.verify_return(self.READY + self.RETURN.replace("button", "timeout"), "702", "timeout")
        with self.assertRaises(ValueError):
            console.verify_return(self.READY + self.RETURN.replace("41128", "120000"), "702", "button")

    def test_require_complete_ordered_shutdown_and_firmware_evidence(self):
        text = self.READY + self.RETURN
        for marker in text.splitlines():
            with self.subTest(marker=marker), self.assertRaises(ValueError):
                console.verify_return(text.replace(marker, ""), "702", "button")
        for invalid in (
            text.replace("i2c4", "swap").replace("i2c6", "i2c4").replace("swap", "i2c6"),
            text.replace("manager=702", "manager=7020"),
            text.replace("status=0", "status=1"),
            text.replace("RPi: BOOTSYS", "RPi: BOOTSYS\nRPi: BOOTSYS"),
            text.replace("MSIX", "TRIAL_RETURN failed\nMSIX"),
            text + self.RETURN,
        ):
            with self.assertRaises(ValueError):
                console.verify_return(invalid, "702", "button")

    @patch.object(console.time, "sleep")
    def test_failed_health_never_starts_a_second_teardown(self, _sleep):
        uart = Mock()
        uart.wait.return_value = BOOT
        uart.shell.side_effect = ["", live_sample(1), live_sample(2), STARTUP, ""]
        with self.assertRaisesRegex(ValueError, "FullVision"):
            console.trial(uart, 12345, "movenet-timeout")
        self.assertEqual(uart.shell.call_count, 5)
        uart.wait.assert_called_once_with("VISION_BOOT starting serial shell", 90)


class ChallengeTest(unittest.TestCase):
    def setUp(self):
        self.boot = self.enterContext(patch.object(install, "preflight", return_value="boot"))
        self.command = self.enterContext(
            patch.object(Path, "read_text", return_value="console=ttyAMA10,115200 console=tty1")
        )
        self.query = self.enterContext(patch.object(install.subprocess, "check_output"))
        self.change = self.enterContext(patch.object(install.subprocess, "run"))
        self.uart = self.enterContext(patch("builtins.open", mock_open()))

    def test_normal_speed_is_read_only_until_challenge(self):
        self.query.return_value = b"115200\n"
        install.challenge(CARD, "boot", "a" * 32)
        self.boot.assert_called_once_with(CARD)
        self.change.assert_not_called()
        self.uart.assert_called_once_with("/dev/ttyAMA10", "w")
        self.uart().write.assert_any_call("a" * 32)

    def test_restore_only_known_getty_fallbacks_and_verify_speed(self):
        for rate in (b"57600", b"38400", b"9600"):
            self.query.side_effect = [rate, b"agetty\n", b"115200\n"]
            install.challenge(CARD, "boot", "a" * 32)
            self.change.assert_called_with(["stty", "-F", "/dev/ttyAMA10", "115200"], check=True)
            self.query.assert_called_with(["stty", "-F", "/dev/ttyAMA10", "speed"])
        self.assertEqual(self.uart.call_count, 3)

    def test_no_speed_change_or_challenge_on_unexpected_console(self):
        for output in ([b"19200"], [b"57600", b"login\n"], [b"38400", b"agetty\nsh\n"]):
            self.query.side_effect = output
            with self.assertRaisesRegex(ValueError, "cannot safely restore"):
                install.challenge(CARD, "boot", "a" * 32)
        self.command.return_value = "console=ttyAMA10,1152000"
        self.query.side_effect = [b"57600"]
        with self.assertRaisesRegex(ValueError, "cannot safely restore"):
            install.challenge(CARD, "boot", "a" * 32)
        with self.assertRaisesRegex(ValueError, "restarted"):
            install.challenge(CARD, "old", "a" * 32)
        with self.assertRaisesRegex(ValueError, "invalid UART"):
            install.challenge(CARD, "boot", "bad\n")
        self.change.assert_not_called()
        self.uart.assert_not_called()

    def test_failed_readback_prevents_challenge(self):
        self.query.side_effect = [b"57600", b"agetty", b"38400"]
        with self.assertRaisesRegex(ValueError, "did not settle"):
            install.challenge(CARD, "boot", "a" * 32)
        self.uart.assert_not_called()

    def test_pair_requires_the_same_token_after_successful_ssh(self):
        board = run.Board(Mock(card=CARD))
        uart = Mock()
        board.ssh = Mock(return_value=Mock(returncode=1, stderr=b"unexpected console"))
        with self.assertRaisesRegex(RuntimeError, "unexpected console"):
            board.pair(uart, "boot")
        uart.wait.assert_not_called()
        board.ssh.return_value = Mock(returncode=0, stdout=b"")
        board.pair(uart, "boot")
        token = board.ssh.call_args.args[-1]
        self.assertRegex(token, "^[0-9a-f]{32}$")
        self.assertEqual(board.ssh.call_args.args[-3:], (CARD, "boot", token))
        self.assertEqual(uart.wait.call_args.args, (token, 5))


class PreflightTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(chdir(self.enterContext(tempfile.TemporaryDirectory())))
        self.enterContext(patch.object(run.os, "umask"))
        self.board = self.enterContext(patch.object(run, "Board")).return_value
        self.board.preflight.return_value = "test-boot"
        self.connect = self.enterContext(patch.object(console, "connect"))
        self.build = self.enterContext(patch.object(run, "build", return_value=Path("trial.bin")))
        self.build.return_value.write_bytes(b"test")

    def invoke(self, *options):
        with patch.object(run.sys, "argv", ["tryboot", "--card", CARD, "--port", "COM5", *options]):
            run.main()

    def test_check_pairs_without_build_or_upload(self):
        self.invoke("--check", "--profile", "movenet")
        self.build.assert_not_called()
        self.board.preflight.assert_called_once_with()
        self.board.pair.assert_called_once_with(self.connect.return_value.__enter__.return_value, "test-boot")
        self.board.require_hdmi.assert_called_once_with()
        self.board.deploy.assert_not_called()
        self.board.wait_for_return.assert_not_called()
        self.connect.return_value.__enter__.return_value.wait_for_quiet.assert_called_once_with()

    def test_return_confirmed_before_close_but_close_failure_is_not_a_pass(self):
        context = self.connect.return_value
        uart = context.__enter__.return_value
        self.board.wait_for_return.return_value = "fresh-boot"
        events = Mock()
        events.attach_mock(self.board.wait_for_return, "verify")
        events.attach_mock(uart.wait_for_quiet, "drain")
        events.attach_mock(context.__exit__, "close")
        context.__exit__.side_effect = TimeoutError("timed out closing")
        with (
            patch.object(console, "trial", return_value="healthy"),
            patch.object(run.sys, "stdout", io.StringIO()) as out,
        ):
            with self.assertRaisesRegex(TimeoutError, "timed out closing"):
                self.invoke()
        self.assertEqual(events.mock_calls, [call.verify("test-boot"), call.drain(), call.close(None, None, None)])
        self.assertIn("fresh-boot", out.getvalue())
        self.assertNotIn("PASS", out.getvalue())
        self.assertFalse(list(Path("build/tryboot").glob("*/result.txt")))

    def test_closed_bridge_prevents_upload(self):
        self.connect.side_effect = RuntimeError("serial bridge closed")
        with self.assertRaisesRegex(RuntimeError, "serial bridge closed"):
            self.invoke()
        self.board.pair.assert_not_called()
        self.board.deploy.assert_not_called()

    def test_unmatched_uart_prevents_upload(self):
        self.board.pair.side_effect = TimeoutError("UART challenge timed out")
        with self.assertRaisesRegex(TimeoutError, "UART challenge timed out"):
            self.invoke()
        self.board.deploy.assert_not_called()


class BridgeTest(unittest.TestCase):
    def setUp(self):
        self.ready = self.enterContext(patch.object(console.select, "select", return_value=([1], [], [])))
        self.read = self.enterContext(patch.object(console.os, "read"))
        self.log = io.BytesIO()
        self.uart = console.Console(Mock(), self.log, "COM5")

    def test_bridge_framing_keeps_control_records_out_of_raw_log(self):
        self.read.side_effect = [b"1234\r\n", b"OPEN\r\n", b"/w", b"BC\r\n", b"\r\n"]
        self.uart.open()
        self.uart.process.stdin.write.assert_called_once_with(b"OPEN\n")
        self.assertEqual(self.uart.exchange(), "\ufffd\0B")
        self.assertEqual(self.uart.exchange(), "")
        self.assertEqual(self.log.getvalue(), b"\xff\0B")

    def test_quiet_interval_restarts_on_data_and_only_reads(self):
        now = 0

        def advance(seconds):
            nonlocal now
            now += seconds

        # A lone carriage return counts as traffic even though exchange() strips it.
        self.read.side_effect = [b"QQ==\n", b"\n", b"\n", b"DQ==\n"] + [b"\n"] * 6
        with patch.object(console.time, "sleep", advance), patch.object(console.time, "monotonic", lambda: now):
            self.uart.wait_for_quiet()
        self.assertGreaterEqual(now - 0.4, 0.5)
        self.assertEqual(self.log.getvalue(), b"A\r")
        self.assertEqual(self.uart.process.stdin.write.call_args_list, [call(b"\n")] * self.read.call_count)

    def test_continuous_uart_output_cannot_block_close_indefinitely(self):
        self.read.return_value = b"QQ==\n"
        with patch.object(console.time, "sleep"), patch.object(console.time, "monotonic", side_effect=range(30)):
            with self.assertRaisesRegex(TimeoutError, "COM5.*still busy"):
                self.uart.wait_for_quiet()
        self.assertGreater(self.read.call_count, 1)

    def test_denied_open_names_port_phase_and_windows_reader(self):
        self.read.side_effect = [b"1234\n", b"!UnauthorizedAccessException\r\n"]
        with self.assertRaisesRegex(RuntimeError, r"COM5 .*Windows PID 1234.*port open.*access denied"):
            self.uart.open()
        self.assertEqual(self.log.getvalue(), b"")

    def test_partial_read_and_silent_startup_have_bounded_waits(self):
        self.ready.side_effect = [([], [], []), ([1], [], []), ([], [], [])]
        with self.assertRaisesRegex(TimeoutError, "PowerShell startup"):
            self.uart.open()
        self.read.return_value = b"QQ=="
        with self.assertRaisesRegex(TimeoutError, "during read"):
            self.uart.exchange()
        self.assertEqual(self.log.getvalue(), b"")

    def test_uart_timeout_does_not_print_the_challenge(self):
        self.read.return_value = b"QQ==\n"
        with self.assertRaisesRegex(TimeoutError, "Pi OS challenge.*characters received: 1") as failure:
            self.uart.wait("secret", 0, description="Pi OS challenge")
        self.assertNotIn("secret", str(failure.exception))

    @patch.object(console.subprocess, "Popen")
    def test_close_timeout_reaps_reader_and_preserves_earlier_error(self, start):
        process = start.return_value.__enter__.return_value
        process.wait.side_effect = console.subprocess.TimeoutExpired("powershell.exe", 4)
        self.read.side_effect = [b"1234\n", b"OPEN\n", b"\n"]
        with self.assertRaisesRegex(TimeoutError, "timed out closing"), console.connect("COM5", self.log):
            pass
        process.kill.assert_called_once_with()
        self.read.side_effect = [b"1234\n", b""]
        with (
            patch.object(console.sys, "stderr", io.StringIO()) as errors,
            self.assertRaisesRegex(RuntimeError, "closed during port open"),
            console.connect("COM5", self.log),
        ):
            self.fail("closed bridge cannot be used")
        self.assertIn("timed out closing", errors.getvalue())
        self.assertEqual(process.kill.call_count, 2)


class ConsoleTest(unittest.TestCase):
    def test_split_marker_and_tty_echo(self):
        uart = console.Console(None, None, "COM5")
        uart.exchange = Mock(side_effect=["echo TRIAL_'DONE'_$?\nTRIAL_DONE_", "0\n"])
        self.assertIn("TRIAL_DONE_0", uart.shell("true"))
        uart.exchange = Mock(return_value="TRIAL_DONE_1\n")
        with self.assertRaises(RuntimeError):
            uart.shell("false")

    def test_requires_consistent_progress_and_supervision(self):
        good = HEALTH + SAMPLE.format(31) + SAMPLE.format(33)
        self.assertIn("31 to 33", console.check_health(good))
        for bad in [
            good.replace("FullVision", "RawVision"),
            good + "RUN_TARGET RawVision failure",
            good.replace("pose_viewer", "other"),
            good.replace("OK.", "EXPIRED.", 1),
            good.replace("33 789", "31 789"),
            good.replace("123 33", "456 33"),
            good.replace("33 789", "33 888"),
        ]:
            with self.subTest(text=bad), self.assertRaises(ValueError):
                console.check_health(bad)

    @patch.object(console.time, "sleep")
    def test_trial_and_failed_health_both_shut_down(self, _sleep):
        for status in (HEALTH, ""):
            uart = Mock()
            uart.wait.side_effect = [BOOT, "Trying partition: 1\nBooting Linux"]
            uart.shell.side_effect = ["", SAMPLE.format(1), SAMPLE.format(2), status, ""]
            if status:
                result = console.trial(uart, 12345)
                self.assertIn("1 to 2", result)
                self.assertIn("still pending", result)
            else:
                with self.assertRaises(ValueError):
                    console.trial(uart, 12345)
            self.assertIn("launch_manager.exit", uart.shell.call_args.args[0])
            uart.wait.assert_called_with("Booting Linux", 90, "shutdown -S reboot")
            uart.wait_for_quiet.assert_called_once_with()

    def test_never_send_commands_to_unidentified_console(self):
        uart = Mock()
        uart.wait.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            console.trial(uart, 12345)
        uart.shell.assert_not_called()

    def test_wrong_boot_partition_fails_even_on_clean_return(self):
        uart = Mock()
        uart.wait.side_effect = [BOOT.replace("partition: 3", "partition: 1"), "Trying partition: 1\n"]
        with self.assertRaisesRegex(ValueError, "trial partition"):
            console.trial(uart, 12345)

    def test_failed_stop_does_not_issue_reboot(self):
        uart = Mock()
        uart.wait.return_value = BOOT
        uart.shell.side_effect = RuntimeError("no response")
        with patch.object(console.time, "sleep"), self.assertRaises(RuntimeError):
            console.trial(uart, 12345)
        uart.wait.assert_called_once_with("VISION_BOOT starting serial shell", 90)

    def test_reboot_disconnect_alone_is_not_success(self):
        board = run.Board(Mock())
        board.ssh = Mock(
            side_effect=[
                Mock(stdout=b"/dev/shm/vision-abcdefgh1234\n"),
                Mock(stdout=b"", returncode=255, stderr=b"connection closed"),
                Mock(),
            ]
        )
        with patch.object(run, "sudo_password", return_value=b"dummy"), patch.object(run.subprocess, "run"):
            with self.assertRaisesRegex(RuntimeError, "installation failed"):
                board.deploy("image.bin", "0" * 64, "boot")
        self.assertEqual(board.ssh.call_args.args[-1], "/dev/shm/vision-abcdefgh1234")

    def test_stale_linux_is_not_a_return(self):
        board = run.Board(Mock())
        board.preflight = Mock(return_value="unchanged")
        with self.assertRaisesRegex(ValueError, "stale"):
            board.wait_for_return("unchanged")


if __name__ == "__main__":
    unittest.main()
