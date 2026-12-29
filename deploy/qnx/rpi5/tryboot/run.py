# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Build and exercise one enforced Pi 5 image from a WSL checkout."""

import argparse
from datetime import datetime, timezone
import getpass
import os
from pathlib import Path
import re
import secrets
import shlex
import subprocess
import sys
import time
import uuid

from deploy.qnx.rpi5.tryboot import console, install

SSH_OPTIONS = ["-o", "StrictHostKeyChecking=yes", "-o", "BatchMode=yes", "-o", "ConnectTimeout=5"]
PROFILES = {
    "synthetic": ("image", install.IMAGE),
    "movenet": ("multimedia_image", "ifs-rpi5-multimedia.bin"),
    "movenet-headless": ("multimedia_image", "ifs-rpi5-multimedia.bin"),
    "movenet-button": ("multimedia_return_image", "ifs-rpi5-multimedia-return.bin"),
    "movenet-timeout": ("multimedia_return_image", "ifs-rpi5-multimedia-return.bin"),
}


def build(distdir, profile, *, authorization=False, sovd=False):
    target, filename = PROFILES[profile]
    config = "qnx-aarch64"
    if sovd:
        if profile != "movenet-headless" or authorization:
            raise ValueError("the SOVD image requires the headless MoveNet profile")
        target, filename = "multimedia_sovd_image", "ifs-rpi5-multimedia-sovd.bin"
        config = "sovd-qnx-aarch64"
    if authorization:
        if profile != "synthetic":
            raise ValueError("the authorization image requires the synthetic profile")
        target, filename = "authorization_image", "ifs-rpi5-authorization.bin"
    command = ["bazel", "build", "--lockfile_mode=error", f"--config={config}", "--define=vision_logging=diagnostic"]
    if distdir:
        command.append(f"--distdir={distdir.resolve()}")
    subprocess.run([*command, f"//deploy/qnx/rpi5:{target}"], check=True)
    return Path("bazel-bin/deploy/qnx/rpi5") / filename


def sudo_password(args):
    if not args.windows_credential:
        password = getpass.getpass("Pi OS sudo password: ").encode()
    else:
        # Only the local Windows user that created this PSCredential can decrypt it.
        script = r"""
        $ErrorActionPreference = 'Stop'
        $c = Import-Clixml -LiteralPath "$env:LOCALAPPDATA\ScoreVisionDemo\pi5-visionlab-CARD.xml"
        if ($c.UserName -ne 'visionlab') {throw 'Unexpected account'}
        [Console]::Write($c.GetNetworkCredential().Password)
        """
        password = subprocess.check_output(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", script.replace("CARD", args.card)],
            timeout=15,
        )
    install.require(password and len(password.splitlines()) == 1 and b"\n" not in password, "invalid password input")
    return password + b"\n"


class Board:
    def __init__(self, args):
        self.args = args
        self.options = ["-F", str(args.ssh_config), *SSH_OPTIONS]
        self.helper = Path(install.__file__).read_text()

    def ssh(self, *command, **kwargs):
        return subprocess.run(
            ["ssh", *self.options, "pi5", shlex.join(command)], stdout=subprocess.PIPE, stderr=subprocess.PIPE, **kwargs
        )

    def preflight(self):
        result = self.ssh("python3", "-I", "-c", self.helper, self.args.card, timeout=15)
        if result.returncode:
            raise RuntimeError(result.stderr.decode().strip())
        return str(uuid.UUID(result.stdout.decode().strip()))

    def pair(self, uart, boot_id):
        token = secrets.token_hex(16)
        result = self.ssh("python3", "-I", "-c", self.helper, self.args.card, boot_id, token, timeout=15)
        if result.returncode:
            raise RuntimeError("Pi OS UART check failed: " + result.stderr.decode().strip())
        if result.stdout:
            print(result.stdout.decode().strip(), flush=True)
        uart.wait(token, 5, description="Pi OS challenge at 115200 baud")
        print("SSH and UART match", flush=True)

    def require_hdmi(self):
        # QNX can report a working Screen surface with both HDMI ports disconnected.
        status = self.ssh("sh", "-c", "cat /sys/class/drm/card*-HDMI-*/status", timeout=10)
        install.require(
            status.returncode == 0 and b"connected" in status.stdout.splitlines(),
            "Pi OS found no connected HDMI display. Use --profile movenet-headless for a camera-only setup.",
        )

    def deploy(self, image, sha, boot_id):
        print("Uploading to RAM", flush=True)
        result = self.ssh("mktemp", "/dev/shm/vision-XXXXXXXXXXXX", check=True, timeout=10)
        upload = result.stdout.decode().strip()
        install.require(re.fullmatch(r"/dev/shm/vision-[a-zA-Z0-9]{12}", upload), "unexpected staging path")
        try:
            subprocess.run(
                ["sftp", *self.options, "-b", "-", "pi5"],
                input=f"put {image} {upload}\n".encode(),
                timeout=120,
                check=True,
            )
            result = self.ssh(
                "sudo",
                "-k",
                "-S",
                "-p",
                "",
                "/usr/bin/python3",
                "-I",
                "-c",
                self.helper,
                self.args.card,
                boot_id,
                upload,
                sha,
                input=sudo_password(self.args),
                timeout=90,
            )
            print(result.stdout.decode(), end="", flush=True)
            # SSH can close before reboot returns. Require an acknowledged read-back
            # and independent UART boot evidence even on a clean SSH exit.
            if result.returncode not in (0, 255) or f"Verified trial image {sha}\n".encode() not in result.stdout:
                raise RuntimeError("installation failed: " + result.stderr.decode().strip())
        except (Exception, KeyboardInterrupt):
            self.ssh("rm", "-f", "--", upload, timeout=10)
            raise

    def wait_for_return(self, boot_id):
        end = time.monotonic() + 90
        while time.monotonic() < end:
            try:
                current = self.preflight()
            except (RuntimeError, subprocess.TimeoutExpired) as exc:
                last_error = str(exc)
                time.sleep(3)
                continue
            install.require(current != boot_id, "stale Linux boot ID")
            return current
        raise TimeoutError("Unable to confirm Pi OS return: " + last_error)


