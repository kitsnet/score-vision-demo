# Deploy and test a QNX image over the network from WSL

This command replaces the QNX image on **partition 3 of a prepared scratch SD card**. It builds an enforced synthetic or MoveNet image, uploads it over SFTP, boots it once and checks the return to Raspberry Pi OS. The known-good deployment card stays out of the reader.

**Use this for attended tests.** Keep the debug UART connected and a way to reset the board available. The network carries the image to Pi OS. The host checks QNX over UART. The standard images also need a UART shutdown request. The one-shot selector takes effect on reboot, so a hung image may still need a physical reset. [Unattended recovery work](../../../../docs/status.md#unattended-pi-5-trials)

## Before the first run

Starting with a blank card? Follow the [Pi OS maintenance card guide](../../../../docs/quickstart/pi5-maintenance-card.md) through its first SSH and UART check.

- Use a trusted checkout on WSL with Python 3.11 or newer, Bazel, OpenSSH and Windows PowerShell interop. Stage the [licensed AArch64 SDK and PCI archives](../README.md#bsp-and-sdk). Review the checkout before running it because the [installer](install.py) runs as root on the maintenance OS.
- Use the [tested card layout and selector](../../../../docs/verification/pi5-bring-up.md#one-shot-qnx-boot-from-raspberry-pi-os). Pi OS must be running from `mmcblk0p2` (`rootfs`) with `mmcblk0p1` (`bootfs`) at `/boot/firmware`. The unmounted VFAT partition `mmcblk0p3` (`QNXTRIAL`) must contain exactly the [eight boot files](../README.md#firmware-boot-files) and `SHA256SUMS`. For initial provisioning, generate the manifest from that partition's root with `sha256sum COPYING.linux *.dtb config.txt ifs-rpi5.bin overlays/* > SHA256SUMS`. The command never partitions, formats, edits the selector or updates EEPROM.
- Use the debug UART at 115200 baud with DTR and firmware boot logging already active. Close other serial terminals. Check the SD disk ID from a trusted Pi OS console with `lsblk -dnro PTUUID /dev/mmcblk0`. Keep that value as an independent check for subsequent deployments.
- Use a key-only Pi OS account with read and write access to `/dev/ttyAMA10` and normal password-protected sudo. Confirm network access is approved. Pin the Pi OS host key from serial and set up an OpenSSH profile named `pi5` for both SSH and SFTP. Supply the profile file with `--ssh-config` or use `~/.ssh/score-vision-pi5/config`. The Pi OS installation needs Python 3.11 or newer, `lsblk`, `stty`, `ps`, `mount`, `umount` and `reboot`. The transfer requires no QNX network service.

## Run a trial

From the repository root, set `CARD`, `PORT` and `DISTDIR` to the recorded disk ID, Windows COM port and absolute SDK staging path. First check that SSH and the UART reach the same board. This check also verifies both Linux mounts, the unused trial partition, selector and bootloader state.

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --check
```

Both `--check` and a trial can restore the Pi OS UART speed after [USB reconnection](../../../../docs/verification/pi5-bring-up.md#debug-probe-reconnects-and-com5). The unprivileged helper rechecks the card and boot ID first. It changes only the live baud rate, and only from 57600, 38400 or 9600 when the kernel specifies `console=ttyAMA10,115200` and `agetty` is the sole process on that terminal. It verifies the speed and still requires a fresh challenge from the pinned SSH session on the chosen COM port. No service configuration changes.

Run the complete test with the same board connected.

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --distdir "$DISTDIR"
```

Select the workload with `--profile`. All MoveNet profiles use the physical IMX708. Keep the camera connected even for a headless trial.

| Profile | Bazel target under `//deploy/qnx/rpi5` | Required workload evidence |
| --- | --- | --- |
| `synthetic` (default) | `image` | Nonempty PPM and advancing overlays in one camera and estimator epoch |
| `movenet-headless` | `multimedia_image` | IMX708 startup and NV12 layout, a 192-pixel single-thread MoveNet load, first inference, then advancing camera, published inference and viewer sequences |
| `movenet` | `multimedia_image` | All headless checks plus an HDMI connector reported connected by Pi OS before upload, Screen readiness with 768 × 432 buffers and advancing posts |
| `movenet-button` | `multimedia_return_image` | Headless checks, then a short press and an orderly reboot initiated on the board |
| `movenet-timeout` | `multimedia_return_image` | Headless checks, then an orderly reboot initiated on the board after 120 seconds without a press |

For example, to run without an attached display, use

```sh
python3 -m deploy.qnx.rpi5.tryboot.run --profile movenet-headless --card "$CARD" --port "$PORT" --distdir "$DISTDIR"
```

With a display, use `--profile movenet --check` to check the connector before building. Omit `--check` to run the trial. Confirm visible HDMI output separately. Screen can post to a surface with both HDMI ports disconnected. The viewer can show raw video when no person is detected. The host checks two samples about 15 seconds apart, accepts zero people and records only diagnostics over UART.

The normal prompt is for Pi OS sudo. For the existing lab setup, add `--windows-credential` to read the current Windows user's encrypted PowerShell credential at `%LOCALAPPDATA%\ScoreVisionDemo\pi5-visionlab-<card>.xml` for `visionlab`. The credential travels to sudo on the pinned SSH session's standard input. Keep it out of source control and logs.

The command builds the selected target with QNX AArch64 and local diagnostic logging. All images use the firmware filename `ifs-rpi5.bin` on partition 3. It stages the audited IFS in Pi RAM, checks its SHA-256, verifies the fixed firmware files and copies the IFS alongside the previous one. It verifies the copy before replacing the old image, updates the checksum manifest and checks the entire set after a read-only remount. Only then does it request `reboot '0 tryboot'`.

A pass requires the trial partition and expected IFS size on UART, immutable policy activation, FullVision, all four Alive monitors OK and the workload evidence above. Launch Manager must exit with status zero. Multimedia shutdown then [stops Sensor, I²C4, I²C6, Screen and DRM](../README.md#multimedia-shutdown-and-reboot) in that order. Ambiguous service identities, a failed stop or a remaining device endpoint prevent the scripted reboot. Firmware must select partition 1 and pinned SSH must report a new Linux boot ID, the original selector and a cleared trial flag. Local evidence is under `build/tryboot/<UTC timestamp>/`. UART logs may contain board and network identifiers.

For additional checks of manager and child identity, security types and LoLa subscriptions, use the [Pi 5 Lifecycle observer](../../../../docs/quickstart/pi5-lifecycle.md). On a synthetic or headless MoveNet trial you can explicitly authorize a crash of the camera, estimator or viewer, suspend any of the four managed applications, or stall the estimator loop. Choose one scenario per boot. Only the [recovery budget test](../../../../docs/quickstart/pi5-lifecycle.md#exhaust-the-recovery-budget) authorizes five successive estimator crashes.

The [local OpenSOVD trial](../../../../docs/quickstart/pi5-lifecycle.md#check-local-opensovd) uses the observer's `--sovd` flag with `movenet-headless`. It selects the SOVD image, checks vision progress before launching diagnostics and reads the gateway through its private Unix socket. The separate [direct HTTP trial](../../../../docs/quickstart/pi5-lifecycle.md#check-direct-http-from-the-host) uses `--sovd-http` to enable port 8080 on the Pi's Ethernet address for the host client. Use it only on an isolated development link.

The observer's [authorization test](../../../../docs/quickstart/pi5-lifecycle.md#check-effective-authorization) selects a separate synthetic image with the AArch64 probe. It can repeat checks after a single estimator crash. The base trial command never selects this image.

## Local return by button or timeout

Use **only on a one-shot slot**. The diagnostic IFS `ifs-rpi5-multimedia-return.bin` starts a two-minute timer on every boot. Installing it as the default would cause repeated reboots on a healthy board. The standard images have no short-press handler or trial deadline.

Run the same command with `--profile movenet-button`. Wait for the prompt after the workload checks. Press the Pi 5 power button once for about half a second and release it. With `--profile movenet-timeout`, leave the button alone. Both profiles use the same IFS. A timeout cannot pass the button test. The timer starts on QNX after platform startup, before the host's two samples.

The [local script](../trial-return.sh) controls shutdown. The host checks readiness in QNX RAM, then only reads the debug UART. It requires the requested trigger, the original manager's zero exit, ordered service stops, endpoint checks, RP1 shutdown and the firmware return to Linux. If the connection fails, allow the board time to finish before intervening. A lost UART trace cannot count as a pass.

The timer helps when the host becomes unavailable while QNX is responsive. Early boot, a stalled OS or a failed shutdown can still require manual recovery. A [long hold forces power off](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#power-button) and skips orderly shutdown. Use it only as a last resort, never while Pi OS is writing the card. Release the button after power-off, then press briefly to start up. [Board evidence](../../../../docs/verification/pi5-bring-up.md#local-return-by-button-or-timeout)

## If a trial fails

If pairing fails, the host has not uploaded the image or requested a reboot. Save the error and the UTC evidence directory. Retry with `--check` before attempting a deployment.

Leave the probe connected after `Booting Linux`. The host reads through the [boot traffic](../../../../docs/verification/pi5-bring-up.md#closing-com5-during-uart-traffic), verifies the new Pi OS boot over SSH, then waits for half a second of quiet before closing the port. The `Closing UART` message confirms that the board returned. The final `PASS: Pi OS` line and `result.txt` confirm the whole trial, including serial cleanup. With `--check`, wait for the command to exit successfully after pairing.

| Symptom | What to check |
| --- | --- |
| PowerShell startup timeout | Check that WSL can run `powershell.exe -NoProfile -Command '$PSVersionTable.PSVersion'`. The bridge has yet to request a port. |
| Access denied during port open | Close other serial terminals. Windows grants exclusive serial access. The PID in the error identifies the bridge making the attempt. Another process may hold the port. |
| UART still busy before close | Check the tail of `uart.log` for continuing output. Each wait for quiet allows 15 seconds of polling. Let the board settle before retrying. |
| Timeout opening, reading, writing or closing | Record the phase and Windows PID. Check `Get-Process -Id <PID>` in PowerShell before retrying. The Windows reader can outlive the WSL relay for a minute or more. If a reader has exited and COM5 still stalls, reconnect only the probe's USB cable, confirm its port number and run `--check` from Pi OS. Device Manager can show a healthy port during a stall. |
| Unexpected speed or missing challenge | From the pinned SSH session, check `stty -F /dev/ttyAMA10 -a` and `ps -t ttyAMA10 -o pid,comm`. Check the UART lead and the selected port. Leave any active serial session undisturbed. The raw bytes are in `uart.log`. |
| Pi OS reports `stty: /dev/ttyAMA10: Permission denied` after serial logout | Check `id`, `ls -l /dev/ttyAMA10` and `ps -t ttyAMA10 -o comm=` over pinned SSH. On the tested card, logout left the idle device at `root:tty` mode 0600. Only if the user belongs to `dialout` and the sole process is `agetty`, run `sudo udevadm trigger --settle --action=add /sys/class/tty/ttyAMA10` to reapply the installed rule. Verify `root:dialout` mode 0660 and retry `--check`. |

After a trial starts, inspect the last UART records before retrying. For standard profiles the host attempts orderly shutdown after a failed health check when it has identified the managed QNX shell. For the two local return profiles it leaves shutdown to the board. If the board hangs it needs a reset. After a reset, verify Linux with `--check`. If power was lost during a write, inspect the unmounted FAT partition and restore the complete trial file set before retrying. Replacing the image and manifest is not a power-loss-atomic transaction.

Use this for trusted development builds. A digest checks transfer integrity. This workflow does not authenticate release packages, promote an image, or test a watchdog.
