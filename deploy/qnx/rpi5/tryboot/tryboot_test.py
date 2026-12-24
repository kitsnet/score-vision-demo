# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Host tests for the scratch-card workflow. Never contact hardware."""

import io
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from deploy.qnx.rpi5.tryboot import console, install, run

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


class ConsoleTest(unittest.TestCase):
    def test_split_marker_and_tty_echo(self):
        uart = console.Console(None, None)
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