def card_id(value):
    if not re.fullmatch("[0-9a-f]{8}", value):
        raise argparse.ArgumentTypeError("expected eight lowercase hex digits")
    return value


def argument_parser():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.set_defaults(authorization=False, sovd=False)
    parser.add_argument(
        "--profile",
        choices=PROFILES,
        default="synthetic",
        help=(
            "movenet requires a display. The other MoveNet profiles are headless. "
            "movenet-button and movenet-timeout test board-initiated reboot after a short press or 120 seconds."
        ),
    )
    parser.add_argument("--card", required=True, type=card_id, help="expected eight-digit MBR ID in lower-case hex")
    parser.add_argument("--port", required=True, help="Windows debug probe port, e.g. COM5")
    parser.add_argument(
        "--ssh-config",
        type=Path,
        default=Path.home() / ".ssh/score-vision-pi5/config",
        help="pinned OpenSSH profile defining host pi5",
    )
    parser.add_argument(
        "--windows-credential", action="store_true", help="use the local per-card Windows PSCredential for sudo"
    )
    parser.add_argument("--distdir", type=Path, help="Bazel distdir with licensed SDK and PCI archives")
    parser.add_argument(
        "--check",
        action="store_true",
        help="check the board, UART and any HDMI requirement, restoring an idle Pi OS console to 115200 if needed. "
        "Skips building, writing the slot and rebooting",
    )
    return parser


def main(*, observer=None, args=None):
    if args is None:
        args = argument_parser().parse_args()
    os.umask(0o077)
    board = Board(args)
    if not args.check:
        image = build(args.distdir, args.profile, authorization=args.authorization, sovd=args.sovd)
        sha = install.digest(image)
        print(f"Audited {image} SHA-256 {sha}", flush=True)
    boot_id = board.preflight()
    directory = Path("build/tryboot") / datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    directory.mkdir(parents=True)
    print(f"Pi OS {boot_id}, partition 1, tryboot=0. Evidence in {directory}", flush=True)
    with (directory / "uart.log").open("xb") as log, console.connect(args.port, log) as uart:
        board.pair(uart, boot_id)
        if args.profile == "movenet":
            board.require_hdmi()
        if args.check:
            uart.wait_for_quiet()
            return
        (directory / "sha256").write_text(sha + "\n")
        board.deploy(image, sha, boot_id)
        result = console.trial(uart, image.stat().st_size, args.profile, observer=observer)
        returned = board.wait_for_return(boot_id)
        print(f"Pi OS {returned}, partition 1, tryboot=0, selector unchanged. Closing UART", flush=True)
        uart.wait_for_quiet()
    (directory / "result.txt").write_text(f"Profile {args.profile}\n{result}\nPi OS boot IDs {boot_id} -> {returned}\n")
    print(f"PASS: Pi OS {returned}, partition 1, tryboot=0, selector unchanged")


def cli(*, observer=None, args=None):
    try:
        main(observer=observer, args=args)
    except (AssertionError, OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
        sys.exit(f"Trial failed: {error}")


if __name__ == "__main__":
    cli()
