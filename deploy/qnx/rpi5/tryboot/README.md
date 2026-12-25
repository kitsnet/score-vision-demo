# Deploy and test a QNX image over the network from WSL

This command replaces the QNX image on **partition 3 of a prepared scratch SD card**. It builds an enforced synthetic or MoveNet image, uploads it over SFTP, boots it once and checks the return to Raspberry Pi OS. The known-good deployment card stays out of the reader.

**Use this for attended tests.** Keep the debug UART connected and a way to reset the board available. The network carries the image to Pi OS. The host uses UART to check QNX and request shutdown. The one-shot selector takes effect on reboot, so a hung image may still need a physical reset. [Unattended recovery work](../../../../docs/status.md#unattended-pi-5-trials)

## Before the first run

- Use a trusted checkout on WSL with Python 3.11 or newer, Bazel, OpenSSH and Windows PowerShell interop. Stage the [licensed AArch64 SDK and PCI archives](../README.md#bsp-and-sdk). Review the checkout before running it because the [installer](install.py) runs as root on the maintenance OS.
- Use the [tested card layout and selector](../../../../docs/verification/pi5-bring-up.md#one-shot-qnx-boot-from-raspberry-pi-os). Pi OS must be running from `mmcblk0p2` (`rootfs`) with `mmcblk0p1` (`bootfs`) at `/boot/firmware`. The unmounted VFAT partition `mmcblk0p3` (`QNXTRIAL`) must contain exactly the [eight boot files](../README.md#firmware-boot-files) and `SHA256SUMS`. For initial provisioning, generate the manifest from that partition's root with `sha256sum COPYING.linux *.dtb config.txt ifs-rpi5.bin overlays/* > SHA256SUMS`. The command never partitions, formats, edits the selector or updates EEPROM.
- Use the debug UART at 115200 baud with DTR and firmware boot logging already active. Close other serial terminals. Check the SD disk ID from a trusted Pi OS console with `lsblk -dnro PTUUID /dev/mmcblk0`. Keep that value as an independent check for subsequent deployments.
- Use a key-only Pi OS account with write access to `/dev/ttyAMA10` and normal password-protected sudo. Confirm network access is approved. Pin the Pi OS host key from serial and set up an OpenSSH profile named `pi5` for both SSH and SFTP. Supply the profile file with `--ssh-config` or use `~/.ssh/score-vision-pi5/config`. The Pi OS installation needs Python 3.11 or newer, `lsblk`, `mount`, `umount` and `reboot`. The transfer requires no QNX network service.

## Run a trial

From the repository root, set `CARD`, `PORT` and `DISTDIR` to the recorded disk ID, Windows COM port and absolute SDK staging path. First check that SSH and the UART reach the same board. This check also verifies both Linux mounts, the unused trial partition, selector and bootloader state.

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --check
```

Run the complete test with the same board connected.

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --distdir "$DISTDIR"
```

Select the workload with `--profile`. The two MoveNet profiles boot the same image and use the physical IMX708. Keep the camera connected even for a headless trial.

| Profile | Bazel target under `//deploy/qnx/rpi5` | Required workload evidence |
| --- | --- | --- |
| `synthetic` (default) | `image` | Nonempty PPM and advancing overlays in one camera and estimator epoch |
| `movenet-headless` | `multimedia_image` | IMX708 startup and NV12 layout, a 192-pixel single-thread MoveNet load, first inference, then advancing camera, published inference and viewer sequences |
| `movenet` | `multimedia_image` | All headless checks plus an HDMI connector reported connected by Pi OS before upload, Screen readiness with 768 × 432 buffers and advancing posts |

For example, to run without an attached display, use

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --profile movenet-headless --card "$CARD" --port "$PORT" --distdir "$DISTDIR"
```

With a display, use `--profile movenet --check` to check the connector before building. Omit `--check` to run the trial. Confirm visible HDMI output separately. Screen can post to a surface with both HDMI ports disconnected. The viewer can show raw video when no person is detected. The host checks two samples about 15 seconds apart, accepts zero people and records only diagnostics over UART.

The normal prompt is for Pi OS sudo. For the existing lab setup, add `--windows-credential` to read the current Windows user's encrypted PowerShell credential at `%LOCALAPPDATA%\ScoreVisionDemo\pi5-visionlab-<card>.xml` for `visionlab`. The credential travels to sudo on the pinned SSH session's standard input. Keep it out of source control and logs.

The command builds the selected target with QNX AArch64 and local diagnostic logging. Both images use the firmware filename `ifs-rpi5.bin` on partition 3. It stages the audited IFS in Pi RAM, checks its SHA-256, verifies the fixed firmware files and copies the IFS alongside the previous one. It verifies the copy before replacing the old image, updates the checksum manifest and checks the entire set after a read-only remount. Only then does it request `reboot '0 tryboot'`.

A pass requires the trial partition and expected IFS size on UART, immutable policy activation, FullVision, all four Alive monitors OK and the workload evidence above. Launch Manager must exit with status zero. On multimedia boots the host then [stops Sensor, I²C4, I²C6, Screen and DRM](../README.md#multimedia-shutdown-and-reboot) in that order. Ambiguous service identities, a failed stop or a remaining device endpoint prevent the scripted reboot. Firmware must select partition 1 and pinned SSH must report a new Linux boot ID, the original selector and a cleared trial flag. Local evidence is under `build/tryboot/<UTC timestamp>/`. UART logs may contain board and network identifiers.

## If a trial fails

If the serial bridge times out or Windows denies access to the COM port before pairing, the host has not uploaded the image or requested a reboot. Close other serial terminals and retry `--check`. If Windows still holds the port, reconnect only the Debug Probe USB cable and check the port number again.

After a trial starts, inspect the last UART records before retrying. The script attempts orderly shutdown after a failed health check when it has identified the managed QNX shell. If the board hangs it needs a reset. After a reset, verify Linux with `--check`. If power was lost during a write, inspect the unmounted FAT partition and restore the complete trial file set before retrying. Replacing the image and manifest is not a power-loss-atomic transaction.

Use this for trusted development builds. A digest checks transfer integrity. This workflow does not authenticate release packages, promote an image, or test a watchdog.
