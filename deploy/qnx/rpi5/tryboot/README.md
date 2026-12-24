# Test a synthetic QNX image from WSL

This command replaces the QNX image on **partition 3 of a prepared scratch SD card**. It builds the enforced synthetic target, uploads it over SFTP, boots it once and checks the return to Raspberry Pi OS. The known-good deployment card stays out of the reader.

## Before the first run

- Use a trusted checkout on WSL with Python 3.11 or newer, Bazel, OpenSSH and Windows PowerShell interop. Stage the [licensed AArch64 SDK and PCI archives](../README.md#bsp-and-sdk). Review the checkout before running it because the [installer](install.py) runs as root on the maintenance OS.
- Use the [tested card layout and selector](../../../../docs/verification/pi5-bring-up.md#one-shot-qnx-boot-from-raspberry-pi-os). Pi OS must be running from `mmcblk0p2` (`rootfs`) with `mmcblk0p1` (`bootfs`) at `/boot/firmware`. The unmounted VFAT partition `mmcblk0p3` (`QNXTRIAL`) must contain exactly the [eight synthetic firmware files](../README.md#firmware-boot-files) and `SHA256SUMS`. For initial provisioning, generate the manifest from that partition's root with `sha256sum COPYING.linux *.dtb config.txt ifs-rpi5.bin overlays/* > SHA256SUMS`. The command never partitions, formats, edits the selector or updates EEPROM.
- Use the debug UART at 115200 baud with DTR and firmware boot logging already active. Close other serial terminals. Check the SD disk ID from a trusted Pi OS console with `lsblk -dnro PTUUID /dev/mmcblk0`. Keep that value as an independent check for subsequent deployments.
- Use a key-only Pi OS account with write access to `/dev/ttyAMA10` and normal password-protected sudo. Confirm network access is approved. Pin the Pi OS host key from serial and set up an OpenSSH profile named `pi5` for both SSH and SFTP. Supply the profile file with `--ssh-config` or use `~/.ssh/score-vision-pi5/config`. The Pi OS installation needs Python 3.11 or newer, `lsblk`, `mount`, `umount` and `reboot`. No additional service runs on QNX.

## Run a trial

From the repository root, set `CARD`, `PORT` and `DISTDIR` to the recorded disk ID, Windows COM port and absolute SDK staging path. First check that SSH and the UART reach the same board. This check also verifies both Linux mounts, the unused trial partition, selector and bootloader state.

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --check
```

Run the complete test with the same board connected.

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --distdir "$DISTDIR"
```

The normal prompt is for Pi OS sudo. For the existing lab setup, add `--windows-credential` to read the current Windows user's encrypted PowerShell credential at `%LOCALAPPDATA%\ScoreVisionDemo\pi5-visionlab-<card>.xml` for `visionlab`. The credential travels to sudo on the pinned SSH session's standard input. Keep it out of source control and logs.

The command builds `//deploy/qnx/rpi5:image` with QNX AArch64 and local diagnostic logging. It stages the audited IFS in Pi RAM, checks its SHA-256, verifies the fixed firmware files and copies the IFS alongside the previous one. It verifies the copy before replacing the old image, updates the checksum manifest and checks the entire set after a read-only remount. Only then does it request `reboot '0 tryboot'`.

A pass requires the trial partition and expected IFS size on UART, immutable policy activation, FullVision, all four Alive monitors OK, a nonempty PPM and advancing overlays in the same camera and estimator epochs. Launch Manager must exit cleanly before the normal reboot. Firmware must select partition 1 and pinned SSH must report a new Linux boot ID, the original selector and a cleared trial flag. Local evidence is under `build/tryboot/<UTC timestamp>/`. UART logs may contain board and network identifiers.

## If a trial fails

Inspect the last UART records before retrying. The script attempts orderly shutdown after a failed health check when it has identified the managed QNX shell. If the board hangs it needs a reset. After a reset, verify Linux with `--check`. If power was lost during a write, inspect the unmounted FAT partition and restore the complete trial file set before retrying. Replacing the image and manifest is not a power-loss-atomic transaction.

Use this for trusted development builds. A digest checks transfer integrity. This workflow does not authenticate release packages, promote an image, or test a watchdog. Live multimedia images need additional shutdown and health checks.
