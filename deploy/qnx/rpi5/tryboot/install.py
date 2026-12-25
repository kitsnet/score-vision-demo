# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Pi OS half of a one-shot trial. Sent over pinned SSH, never installed as a service."""

import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile
from contextlib import contextmanager

DEVICE = "/dev/mmcblk0"
SLOT = DEVICE + "p3"
SELECTOR = "[all]\ntryboot_a_b=1\nboot_partition=1\n[tryboot]\nboot_partition=3\n"
IMAGE = "ifs-rpi5.bin"
# Firmware 676efed1194de38975889a34276091da1f5aadd3 plus the shared config.txt.
FIXED = {
    "COPYING.linux": "af8067302947c01fd9eee72befa54c7e3ef8a48fecde7fd71277f2290b2bf0f7",
    "bcm2712-d-rpi-5-b.dtb": "6fe63c8010b5fd1e17cb2459a380e89bfb129b0e3a8cd1dc82bb4c962d5d5481",
    "bcm2712-rpi-5-b.dtb": "98538e8fc1d4adacb356d7f1eecacfd318b35bac5615e2b47bb3b632c29f5d12",
    "bcm2712d0-rpi-5-b.dtb": "582b085e2568434fed4d0a51add9cbcf20bbe450748f8318b2390145b583dbfd",
    "config.txt": "6dccb7b40f81cbfb899bd4d14a9fafc02f657b21fd98fa5f63fb6e968a413590",
    "overlays/bcm2712d0.dtbo": "b73210c9256ff4b4963365f9acc49c0f7449f17eeddf21355e23dd011da899ec",
    "overlays/overlay_map.dtb": "7eaa74827d091a23dd01d063fb2a074022bc13aa4541775c81b1f496f6a5d0eb",
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check_layout(devices, card):
    require(re.fullmatch("[0-9a-f]{8}", card), "expected an MBR disk ID")
    by_path = {d["path"]: d for d in devices}
    expected = [
        ("vfat", "bootfs", [["/boot/firmware"]]),
        ("ext4", "rootfs", [["/"]]),
        ("vfat", "QNXTRIAL", [[], [None]]),
    ]
    for n, (fs, label, mounts) in enumerate(expected, 1):
        part = by_path.get(f"{DEVICE}p{n}", {})
        require(
            part.get("partuuid") == f"{card}-{n:02}"
            and part.get("fstype") == fs
            and part.get("label") == label
            and part.get("mountpoints") in mounts,
            f"unexpected partition or mount on {DEVICE}p{n}",
        )


def preflight(card):
    fields = "PATH,FSTYPE,PARTUUID,LABEL,MOUNTPOINTS"
    output = subprocess.check_output(["lsblk", "-Jp", "-o", fields, DEVICE])
    check_layout(json.loads(output)["blockdevices"], card)
    dt = Path("/proc/device-tree/chosen/bootloader")
    for field, expected in (("partition", 1), ("tryboot", 0)):
        require((dt / field).read_bytes() == expected.to_bytes(4, "big"), f"unexpected {field}")
    require(Path("/boot/firmware/autoboot.txt").read_text() == SELECTOR, "selector changed")
    return Path("/proc/sys/kernel/random/boot_id").read_text().strip()


def challenge(card, boot_id, token):
    """Run unprivileged on Pi OS before any transfer, including for --check."""
    require(preflight(card) == boot_id, "maintenance OS restarted before UART pairing")
    require(re.fullmatch("[0-9a-f]{32}", token), "invalid UART challenge")
    stty = ["stty", "-F", "/dev/ttyAMA10"]
    speed = subprocess.check_output([*stty, "speed"]).strip()
    if speed != b"115200":
        # A USB reconnect can deliver BREAKs to the Pi's multi-speed agetty.
        # Only restore the configured console speed at an idle login prompt.
        require(
            speed in (b"57600", b"38400", b"9600")
            and "console=ttyAMA10,115200" in Path("/proc/cmdline").read_text().split()
            and subprocess.check_output(["ps", "-t", "ttyAMA10", "-o", "comm="]).split() == [b"agetty"],
            f"ttyAMA10 at {speed.decode()} baud, cannot safely restore 115200",
        )
        subprocess.run([*stty, "115200"], check=True)
        require(subprocess.check_output([*stty, "speed"]).strip() == b"115200", "ttyAMA10 speed did not settle")
        print(f"Restored Pi OS ttyAMA10 from {speed.decode()} to 115200 baud")
    with open("/dev/ttyAMA10", "w") as uart:
        print(token, file=uart)


@contextmanager
def mountpoint():
    # A failed unmount can leave the SD filesystem here. Never recursively
    # remove a mount directory, even when handling an exception.
    root = Path(tempfile.mkdtemp(dir="/run"))
    try:
        yield root
    finally:
        if not root.is_mount():
            root.rmdir()


@contextmanager
def mounted(root, mode):
    subprocess.run(["mount", "-t", "vfat", "-o", mode + ",nosuid,nodev,noexec", SLOT, root], check=True)
    try:
        yield
    finally:
        subprocess.run(["umount", root], check=True)


def check_assets(root):
    expected = set(FIXED) | {IMAGE, "overlays", "SHA256SUMS"}
    require({str(p.relative_to(root)) for p in root.rglob("*")} == expected, "unexpected trial slot contents")
    for name, sha in FIXED.items():
        require(digest(root / name) == sha, f"changed boot asset {name}")


def checksums(sha):
    hashes = {**FIXED, IMAGE: sha}
    return "".join(f"{hashes[f]}  {f}\n" for f in sorted(hashes))


def replace_image(root, stream, sha):
    # Keep the existing IFS until the complete replacement has passed read-back.
    with tempfile.TemporaryDirectory(dir=root) as tmp:
        new = Path(tmp) / IMAGE
        with new.open("xb") as out:
            shutil.copyfileobj(stream, out)
            out.flush()
            os.fsync(out.fileno())
        require(digest(new) == sha, "IFS copy mismatch")
        manifest = Path(tmp) / "SHA256SUMS"
        manifest.write_text(checksums(sha))
        new.replace(root / IMAGE)
        manifest.replace(root / "SHA256SUMS")


def install(card, boot_id, upload, sha):
    require(re.fullmatch(r"/dev/shm/vision-[a-zA-Z0-9]{12}", upload), "unexpected upload path")
    require(re.fullmatch("[0-9a-f]{64}", sha), "invalid image digest")
    with open("/run/vision-tryboot.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        require(preflight(card) == boot_id, "maintenance OS restarted")
        fd = os.open(upload, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, "rb") as stream, mountpoint() as root:
            info = os.fstat(fd)
            require(
                stat.S_ISREG(info.st_mode) and info.st_uid == int(os.environ["SUDO_UID"]),
                "unexpected upload owner or type",
            )
            require(info.st_size > 0 and hashlib.file_digest(stream, "sha256").hexdigest() == sha, "upload mismatch")
            stream.seek(0)
            with mounted(root, "ro"):
                check_assets(root)
                require(shutil.disk_usage(root).free > info.st_size + 1048576, "insufficient space")
            with mounted(root, "rw"):
                replace_image(root, stream, sha)
            with mounted(root, "ro"):
                check_assets(root)
                require(digest(root / IMAGE) == sha, "remounted IFS mismatch")
                require((root / "SHA256SUMS").read_text() == checksums(sha), "manifest mismatch")
        require(preflight(card) == boot_id, "pre-reboot check failed")
        print("Verified trial image", sha, flush=True)
        subprocess.run(["/usr/sbin/reboot", "0 tryboot"], check=True)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        print(preflight(sys.argv[1]))
    elif len(sys.argv) == 4:
        challenge(*sys.argv[1:])
    else:
        install(*sys.argv[1:])
