# Raspberry Pi 5 hardware and policy bring-up

[Verification status](../status.md)

The multimedia investigation follows the SDP 8.0.5 diagnostic and enforced boots through to successful physical probes. The [earlier synthetic deployment](#raspberry-pi-5-ifs-assembly-and-board-bring-up) used SDP 8.0.4. The [managed pipeline](pi5.md#managed-raspberry-pi-5-multimedia-pipeline) has separate runtime measurements.

## One-shot QNX boot from Raspberry Pi OS

**Preparing a new card?** Follow the [Pi OS installation and trial-slot guide](../quickstart/pi5-maintenance-card.md) before first boot. The results below describe the lab card.

On 24 December 2026 a Raspberry Pi 5 Model B Rev 1.1 booted QNX 8 once from a scratch SD card and returned to Raspberry Pi OS Lite 64-bit on the next ordinary reboot. The board used its installed 13 June 2025 EEPROM release (`5855b10b`, `BOOT_ORDER=0xf461`). The trial required no EEPROM changes or TFTP server.

The saved [`2026-12-24-raspios-trixie-arm64-lite.img.xz`](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24/) matched the [published SHA-256](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24/2026-12-24-raspios-trixie-arm64-lite.img.xz.sha256) `32c714792587ada27dc9fb56fce9fe6f5232705d2321635ee6866078427e8e34`. Both `/etc/rpi-issue` and `/boot/firmware/issue.txt` reported the 24 December 2026 reference image, pi-gen `ac7da68984dee90bee0e581a3dd2af067ec824bd`, stage 2.

The 32 GB card used an MBR partition table. Partition 1 held the normal Pi OS firmware and the selector. Partition 2 held the Linux root filesystem. Before first boot the operator removed the stock `resize` argument and masked `rpi-eeprom-update.service` on the kernel command line. After checking free sectors, the operator added a 512 MiB FAT32 partition 3 at sector 16777216, leaving room to grow Linux.

The build at `ce3e9ca20804b952b940c3a10b879fa83b542d00` used `//deploy/qnx/rpi5:image`, `--config=qnx-aarch64`, `--define=vision_logging=diagnostic` and SDP 8.0.5. The packed audit passed. Partition 3 held the [pinned boot files](../../deploy/qnx/rpi5/README.md#firmware-boot-files) including its own `config.txt` and `ifs-rpi5.bin` (SHA-256 `5d400c79442271a538dc86e89e314dc5be89b00128f52506133a009c429acc4f`). A read-only remount verified all eight files against the staging manifest.

The [firmware selector](https://www.raspberrypi.com/documentation/computers/config_txt.html#autoboot-txt) in `/boot/firmware/autoboot.txt` on partition 1 contained the following settings.

```ini
[all]
tryboot_a_b=1
boot_partition=1
[tryboot]
boot_partition=3
```

1. From Linux, `sudo reboot '0 tryboot'` requested one trial. The debug UART recorded `TRYBOOT_A_B_MODE`, selection of partition 3 and the load of `ifs-rpi5.bin`.
2. QNX enabled immutable policy `3487152093` before Launch Manager started. FullVision activated in 27 ms and all four Alive monitors reported OK. With synthetic NV12 frames, dummy inference and genuine S-CORE LoLa shared memory, the viewer produced a PPM and logged overlays advancing from sequence 1180 to 1429 in one camera epoch.
3. After SIGTERM to Launch Manager, the Off transition completed and the manager exited with status 0. The QNX serial command `shutdown -S reboot` returned to partition 1. Linux reported `partition=1` and `tryboot=0` under `/proc/device-tree/chosen/bootloader/`. The selector and EEPROM version were unchanged.

This run verifies one-shot selection and orderly return. A hung candidate still needs a reset. These trials cover attended testing. They do not establish automatic reset on a hang or permanent promotion.

### Upload to Raspberry Pi OS over SFTP

After the boot trial, the maintenance OS accepted SSH and SFTP for one local account from the development IPv4 subnet. The client used a dedicated Ed25519 key and pinned the server public key obtained over the debug UART. The effective OpenSSH configuration required public-key authentication and disabled root login, password and keyboard-interactive authentication, and forwarding. A connection without a key was rejected with only public-key authentication offered.

The WSL client uploaded all eight boot files and their SHA-256 manifest to a private temporary directory in Pi RAM in 3.8 seconds. The Pi verified the manifest against the host digest and checked all eight files, including the 39,549,980-byte synthetic IFS. The client removed the test copies. SSH and SFTP worked again with the same host key after a normal Linux reboot. The selector remained unchanged, with partition 1 active and the trial flag clear.

The transfer-only test left the QNX partition and its SSH policy unchanged.

### Automated deployment and return

On 24 December 2026 the [WSL deployment command](../../deploy/qnx/rpi5/tryboot/README.md) completed two round trips on the same board. The second run used a longer observation window. The enforced synthetic target was built with QNX SDP 8.0.5 and diagnostic logging. Its 39,549,980-byte IFS had SHA-256 `a3c474c2a45043f3c049110d698739373e76354cfac246b9e1a576e59c03303c`, distinct from the original manual trial even though the file sizes matched.

The Pi rejected a wrong card ID and an incorrect upload digest before writing the slot. For each accepted deployment the workstation matched SSH and the UART, uploaded the IFS by SFTP and checked the installer’s read-only verification result before observing firmware select partition 3. QNX enabled immutable policy `3487152093`. Both runs reached FullVision with all four Alive monitors OK, a nonempty PPM and advancing overlays over genuine S-CORE LoLa shared memory.

| Run | Overlay sequences within one camera and estimator epoch | Optional QNX Ethernet |
| --- | --- | --- |
| Initial short check | 188 to 223 | Shutdown interrupted the pending IPv4 wait with status 143. |
| Repeat with 15 seconds between samples | 186 to 645 | IPv4 and interface configuration completed before shutdown. |

Launch Manager exited with status zero on both runs. Each ordinary reboot returned to partition 1. Pinned SSH confirmed a fresh Linux boot ID, the unchanged selector and `tryboot=0`. After the second return an independent read-only mount verified the new IFS, fixed assets and manifest on partition 3. The tests did not promote the image or change the QNX SSH policy.

A third synthetic deployment on 24 December used another 39,549,980-byte build with SHA-256 `05c8902787bbe4c0720e8c69fd1b091266a462fc0ff2f36e3cda57534f34410d`. All four Alive checks passed, overlays advanced from 186 to 634, Ethernet configuration completed and the normal reboot returned to Pi OS. The first multimedia test started from that same Linux boot.

### Headless MoveNet deployment and return

On 24 December 2026 two `--profile movenet-headless` trials used the same audited `//deploy/qnx/rpi5:multimedia_image` with QNX SDP 8.0.5 and diagnostic logging. The 86,026,104-byte IFS had SHA-256 `2c168d02849e4942b45042d9bb19408b787219bf8a7213ce887ba9a34beca87a`. A third run at 21:51:42 UTC used a fresh build of the same size with SHA-256 `59f9972466d19d470230356ec4c9031954a6bc9e2630bca318b4a43113571413`. All three runs verified the remounted partition 3, loaded that IFS size and activated immutable policy `3487152093`.

All three runs reached FullVision with all four Alive monitors OK over the observation interval. Camera, estimator and viewer communicated through genuine S-CORE LoLa shared memory. The IMX708 opened unit 2 at 1536 × 864 NV12 and 30 FPS. Both strides were 1536 bytes and the UV offset was 1,327,104 bytes. The four camera statistics windows on each boot reported zero driver drops, cadence gaps and publication drops. MoveNet used a 192-pixel long edge and one thread.

| UTC start | Camera | Published MoveNet result | Viewer | Screen post |
| --- | --- | --- | --- | --- |
| 21:28:08 | 128 → 593 | 124 → 591 | 128 → 594 | 128 → 595 |
| 21:30:45 | 133 → 600 | 129 → 598 | 134 → 601 | 134 → 602 |
| 21:51:42 | 130 → 595 | 127 → 591 | 130 → 596 | 131 → 597 |

Each column shows the source frame sequence at two reads about 15 seconds apart. The reads were sequential, so the latest sequence can differ by stream. The camera and estimator epochs stayed stable within each run. All six sampled results reported zero people and the viewer logged raw video. The operator confirmed that the scene was empty on the third run. Positive person detection and visible overlays still need a separate trial.

Pi OS reported both HDMI ports disconnected. QNX Screen still reported a 1024 × 600 surface with 768 × 432 buffers and successful posts. The separate `--profile movenet --check` rejected this setup before upload. Visible HDMI output through this boot path remains unverified.

All three runs completed optional Ethernet configuration. Launch Manager exited with status zero. Sensor, I²C4, I²C6, Screen and DRM exited in order and the device endpoints disappeared. Firmware selected partition 1 on each normal reboot. Pinned SSH confirmed a fresh Linux boot ID, the unchanged selector and `tryboot=0` each time.

### Debug Probe reconnects and COM5

On 25 December 2026 the lab used WSL, Windows PowerShell 5.1 and Microsoft's `usbser` driver (10.0.26100.10248) with a Raspberry Pi Debug Probe on COM5. Two different failures had prevented SSH-to-UART pairing.

**Baud rate change.** On Pi OS with Linux 6.18.65 and util-linux 2.41.5, the kernel specified `console=ttyAMA10,115200`. The serial login service ran `agetty --keep-baud 115200,57600,38400,9600`. We sampled `TIOCGICOUNT` and the live terminal speed over SSH while leaving the UART lead connected and the Pi powered. The Linux boot ID and getty PID stayed the same throughout.

| UTC | Action | Cumulative UART BREAKs | Pi transmit rate |
| --- | --- | --- | --- |
| 22:35–22:36 | Pair after eight hours idle, then open, pair and close 12 times | 0 | 115200 |
| 22:37:14–20 | Disconnect and reconnect only the probe's USB cable | 2 | 115200 |
| 22:38:00–08 | Repeat the USB disconnect and reconnect | 4 | 57600 |
| 22:38:20 | Original `--check` on `03d9252` opened COM5 at 115200 and timed out with 62 garbled bytes | 4 | 57600 |
| 22:40:03 | Updated `--check` restored the configured rate and paired successfully | 4 | 115200 |

The receive count increased by four. Framing, overrun and parity counts stayed at zero. Hardware and software flow control were off. The observed sequence fits the [PL011 driver](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/drivers/tty/serial/amba-pl011.c#L350-L378) and [serial SysRq handling](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/include/linux/serial_core.h#L1310-L1329) consuming the first BREAK of a pair. With these terminal settings, [agetty handles a NUL](https://github.com/util-linux/util-linux/blob/v2.41.5/term-utils/agetty.c#L2243-L2252) by [selecting the next speed](https://github.com/util-linux/util-linux/blob/v2.41.5/term-utils/agetty.c#L2114-L2133). With `--keep-baud`, its first explicit choice repeats 115200. The next is 57600. The earlier failed challenge at 14:11:50 produced 61 garbled bytes after USB removals at 11:04 and 14:01. We have no BREAK counters from that boot.

**Windows access and timeouts.** At 10:58–11:02, two bridge timeouts and two access denials left empty UART logs. The original bridge had no separate open acknowledgement. We reproduced [access denial](https://learn.microsoft.com/en-us/dotnet/api/system.io.ports.serialport.open?view=netframework-4.8.1) by deliberately opening COM5 from a second reader. The first reader still paired. After it closed, the next reader opened normally. A 20-second sleep in the original reader also released the port after timeout cleanup. The persistent failure remains unexplained. No matching USB removal preceded those errors in the Windows Kernel-PnP log.

The [updated bridge](../../deploy/qnx/rpi5/tryboot/console.py) passed ten consecutive open, pair and close cycles. Separate 20-second delays injected before open, during a read and before disposal each produced the corresponding timeout. COM5 reopened after each one. These sleeps exercise process cleanup. They do not reproduce a stalled driver.

**Boot regression.** At 22:42:50 and 22:43:54 UTC we verified the existing `59f99724…` MoveNet slot read-only and booted it once per run. Each reader stayed open from pairing through QNX startup, headless IMX708 and MoveNet progress over LoLa shared memory, four healthy Alive monitors, ordered shutdown and the Linux boot banner. Each run returned to a fresh Pi OS boot on partition 1 with `tryboot=0` and the selector unchanged. A final `--check` paired at 115200. No Windows driver, power policy, probe firmware or persistent Pi settings changed.

**Windows close and open stalls.** Later that evening we saw the access failure again without a USB removal. A headless trial started at 22:58:29 UTC and reached the Linux boot banner after clean multimedia shutdown. The updated bridge reported a close timeout for Windows PID 27780. Although the WSL side had exited, that PID was still present when Windows denied another open at 22:59:48. Pi OS reported a fresh boot at 115200 with no BREAK, framing, parity or overrun errors.

The original bridge on `03d9252` paired again at 23:00:10. Its Windows PID 26696 remained visible with one thread until 23:01:11, long after the WSL command returned. Another attempt at 23:02:52 timed out before pairing. At 23:03:52, after that reader disappeared, a standalone Windows PowerShell process spent over two minutes in `SerialPort.Open()` without reaching the first read. Device Manager still reported the probe present with problem code zero. Sending a UART marker from Pi OS did not unblock the open.

These observations distinguish a Windows open or close stall from Pi OS login speed changes. Ending the WSL relay does not guarantee immediate release on Windows. The evidence does not establish which USB or serial component stalled, or prove that every access denial had the same cause.

#### Closing COM5 during UART traffic

On 26 December 2026 we reproduced the stall on the running maintenance OS without booting QNX. A temporary harness timed the [bridge](../../deploy/qnx/rpi5/tryboot/console.py) with a Windows stopwatch around `SerialPort.Dispose()`. It let the reader exit on its own beyond the runner's usual four-second close limit. Three idle open, pair and close cycles took 8–10 ms each in disposal.

After pairing, an unprivileged SSH session wrote a start marker, 213 lines of 64 ASCII characters and an end marker to `/dev/ttyAMA10`, then waited for transmission to finish. The host closed COM5 about 100 ms after reading the first part of the burst. At 16:17:08 UTC, disposal took 30.006 seconds. Pi OS stayed at 115200 with no new BREAK, framing, parity or overrun errors.

The next reader paired and read through the end marker. Despite another 350 ms of quiet, disposal took 60.013 seconds. A concurrent open received access denied. After that reader exited, a new open stalled for over two minutes until USB disconnection. The [Framework close path](https://github.com/microsoft/referencesource/blob/main/System/sys/system/IO/ports/SerialStream.cs#L790-L859) includes several operations. Timing disposal alone cannot identify the blocked operation or assign the fault to the driver or probe firmware.

Reconnecting the probe produced two more BREAKs and changed the login console to 57600. The existing preflight restored 115200 and paired. From this fresh connection, we ran 24 more cycles with the same burst, varying the delay before draining from zero to 515 ms in 103 ms steps. The new reader polled every 100 ms until half a second passed without input. Every log contained the full payload, every process exited successfully and disposal took 2–9 ms (median 3 ms). This tests prevention. Waiting for quiet did not recover an already stalled connection.

We then exercised the headless [Lifecycle observer](../quickstart/pi5-lifecycle.md) with the existing `59f99724…` MoveNet image. We verified the slot read-only before each one-shot boot. An initial harness run misread the SSH acknowledgement after requesting reboot. We reconnected over UART, verified the Launch Manager identity, stopped the services and confirmed the return to Pi OS separately. We excluded that run and corrected the temporary harness.

| UTC start | Bytes read after the Linux banner exchange | More bytes read after SSH returned | Windows disposal |
| --- | ---: | ---: | ---: |
| 16:24:58 | 39,192 | 199 | 4 ms |
| 16:26:23 | 42,133 | 199 | 4 ms |
| 16:27:33 | 39,001 | 199 | 4 ms |

All three runs kept one COM5 handle across both reboots. They verified FullVision, four healthy Alive monitors, three S-CORE LoLa shared-memory subscriptions, advancing IMX708 and MoveNet sequences, orderly service shutdown and a fresh Pi OS boot on partition 1 with the selector unchanged and `tryboot=0`. The bridge read the initial burst in 4.64–4.95 seconds including the quiet interval. Separate `--check` sessions after the second and third runs paired and closed successfully.

The final run counted every raw byte, including standalone carriage returns, when checking for quiet. Six additional Pi OS burst tests with that refinement passed with disposal times of 2–8 ms. We made no Windows driver, power policy or probe firmware changes.

### Local return by button or timeout

On 25 December 2026 the Pi 5 Model B Rev 1.1 ran the [diagnostic MoveNet image](../../deploy/qnx/rpi5/tryboot/README.md#local-return-by-button-or-timeout) headlessly with immutable policy `3487152093`, the ordinary BSP `wdtkick` and genuine S-CORE LoLa shared memory. The Pi OS device tree identified the [active-low power key](https://github.com/raspberrypi/linux/blob/rpi-6.18.y/arch/arm64/boot/dts/broadcom/bcm2712-rpi-5-b.dts#L2459-L2469) as BCM2712 GPIO20, key code 116, with 50 ms debounce. The [BSP register definitions](https://github.com/qnx/bsp_raspberrypi-bcm2712-rpi5/blob/573dda1a1ca387551e5413eeb84db5a4721e5ce3/src/hardware/startup/boards/bcm/bcm2712/rpi5/board.h#L69-L82) locate the controller at `0x107d508500`. The [reader](../../deploy/qnx/rpi5/trial_button.cpp) maps the direction and data registers read-only and requires stable idle, press and release.

| UTC start | Trigger and elapsed time on QNX | IMX708 | MoveNet | Viewer | Screen posts |
| --- | --- | --- | --- | --- | --- |
| 14:21:18 | Physical short press, 41,128 ms | 135 → 613 | 132 → 610 | 135 → 614 | 136 → 614 |
| 14:23:08 | Local timeout, 120,009 ms | 132 → 611 | 129 → 607 | 132 → 612 | 133 → 612 |

Both trials reached FullVision with four healthy Alive monitors. Screen posted at 1024 × 600 with no HDMI display connected. The board stopped Launch Manager with status zero, then Sensor, I²C4, I²C6, Screen and DRM, checked that the endpoints had disappeared and issued `shutdown -S reboot`. No host shutdown command was sent. The debug probe remained attached. The board remained responsive. Kernel hangs and physical cable removal remain untested.

The first image had SHA-256 `ad388c9f2a78567d6a37a6c2f7b558959d8d751f08ab75c13f06f0826b19471c`. Two concurrent startup messages interleaved on UART, so the automated readiness check failed. A second passive capture recorded the physical button event and complete return. Pinned SSH confirmed a fresh Pi OS boot on partition 1 with the unchanged selector and cleared trial flag. The second image, SHA-256 `5f3cdee4fa0b7f08572c8dc5464198c02088e5e5494fedbdf6869e9daf3b4ed1`, recorded readiness in a root-only RAM file. The timeout run passed automatically, including the fresh Pi OS boot, selector and cleared trial flag checks. The physical button test predates this readiness change.

At 14:26:12 UTC the host restored the 24 December `59f99724…` ordinary MoveNet IFS to partition 3, checked the full digest on remount and ran the usual UART-managed headless trial. All four Alive checks passed, camera advanced from 135 to 617 and Screen posts advanced from 135 to 619. Orderly shutdown returned to a fresh Pi OS boot on partition 1.

### Physical Lifecycle observer

On 25 December 2026 UTC, two attended one-shot boots exercised the [workstation observer](../../tests/qnx/pi5.py) at `4868cf9` on this Pi 5. The first synthetic attempt timed out opening COM5 before upload. Reconnecting the Debug Probe USB cable restored pairing. The workstation then used the trial installer and UART runner with the already audited QNX 8.0.5 images below. It verified the SHA-256 before upload and from the trial slot. The second deployment restored the original MoveNet IFS.

| Start (UTC) | Profile and IFS SHA-256 | Observed progress over LoLa shared memory |
| --- | --- | --- |
| 23:10:19 | Synthetic, `347dd8d376b5164b4f16bb591716365468b38958b7f98233365bb1aabe830a6d` | Overlays 181 to 627 and nonempty PPM |
| 23:11:32 | Headless MoveNet, `59f9972466d19d470230356ec4c9031954a6bc9e2630bca318b4a43113571413` | IMX708 126 to 582, inference 122 to 578, viewer and 1024 × 600 Screen posts 126 to 583. Both samples showed zero people. |

Both boots activated immutable policy `3487152093` before Launch Manager and the serial shell. The observer matched the manager PID from the boot log and runtime file to the live process tree. All four managed roles started and reported ready once, with matching parent PIDs, executable paths, security types, real, effective and saved UID/GID pairs and zero reported supplementary groups. The estimator subscribed once to Camera and the viewer once each to Camera and Pose. FullVision and all four Alive checks passed.

Launch Manager exited with status zero on both trials. The live trial also stopped Sensor, I²C4, I²C6, Screen and DRM. Both returned to new Pi OS boots on partition 1 with `tryboot=0` and an unchanged selector. A final SSH and UART challenge passed at 115200. Replaying both serial captures also passed after extending the process parser to count rows with a dash in the security type column. These runs did not inject faults, probe effective authorization or verify HDMI scanout.

### Automated estimator crash on the trial card

On 26 December 2026 the [estimator crash trials](../quickstart/pi5-lifecycle.md#inject-one-estimator-crash) reused the two audited images in the preceding table. The workstation checked the saved SHA-256 digests in place of rebuilding during each trial. The installer checked the trial slot. Both workloads used immutable policy `3487152093` and genuine S-CORE LoLa shared memory. The separate AArch64 build and image audit for this change passed. Its multimedia output had a different digest and was not the image used for these trials.

At 10:41:37 UTC the synthetic test observed recovery and a clean manager exit, but Windows timed out closing COM5 after the Linux banner. The runner withheld the final pass. An independent pinned SSH preflight verified a fresh Pi OS boot with the trial flag clear and selector unchanged. A subsequent pairing matched but timed out on close, followed by a timeout opening COM5. The observer at `33d021d` passed a replay of the captured exchanges.

After reconnecting the Debug Probe USB cable, the following trials ran at `33d021d`. Each sent one SIGKILL to the verified estimator. Raw frame numbers are from the interval between fallback activation and the State Manager's single FullVision request.

| Start (UTC) | Workload | Estimator PID | Raw frames in fallback | New pose sequences | Viewer after recovery |
| --- | --- | --- | --- | --- | --- |
| 10:48:19 | Synthetic | 303122 → 704530 | 694 → 695 | 886 → 889 | Overlays 889 → 891 |
| 10:49:38 | Headless IMX708 and CPU MoveNet | 303123 → 1032211 | 645 → 646 | 853 → 855 | Raw 863 → 864, zero people |

In both trials Launch Manager reported an unexpected ready-process exit with wait status 9. The replacement reached Alive OK under its configured credentials and security type. The estimator epoch changed. The camera epoch, surviving PIDs and viewer subscription counts stayed unchanged. The live run confirmed successful MoveNet publications at sequences 862 and 865 with zero people. Visible HDMI output, pixel contents and detection of a stalled estimator were outside these trials.

Both runs passed through orderly shutdown and a fresh Pi OS boot on partition 1 with the selector unchanged and `tryboot=0`. The live trial stopped Sensor, I²C4, I²C6, Screen and DRM, leaving the original MoveNet IFS on partition 3.

### Automated estimator suspension on the trial card

On 26 December 2026 the Pi 5 Model B Rev 1.1 ran two [Alive Supervision trials](../quickstart/pi5-lifecycle.md#test-alive-supervision) with the observer at `981e08f`. Both reused the [audited images and SHA-256 digests](#physical-lifecycle-observer) from the startup trials, with QNX SDP 8.0.5, [BSP 0.3.0](../../deploy/qnx/rpi5/README.md), diagnostic logging, immutable policy `3487152093` and genuine S-CORE LoLa shared memory. The workstation verified each saved digest in place of rebuilding. The installer verified partition 3 after writing.

Each trial sent one SIGSTOP to the verified estimator and confirmed the PID still existed. Launch Manager logged zero indications at 26, 28, 30 and 32 seconds on the QNX clock. The fourth window exceeded the tolerance of three. Only the estimator expired. Launch Manager logged the forced stop of that PID and its exit with wait status 9. The State Manager requested FullVision once.

| Start (UTC) | Workload | Estimator PID | Raw frames before expiry | Raw frames in fallback | New poses | Viewer after recovery |
| --- | --- | --- | --- | --- | --- | --- |
| 11:36:20 | Synthetic | 303123 → 819219 | 772 → 773 | 949 → 950 | 1149 → 1152 | Overlays 1154 → 1156 |
| 11:37:49 | Headless IMX708 and CPU MoveNet | 303123 → 1146899 | 725 → 726 | 905 → 906 | 1128 → 1130 | Raw 1138 → 1139 |

The first pair of raw frames falls between the first missed window and expiry. The second falls between fallback activation and the recovery request. The camera epoch, surviving PIDs and viewer subscription counts stayed unchanged. Each replacement reached Alive OK under its configured identity and published poses under a new epoch. MoveNet reported zero people at sequences 1137 and 1139. These headless checks cover log and process evidence. HDMI output, pixel contents and a stall inside a running inference loop remain separate checks.

Both trials passed orderly shutdown and returned to fresh Pi OS boots on partition 1 with `tryboot=0` and the selector unchanged. The live trial stopped Sensor, I²C4, I²C6, Screen and DRM and left the original MoveNet IFS on partition 3.

### Automated estimator loop stall on the trial card

On 26 December 2026 the Pi 5 Model B Rev 1.1 ran the [loop-stall test](../quickstart/pi5-lifecycle.md#stall-the-estimator-loop) at `955894e` with QNX SDP 8.0.5, [BSP 0.3.0](../../deploy/qnx/rpi5/README.md), diagnostic logging, immutable policy `3487152093` and genuine S-CORE LoLa shared memory. The workstation checked the [same two audited images](#physical-lifecycle-observer) against their saved SHA-256 digests in place of rebuilding. The installer verified each image on partition 3.

The UART shell created a marker for the verified PID and estimator epoch, removed it after two seconds and confirmed the PID still existed. Each trial logged one `ESTIMATOR_STALL` before the first failed Alive window. The final pose from the original epoch preceded the stall in both log order and camera sequence. The viewer advanced during the stall and again during fallback. Only the estimator expired. Launch Manager terminated it after four empty windows and the State Manager requested FullVision once.

| Start (UTC) | Workload | Last old pose → blocked frame | Raw before expiry | Raw in fallback | Replacement PID | New poses |
| --- | --- | --- | --- | --- | --- | --- |
| 12:27:30 | Synthetic | 689 → 691 | 772 → 773 | 949 → 950 | 823313 | 1181 → 1184 |
| 12:29:01 | Headless IMX708 and CPU MoveNet | 646 → 648 | 725 → 726 | 905 → 906 | 1134609 | 1117 → 1119 |

The original estimator PID was 303121 on each independent boot. Both replacements reached Alive OK and published under new epochs. The camera epoch, surviving PIDs and viewer subscription counts stayed unchanged. Synthetic overlays resumed at sampled frames 1186 and 1188. The headless viewer reported raw frames 1126 and 1127. MoveNet published results with zero people at frames 1126 and 1129. The hook blocked before inference. These tests did not exercise a hang inside the model or verify visible HDMI output.

Both trials completed orderly shutdown and returned to fresh Pi OS boots on partition 1 with `tryboot=0` and an unchanged selector. The live trial stopped Sensor, I²C4, I²C6, Screen and DRM, leaving the original MoveNet IFS on partition 3.

### Automated camera crash on the trial card

On 26 December 2026 the Pi 5 Model B Rev 1.1 ran the [camera crash test](../quickstart/pi5-lifecycle.md#inject-one-camera-crash) with QNX SDP 8.0.5, [BSP 0.3.0](../../deploy/qnx/rpi5/README.md), diagnostic logging, immutable policy `3487152093` and genuine S-CORE LoLa shared memory. The workstation checked the [two saved IFS digests](#physical-lifecycle-observer) in place of rebuilding. The installer verified each write to partition 3. The observer at `19ab590` also passed replay of all three captures. The Sensor PID check was added after the synthetic run and applies only to the live profile.

Each boot received one SIGKILL directed at the verified camera provider. Launch Manager reported its unexpected exit with wait status 9 and the expected stop of the original estimator. Neither process failed Alive Supervision. The replacement camera supplied raw video in fallback. The State Manager requested FullVision once. Both replacements reached Alive OK with new PIDs and epochs. Launch Manager, the State Manager and viewer kept their PIDs. The viewer reported only its original Camera and Pose subscriptions.

| Start (UTC) | Workload | Camera PID | Estimator PID | Raw frames in fallback | New poses | Viewer after recovery |
| --- | --- | --- | --- | --- | --- | --- |
| 14:26:23 | Synthetic | 303121 → 675857 | 303124 → 708628 | 2 → 3 | 211 → 213 | Overlays 215 → 218 |
| 14:28:12 | Headless IMX708 and CPU MoveNet | 303122 → 1028114 | 303123 → 1060883 | 1 → 2 | 212 → 215 | Raw 223 → 224 |
| 14:31:05 | Headless repeat | 303123 → 1028113 | 303121 → 1060883 | 1 → 2 | 212 → 215 | Raw 223 → 224 |

On both live boots, `usr/bin/sensor` retained PID 630813 and type `rpi5_sensor_t` through the crash. The new camera process reopened unit 2 at 1536 × 864 and 30 frames/s. The NV12 strides were both 1536 bytes and the UV offset was 1327104 bytes before and after each crash. MoveNet published zero-person results for frames 225 and 227 on the first run and 222 and 224 on the repeat. These runs show that capture resumed after one abrupt client exit per boot. They did not measure resource leakage across repeated crashes or verify HDMI output.

All three boots completed orderly QNX shutdown. Both live boots stopped Sensor, I²C4, I²C6, Screen and DRM. The first live run reached the Linux banner but the Windows bridge [timed out closing COM5](#debug-probe-reconnects-and-com5). The runner failed that trial. A separate pinned SSH check confirmed a fresh Pi OS boot. A pairing check also timed out on close. After reconnecting only the Debug Probe USB cable, the repeat passed end to end. Both successful runs verified fresh Pi OS boots on partition 1 with `tryboot=0` and an unchanged selector. Partition 3 retained the original MoveNet IFS.

#### Matching publications after a camera crash

On 26 December 2026 the observer at `9bbfc02` checked individual frame identities on two more boots of the same Pi 5. Both used the [saved QNX 8.0.5 images](#physical-lifecycle-observer), BSP 0.3.0, immutable policy `3487152093`, diagnostic logging and genuine S-CORE LoLa shared memory. The workstation verified the saved SHA-256 digests in place of rebuilding and the installer checked each write. Each boot received one camera-provider SIGKILL.

| Start (UTC) | Workload | Camera PID | Estimator PID | Matched fallback frames | Matched FullVision output |
| --- | --- | --- | --- | --- | --- |
| 15:10:28 | Synthetic | 303121 → 675857 | 303123 → 708627 | 1, 2 | Overlays 215 and 218 each had a matching camera frame and pose. |
| 15:11:45 | Headless IMX708 and CPU MoveNet | 303122 → 1028112 | 307216 → 1060882 | 1, 2 | The viewer logged raw frames 220 and 221. MoveNet reported zero people on 220 and 222. Both results matched camera and pose publications. |

Both producers changed epochs. The viewer retained its PID and subscriptions. The IMX708 reopened on Sensor PID 630813 with the original mode and layout. Both runs passed orderly shutdown, serial close and return to Pi OS on partition 1 with a fresh boot ID, `tryboot=0` and an unchanged selector. These samples verify frame identity at the application boundaries. HDMI output and pixel contents were unobserved.

### Automated camera suspension on the trial card

On 26 December 2026 the Pi 5 Model B Rev 1.1 ran the [camera suspension test](../quickstart/pi5-lifecycle.md#suspend-the-camera-provider) with QNX SDP 8.0.5, [BSP 0.3.0](../../deploy/qnx/rpi5/README.md), diagnostic logging, immutable policy `3487152093` and genuine S-CORE LoLa shared memory. The workstation verified the [saved IFS digests](#physical-lifecycle-observer) in place of rebuilding and the installer verified each write to partition 3.

The observer at `c7f10ef` passed replay of all three captures. The repeat ran that commit directly. The first two runs preceded the final checks for a positive last frame number and a first resumed frame before the FullVision request.

The workstation sent one SIGSTOP to the verified camera provider and checked that its PID still existed. The viewer logged one `CAMERA_OFFLINE` after the last frame from the old epoch. Only the camera missed Alive reports. Launch Manager recorded empty windows at 26, 28, 30 and 32 seconds on the QNX clock. On the fourth it reported expiry, forced the original camera to exit with wait status 9 and stopped the healthy estimator for fallback. The State Manager requested FullVision once. Both producers changed PIDs and epochs. The viewer retained its PID and both subscriptions.

| Start (UTC) | Workload | Camera PID | Estimator PID | Last old → first new viewer frame | Fallback raw frames | Recovered viewer |
| --- | --- | --- | --- | --- | --- | --- |
| 15:56:05 | Synthetic | 303123 → 790546 | 303122 → 839699 | 674 → 1 | 2 → 3 | Overlays 220 → 222 |
| 15:57:37 | Headless IMX708 and CPU MoveNet | 303121 → 1142800 | 307216 → 1175569 | 650 → 1 | 1 → 2 | Raw 215 → 216 |
| 16:00:40 | Headless repeat | 303121 → 1142801 | 303123 → 1175571 | 650 → 1 | 1 → 2 | Raw 214 → 215 |

On the synthetic boot the first replacement frame reached the viewer just before the fallback announcement. The next two frames confirmed progress during fallback. Both sampled overlays matched their camera and pose publications. On both live boots the replacement reopened IMX708 unit 2 on Sensor PID 630813 at 1536 × 864 and 30 frames/s with unchanged NV12 layout. MoveNet published zero-person results for frames 215 and 217 on the first run and 214 and 217 on the repeat. The offline diagnostic confirms the viewer ran its clear path. The headless test cannot establish when a physical display went blank.

The synthetic trial passed end to end. Both live trials passed the observer checks and stopped Launch Manager, Sensor, I²C4, I²C6, Screen and DRM. Windows [timed out closing COM5](#debug-probe-reconnects-and-com5) after each Linux banner, so the runner failed both trials. After each live trial the Windows reader eventually exited. A separate pairing check matched the UART and again timed out on close each time. Reconnecting only the Debug Probe USB cable allowed another trial but did not prevent the second close timeout. Separate pinned SSH checks confirmed a fresh Pi OS boot on partition 1 with `tryboot=0` and an unchanged selector after each trial.

### Automated viewer crash on the trial card

On 26 December 2026 the Pi 5 Model B Rev 1.1 ran the [viewer crash test](../quickstart/pi5-lifecycle.md#inject-one-viewer-crash) on QNX SDP 8.0.5 with BSP 0.3.0, diagnostic logging, immutable policy `3487152093` and genuine S-CORE LoLa shared memory. The workstation verified the [saved IFS digests](#physical-lifecycle-observer) in place of rebuilding. The installer verified each write to partition 3.

The workstation sent one SIGKILL to the verified viewer per boot. Launch Manager reported an unexpected viewer exit with wait status 9 and an expected stop of the estimator. No Alive monitor failed. The replacement viewer subscribed to Camera in fallback and to Pose when the estimator returned. The State Manager requested FullVision once. Both replacements reached Alive OK. Launch Manager, the State Manager and camera kept their PIDs. The camera epoch stayed the same and the estimator epoch changed.

| Start (UTC) | Workload | Viewer PID | Estimator PID | Fallback raw frames | Recovered viewer |
| --- | --- | --- | --- | --- | --- |
| 17:23:01 | Synthetic | 303124 → 675857 | 303121 → 708628 | 681 → 682 | Overlays 895 → 898 |
| 17:24:27 | Headless IMX708 and CPU MoveNet | 303123 → 1052691 | 303124 → 1085460 | 659 → 660 | Raw 883 → 884 |
| 17:27:16 | Headless repeat | 303124 → 1069074 | 303122 → 1101844 | 666 → 667 | Raw 888 → 889 |

Both synthetic overlays matched their camera and pose publications. On the live boots MoveNet reported zero people on frames 885 and 887, then 889 and 891 on the repeat. Each sampled result matched a camera frame and pose. Both replacement viewers opened 768 × 432 buffers on a 1024 × 600 surface on the original Screen server, PID 491546.

| Headless run | Screen posts before SIGKILL | Posts in fallback | Posts after FullVision |
| --- | --- | --- | --- |
| First | 650 → 651 | 658 → 659 | 921 → 922 |
| Repeat | 650 → 651 | 666 → 667 | 926 → 927 |

The first live run checked window creation, camera epoch and advancing Screen sequences and timestamps. The repeat added a lookup of each sampled post by camera epoch and sequence. All six had a matching camera publication and viewer record. The Screen worker and viewer loop run independently, so their separately sampled frame numbers can differ. These trials did not check visible HDMI output, pixel contents or resource usage across repeated crashes on one boot.

The final observer at `d1ac4a5` passed replay of the synthetic trial and the headless repeat. The first live capture predates the queries that match Screen posts to individual frames.

All three runs passed orderly shutdown and COM5 close. Both live runs stopped Sensor, I²C4, I²C6, Screen and DRM. Pinned SSH confirmed a fresh Pi OS boot on partition 1 with `tryboot=0` and the selector unchanged after each trial.

### Automated viewer suspension on the trial card

On 26 December 2026 the Pi 5 Model B Rev 1.1 ran the [viewer suspension test](../quickstart/pi5-lifecycle.md#suspend-the-viewer) with the observer at `00da948`. Both trials used QNX SDP 8.0.5, BSP 0.3.0, immutable policy `3487152093`, diagnostic logging and genuine S-CORE LoLa shared memory. The workstation checked the [saved IFS digests](#physical-lifecycle-observer) before upload and the installer verified each write to partition 3.

The workstation sent one SIGSTOP per boot and confirmed that the viewer PID still existed. Only the viewer missed Alive reports. Launch Manager recorded empty windows at 26, 28, 30 and 32 seconds on the QNX clock. On the fourth it reported `EXPIRED`, forced the viewer to exit with wait status 9 and stopped the original estimator as expected.

From the first failed window to the viewer exit, the log contained no `RAW`, `OVERLAY` or `SCREEN_POST_NS` records. The last two poses before expiry matched frames from the original camera within that interval.

| Start (UTC) | Workload | Matched frames before expiry | Viewer PID | Estimator PID | Fallback raw frames | Recovered viewer |
| --- | --- | --- | --- | --- | --- | --- |
| 20:03:51 | Synthetic | 943 → 946 | 307219 → 790546 | 307218 → 839699 | 951 → 952 | Overlays 1170 → 1172 |
| 20:05:29 | Headless IMX708 and CPU MoveNet | 899 → 901 | 303124 → 1183763 | 303123 → 1216532 | 907 → 908 | Raw 1131 → 1132 |

Both replacement viewers subscribed to Camera and Pose. The camera, Launch Manager and State Manager kept their PIDs. The camera epoch stayed the same. The State Manager requested FullVision once, and the new estimator published under a fresh epoch. Both replacements reached Alive OK.

On the headless boot the new viewer opened a window on the original Screen server, PID 491546. Both windows used 768 × 432 buffers on a 1024 × 600 surface. Screen posts matched camera and viewer records for frames 641 and 642 before suspension, 906 and 907 in fallback, and 1187 and 1188 after FullVision returned. MoveNet reported zero people on frames 1130 and 1133. The headless trial did not check visible HDMI output during the pause or after recovery.

Both trials passed orderly shutdown and COM5 close. The live trial also stopped Sensor, I²C4, I²C6, Screen and DRM. Pinned SSH confirmed a fresh Pi OS boot on partition 1 with `tryboot=0` and the selector unchanged after each trial.

### Automated State Manager suspension on the trial card

On 26 December 2026 UTC the Pi 5 Model B Rev 1.1 ran the [State Manager suspension test](../quickstart/pi5-lifecycle.md#suspend-the-vision-state-manager) with the observer at `6423c1d`. Both trials used QNX SDP 8.0.5, BSP 0.3.0, immutable policy `3487152093`, diagnostic logging and genuine S-CORE LoLa shared memory. The workstation verified the [saved IFS digests](#physical-lifecycle-observer) before upload and the installer checked each write to partition 3.

The workstation sent one SIGSTOP to the verified Vision State Manager and checked that its PID still existed. Only that application missed Alive reports. Launch Manager recorded four empty windows at 26, 28, 30 and 32 seconds on the QNX clock. Between the first failed window and expiry, the synthetic viewer rendered overlays matching the original camera and estimator. On the live boot, the viewer and estimator advanced independently on the original camera stream. Each sampled frame and pose matched its source publication.

| Start (UTC) | Workload | Viewer before expiry | Pose source frames before expiry | State Manager PID | Estimator PID | Raw in fallback | Viewer after recovery |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 23:40:54 | Synthetic | Overlays 943 → 945 | 943 → 945 | 303121 → 790545 | 303123 → 823315 | 967 → 968 | Overlays 1158 → 1160 |
| 23:42:26 | Headless IMX708 and CPU MoveNet | Raw 903 → 904 | 898 → 901 | 303122 → 1101842 | 303124 → 1150996 | 907 → 908 | Raw 1150 → 1151 |

On both boots Launch Manager forced the expired State Manager to exit with wait status 9 and logged an expected stop of the estimator. The new State Manager reported ready, observed `fallback_run_target recovery` and logged `RECOVERY_REQUEST FullVision 1` about three seconds later. The new estimator started after that request, subscribed to Camera and published under a fresh epoch. Both replacements reached Alive OK. Launch Manager, camera and viewer kept their PIDs. The camera epoch and the viewer's two subscriptions stayed unchanged.

MoveNet reported zero people on frames 1150 and 1152 after recovery. The headless test did not verify HDMI output. Each boot exercised one recovery request. [Repeated estimator crashes](#estimator-recovery-budget-on-the-trial-card) tested exhaustion separately.

Both trials passed orderly shutdown and COM5 close. The live trial also stopped Sensor, I²C4, I²C6, Screen and DRM. Pinned SSH confirmed a fresh Pi OS boot on partition 1 with `tryboot=0` and the selector unchanged after each trial.

### Estimator recovery budget on the trial card

On 27 December 2026 the Pi 5 Model B Rev 1.1 ran the [five-crash scenario](../quickstart/pi5-lifecycle.md#exhaust-the-recovery-budget) with QNX SDP 8.0.5, BSP 0.3.0, immutable policy `3487152093`, diagnostic logging and genuine S-CORE LoLa shared memory. The workstation checked the [two saved IFS digests](#physical-lifecycle-observer) before upload. The installer verified each write to partition 3.

An initial synthetic run at 10:30:10 UTC recovered four times and reported raw frames 1808 to 1931 after the fifth exit. The observer then gained a third sample to catch a viewer that stops partway through the wait. The following two runs used that observer at `4b21e4b`. The headless IMX708 and CPU MoveNet run began at 10:32:40 UTC and the synthetic repeat at 10:34:52 UTC.

On the two final boots the workstation sent SIGKILL to five successive verified estimators, starting with PID 303123 on each boot. Launch Manager recorded an unexpected exit with wait status 9 each time. No Alive monitor failed. Within each boot the State Manager kept PID 303122 and made exactly four FullVision requests. Each replacement reported ready, reached Alive OK, subscribed once to Camera and published under a new epoch.

| Request | Synthetic estimator PID | Matched overlay frames | Live estimator PID | Matched MoveNet frames |
| --- | --- | --- | --- | --- |
| 1 | 720915 | 931 → 933 | 1048595 | 908 → 911 |
| 2 | 987155 | 1200 → 1203 | 1331219 | 1193 → 1195 |
| 3 | 1253395 | 1470 → 1472 | 1613843 | 1476 → 1479 |
| 4 | 1519635 | 1743 → 1745 | 1896467 | 1758 → 1761 |

The viewer advanced on raw video during each fallback. After each recovery the sampled synthetic overlays matched the camera and pose publications. Each sampled MoveNet result also matched its own frame and pose. All eight results reported zero people, so the live viewer continued showing raw video.

After the fifth exit, the State Manager logged `RECOVERY_EXHAUSTED`. The observer waited four seconds between the first and second pairs of raw frames, then another half second before sampling the third pair. All six frames matched camera publications after exhaustion on each boot.

| Workload | First pair | After the recovery delay | Final pair |
| --- | --- | --- | --- |
| Headless IMX708 and CPU MoveNet | 1823 → 1824 | 1948 → 1949 | 1968 → 1969 |
| Synthetic | 1804 → 1805 | 1926 → 1927 | 1946 → 1947 |

Neither run showed a fifth request, a sixth estimator start or further pose or inference output during observation. The final process tree showed the original camera, viewer and State Manager under the original Launch Manager. The viewer retained both subscriptions and the camera epoch stayed unchanged. The test did not check visible HDMI output or long-term resource usage.

All three trials completed orderly shutdown, returned to fresh Pi OS boots on partition 1 with `tryboot=0` and the selector unchanged, and closed COM5 cleanly. The live trial also stopped Sensor, I²C4, I²C6, Screen and DRM.

### Effective authorization on the trial card

On 27 December 2026 at 22:44:43 UTC the physical Pi 5 ran the [authorization trial](../quickstart/pi5-lifecycle.md#check-effective-authorization) with `--profile synthetic --authorization --kill-estimator` at `cdde636`. The test used QNX SDP 8.0.5, diagnostic logging, genuine S-CORE LoLa shared memory and immutable policy `3487152093`. The AArch64 test IFS had SHA-256 `1f9c98f830a7d1c49bd799495e712413641f625484a136e9d42c9ddc93beaa32`. The workstation reused the audited Bazel output after checking its digest. The installer verified the image on partition 3. All QNX operations used the debug UART.

| Phase | Allowed | Expected denials | Overlay sequence |
| --- | ---: | ---: | --- |
| FullVision before the fault | 9 | 60 | 668 to 1393 |
| FullVision after estimator recovery | 5 | 9 | 1686 to 1963 |

The counts cover 83 foreground probe invocations. Each reported the expected non-root UID, GID, zero supplementary groups and security type. The two channel servers and four isolated providers ran separately. Each exited cleanly after the observer checked its PID, type and executable.

- With the same UID and GID, the development type registered a test path and connected to a live development channel. The camera type failed both operations and could not transition to the development type. These checks passed in both phases.
- The State Manager, camera and estimator respectively discovered Camera, Pose and Status but failed to open the corresponding shared memory. The viewer received Status. The control role read FullVision before and after the camera's three rejected Control connections. Rejection occurred before the RawVision, FullVision or Off method call. These results repeated after recovery.
- Before the crash, camera and DataRouter could not register each other's test endpoints. Unix checks covered file creation, write access, deletion and signal zero. The viewer could create its test file and check its own process. None of the six tested roles could signal Launch Manager.
- On isolated IDs 50004 and 50005 the viewer received Camera and Pose from the expected owners. With the two provider identities swapped, both offers succeeded and discovery still worked. The viewer rejected the shared-memory owner in each case. This checks provider validation at the proxy. The binding still permits the foreign offer.

Launch Manager PID 270351 retained the camera, viewer and State Manager. Estimator PID 303123 exited with wait status 9. The viewer reported raw frames 1454 and 1455 during fallback. Replacement PID 4337683 published under a new epoch on the same camera stream and overlays advanced from 1643 to 1645 before the second probe phase. Launch Manager exited with status zero and the board returned to Pi OS on partition 1 with the selector unchanged and `tryboot=0`. COM5 closed cleanly.

At 22:46:44 UTC a second trial restored the [ordinary synthetic image](#physical-lifecycle-observer) to partition 3. Its digest matched the previous build. The audit confirmed that it contained no authorization probe. The same policy was active, all four roles passed the identity and Alive checks, overlays advanced from 179 to 616 and the board returned to Pi OS with a clean UART close.

The authorization result covers the synthetic test image. QNX SSH, multimedia-specific permissions, successful operator-initiated transitions and remote diagnostics remain outside the measured scope.

### Direct OpenSOVD from the host

On 30 December 2026 at 00:20:19 UTC the [attended HTTP trial](../quickstart/pi5-lifecycle.md#check-direct-http-from-the-host) ran on a physical Pi 5 with source `7e198f6`. Both standard and SOVD AArch64 multimedia images passed the packed-image audit. The board booted the SOVD firmware image from partition 3, 95,376,756 bytes, SHA-256 `a3324fcc7535e2006d635f310ba0f9953e587fe8c63ac01e02113b7536583fdb`. QNX SDP 8.0.5 enforced immutable policy `3632558180`. The test used `--profile movenet-headless --sovd-http` with local diagnostic logging and no fault injection.

All four managed roles reached Alive OK in FullVision before diagnostics started. IMX708 frame sequences advanced from 126 to 582, MoveNet source sequences from 123 to 580 and Screen posts from 127 to 584. Both baseline samples contained zero people. Visible tracking and HDMI output were outside this headless trial.

The workstation obtained the board's `cgem0` address from UART. The [host client](../../apps/sovd_client/http_client.py) made two direct HTTP requests to port 8080. Both returned HTTP 200. Each camera and pose identifier matched the corresponding LoLa publication record on serial. Camera epoch `1939243723341931657` and estimator epoch `14829852384975116651` stayed constant.

| Host read | Camera sequence | Camera age | Pose source sequence | Pose age | Inference time |
| --- | ---: | ---: | ---: | ---: | ---: |
| First | 756 | 56 ms | 752 | 190 ms | 66,351 µs |
| Second | 829 | 45 ms | 825 | 179 ms | 66,499 µs |

The diagnostics publisher and gateway retained their identities and one subscription per service. Both exited on SIGTERM. Poses advanced to 920 after shutdown of diagnostics. Launch Manager exited with status zero and Sensor, I²C4, I²C6, Screen and DRM stopped in order. The host confirmed a fresh Pi OS boot on partition 1 with `tryboot=0`, unchanged selector and a clean UART close. The scratch slot retains the image. Its gateway requires an explicit start on each boot.

### Local OpenSOVD with live MoveNet

On 29 December 2026 at 14:55:24 UTC the physical Pi 5 ran the [attended trial](../quickstart/pi5-lifecycle.md#check-local-opensovd) with `--profile movenet-headless --sovd --kill-estimator`. The tested source is recorded in `cb622e1`. The firmware image used QNX SDP 8.0.5, BSP 0.3.0 at `573dda1`, local diagnostic logging and immutable policy `3632558180`. The installer verified SHA-256 `70f6f4b229458c9672d494d16eb806577efb5fc34a36966b5f106af3de84af9e` on partition 3 and firmware loaded 95,405,280 bytes. Both the standard MoveNet and SOVD images passed the packed-image audit. Only the SOVD image booted in this trial.

Before the observer started either diagnostics process, all four managed roles reached Alive OK in FullVision. The IMX708 opened at 1536 × 864 and 30 frames/s. MoveNet used one thread and a 192-pixel long edge. Camera sequences advanced from 126 to 581, pose source sequences from 122 to 578 and Screen posts from 126 to 583. Both samples had zero people. This headless check did not verify visible tracking or HDMI output.

The workstation started the publisher and gateway over UART. Curl ran locally under the gateway identity. Each HTTP 200 response matched the corresponding Camera and Pose records from the LoLa publishers. The camera epoch stayed at `1823680329480930071`.

| Local read | Camera sequence | Pose source sequence | Estimator epoch | Inference time |
| --- | ---: | ---: | --- | ---: |
| Before SIGKILL | 754 | 751 | `2766181647473479945` | 65,160 µs |
| After recovery | 1076 | 1072 | `16524143424806960757` | 66,467 µs |

After estimator PID 319507 exited, the viewer reported raw frames 805 and 806 in fallback. The State Manager requested FullVision and replacement PID 1380371 published fresh poses. Diagnostics PID 1003541 retained one Camera and one Pose subscription. Gateway PID 1081366 retained one PipelineStatus subscription. The [credential checks](../security.md#tested-access-under-immutable-qnx-policy) passed before and after the crash.

The gateway and publisher exited cleanly on SIGTERM and the private socket directory disappeared. Pose sequences advanced from 1125 to 1170 after both exited. Launch Manager exited with status zero. Sensor, I²C4, I²C6, Screen and DRM stopped in order. The board returned to a fresh Pi OS boot on partition 1 with `tryboot=0`, unchanged selector and a clean COM5 close.

### DRM watchdog isolation experiment

On the same board, a separate diagnostic policy omitted only the `rpi5_drm_init_t` mapping of `0x107d200000–0x107d200fff`. On two boots, a read-only 10 ms sampler saw no reload above the BSP's 167,500 ticks over 20 seconds each. DRM reported a failed physical mapping, registered `card0` with both HDMI connectors and never created `card1`. The second boot continued the normal startup sequence past the missing device check. The Screen allocator tried to open `/dev/dri/card1` and aborted with status 134. Both tests stopped the remaining DRM initialization process after a zero manager exit and returned to Pi OS. The reviewed policy retains the mapping. This experiment rules out simply removing that permission with the pinned graphics stack.

## Raspberry Pi 5 Screen and IMX708 prerequisites

The local SDP 8.0.5 AArch64 build assembled both firmware and U-Boot multimedia IFS variants, both synthetic-only variants, and the Logging build targets. The multimedia IFS audits checked the boot scripts, the packaged Screen and Camera API runtime, both AArch64 probe ELFs and their shared library dependencies. The multimedia images each occupy 71,328,256 bytes. The local SHA-256 values were `8a7500935a9be2879e40ef1b865850da993a0e4350a6cf8bdfd0848fc3069200` for firmware and `8e283d7447f43f97101cac66367d3431db284380f48b4df6f361aeb906f617dd` for U-Boot. [Pinned dependency inventory](../../deploy/qnx/rpi5/multimedia/packages.json)

Linux matcher, manifest, formatting, native standalone LoLa restart and all 47 CI policy tests passed locally. All five x86_64 KVM scenarios passed using genuine LoLa shared memory, including the independent autonomous crash and authorization and Alive Supervision boots. The managed initialization-failure scenario hit the previously observed single-readiness assertion on two attempts, then passed in isolation on both the Pi change and `main` with byte-identical Lifecycle test IFS files. [Earlier initialization-failure result](ci.md#private-qnx-provisioning-and-bazel-caching)

### Initial PCI and RP1 failures

The first physical multimedia boot loaded the Pi IFS, mounted QNX6, activated the immutable policy and started Launch Manager. The PCI server returned status 170 with a page-size error. RP1, Screen and Sensor Framework startup had yet to run, so the two probe calls found no services.

The pinned PCI server uses a read-only 4 KiB mapping at physical address zero, locks it and queries the contiguous length to determine page size. The board policy now includes that specific physical range and `mem_lock` for `rpi5_pci_t`. An isolated QNX x86_64 KVM fixture with the SDP 8.0.5 PCI server reproduced status 170 with the previous grants and with the mapping grant alone. With both grants it passed the page-size check and reached the fixture's deliberately missing PCI hardware module. All four AArch64 IFS variants rebuilt with lockfile enforcement and passed their image audits. The revised multimedia firmware and U-Boot images each occupy 71,328,288 bytes. Their local SHA-256 values are `9ad2d40580065235de2fec3e9a42bde438b10d7140720418db376fa4afac602f` and `b23b44abe729292cf4c5424d9bdd372a3e631db347394f12acd0e5027620e6b4`, respectively. [PCI policy](../../deploy/qnx/security/processes/rpi5_board.txt)

The second physical boot activated policy `3272963987` and the PCI server returned status 164. A local AArch64 QEMU diagnostic boot with the same policy ID reproduced the status. The runtime linker loaded the pinned BCM2712 module, then `secpolmonitor` recorded a denied mapping of the PCIe reset controller page at `0x1001504000–0x1001504fff`. The updated policy grants this page to `rpi5_pci_t`. With policy `2459995770`, the same diagnostic reached a read at `0x1001504330` and QEMU raised a bus error because its virtual machine lacks the reset controller. The actual register access and PCI enumeration require the Pi. All four AArch64 IFS variants rebuilt and passed their audits. The latest multimedia firmware and U-Boot images each occupy 71,328,304 bytes with local SHA-256 values `9a2392cf25b973e540f17e5674f5c2fd64c1ae9e4f1490473fc64c3cc8f9541b` and `bb680184c12d7e3e27975454373ebc47bac09fee1104ad6a25ff0e1b71c58d28`, respectively. [PCI policy](../../deploy/qnx/security/processes/rpi5_board.txt)

On the next physical boot, PCI started and registered `/dev/pci` with policy `2459995770`. The RP1 utility reported that it could not find MSI-X capability `0x11` at `01:00.0` and exited before writing its ready marker. The QNX Screen and Sensor Framework startup steps had yet to run. The Pi firmware detected IMX708 on port 1 and loaded the sensor overlay. The local serial-only hardware diagnostic images skip policy activation, Lifecycle and networking. [Serial-console verification](../../deploy/qnx/rpi5/README.md#multimedia-image-and-probes)

### Diagnostic boot and policy collection

On the physical diagnostic boot with policy ID 0, RP1 reported 61 MSI-X IRQs, the fan started, and both DRM nodes and camera I²C devices appeared. The viewer probe at UID/GID `21003:21003` showed moving color bars on HDMI. It posted 589 RGBA8888 frames at 640 × 480 with a 2,560-byte stride, one busy dequeue, and a maximum post time of 54 µs.

The camera probe at UID/GID `21001:21001` found IMX708 unit 2. The sensor advertised 2304 × 1296 and 1536 × 864 at 30 FPS in NV12, YCbYCr, CbYCrY, and BGR8888. The probe selected 2304 × 1296 NV12 and measured 30.010 FPS over 151 frames and again over 60 frames after stop, close and reopen. Both runs reported zero drops, cadence gaps, invalid frames, timestamp regressions and disconnections. The Y and UV strides were 2,304 bytes, the UV offset was 2,985,984 bytes, and the reported minimum image span was 4,478,976 bytes.

The first physical policy-collection boot reached RP1, cooling and both DRM nodes. Screen exited during initialization while already running as UID 520, and Sensor Framework had yet to start. The generator identified two fixed PCIe register windows for the RP1 client, a fan attachment, and fixed DRM and Screen initialization permissions. The reviewed policy includes these scoped grants. DRM, Screen and Sensor Framework now start in their dedicated initialization types with root credentials, following the CTI sequence. They receive their service UID and GID through the driver's own options and transitions. [Pi startup](../../deploy/qnx/rpi5/multimedia/start-multimedia.sh) · [QNX Screen security policies](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.screen/topic/manual/cscreen_security.html)

The physical collection with the corrected startup reached both display privilege transitions and camera capture. `pidin users` reported real, effective, and saved UID/GID values of `520:21003` for DRM and Screen and `521:21001` for Sensor. The viewer probe posted 588 frames with two busy dequeues and a 39 µs maximum post time. The camera probe again captured at 30.010 FPS with zero reported drops before and after reopening. The generator could not create the two I²C runtime types within the configured type count. The reviewed policy now declares both I²C transitions, gives the multimedia services exact credential and type transitions, and grants the probes connections to the multimedia endpoints used during capture and presentation.

The generator recorded physical mappings of dynamically allocated RAM in DRM, Screen and Sensor after they switched to their runtime types. This prompted the address-range investigation below. [QNX typed memory](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc_Typed_memory.html)

Both dedicated Pi policy-collection variants and all four enforced Pi variants built with lockfile enforcement and passed the IFS audits. The four multimedia IFS files contain byte-identical baseline policies and Lifecycle configuration, including the LoLa manifests. The image audit rejected a collection IFS when checked as an enforced image. An AArch64 `virt` fixture in QEMU TCG booted the collection payload, rendered an overlay through genuine LoLa shared memory, and shut down Launch Manager with status zero. The camera role's attempt to adopt the viewer type failed. A test operation in the relaxed Sensor initialization type appeared as a generated rule, and the same PCI test in the restricted RP1 type hit an ability denial. The diagnostic firmware and U-Boot binaries still need physical-board runs, followed by the immutable-policy retest. [Collection workflow](../security.md#policy-development-for-hardware-and-services)

A direct x86_64 QEMU TCG boot of the normal IFS confirmed immutable policy activation, absence of the collector endpoint, an overlay through genuine LoLa shared memory and zero-exit Launch Manager shutdown. The hosted KVM acceptance scenarios remain pending for this change.

### Kernel bootstrap and service startup

A physical Pi boot of the rebuilt firmware IFS stopped at `missing bootstrap signature` before the kernel started. Concurrent `mkifs` actions using `+keeplinked` shared a relocated `procnto-smp-instr.sym` and could mix kernel layouts. A local parallel reproduction showed the synthetic image using the multimedia kernel layout. The build now uses private temporary linker outputs, and the IFS audit rejects the failing image by finding the signature mismatch at the ELF entry point. All six Pi variants rebuilt in parallel and passed the audit. The rebuilt multimedia kernel is byte-identical to the one in the earlier image that booted on the Pi. The enforced firmware IFS for the bootstrap retest had SHA-256 `f72a9e44bea8a19401a749326b8ea90745a57e8cccb3466ecac51d7c88d32cb0`. [Image checks](../../deploy/qnx/rpi5/README.md#bsp-and-sdk)

The next physical run booted past the kernel bootstrap, started the PCI server and found all 61 RP1 MSI-X interrupts. Enabling MSI-X returned `PCI_ERR_EIO` before the RP1 readiness marker. The pinned QNX capability module can return that status when mapping the vector or pending-bit table fails. In AArch64 QEMU TCG under immutable policy, a probe in `rpi5_pci_t` received `EPERM` on `mmap_peer()` into a UID-0 `rpi5_rp1_t` peer. With the root-only `mem_peer:0` grant, it mapped and unmapped successfully. An equivalent attempt against a peer with the camera identity at UID 21001 was still denied. All six Pi image variants rebuilt and passed their audits. The AArch64 fixture confirmed these mapping results with the shipped policy ID `2617632352`. [Board policy](../../deploy/qnx/security/processes/rpi5_board.txt) · [QNX peer mappings](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/mmap_peer.html)

The physical Pi then reached `rp1-ready OK`, `rp1-running OK` and `fan-duty OK` with immutable policy `2617632352`. DRM initialization stopped after `shm_ctl_special()` returned `EPERM` and the subsequent `mmap()` returned `EBADF`. The Screen probe ran as `21003:21003` and found no Screen service. `io-sock` reached interface and DHCP startup, then timed out waiting for carrier. The current selective multimedia collection image includes the verified RP1 grant. A physical collection run is needed to identify the DRM operation and observe the full multimedia workload. [Collection workflow](../security.md#exercise-the-service-and-collect-evidence)

The next selective physical boot completed service startup. The generated policy recorded DRM allocations in system RAM below 1 GiB and above 4 GiB. One coalesced interval also covered the device-tree region. The Screen probe failed with `EPERM` under UID 21003, and the Camera API returned error 5 under UID 21001. The collector attributed the failures to connection checks against `rpi5_screen_init_t` and `rpi5_sensor_init_t`. In AArch64 QEMU TCG, a test resource manager reproduced the initialization channel label under collection and used the reviewed runtime channel label under immutable enforcement. With the new collection-only rules, the viewer and camera identities opened their test endpoints after the server type transitions, and the estimator was denied access to the Screen test endpoint. The enforced images still contain the original reviewed policy and deploy the same LoLa manifests. The physical display and capture run with the revised collector remains open. [Collection channel rules](../../deploy/qnx/security/collection/channels.txt) · [Collection workflow](../security.md#policy-development-for-hardware-and-services)

On the physical Pi with the revised collector (baseline `b08f7cfd`), the Screen probe passed twice as `21003:21003`, posting 587 frames per run at 640 × 480 with an RGBA8888 stride of 2,560 bytes. The two runs reported nine and eight busy dequeues and maximum post times of 131 and 102 µs. The collector's error file was empty. Across the two collection boots, DRM used different physical ranges. The display workload also recorded Screen mapping `0x2b000000–0x2b4affff` in the board's low system RAM. The generated `mem_peer` entry for DRM initialization leaves the peer UID unspecified in the non-root case. [Collection workflow](../security.md#exercise-the-service-and-collect-evidence)

On the same collector baseline, the physical IMX708 probe passed as `21001:21001` at 2304 × 1296 NV12. It delivered 151 frames initially and 60 after closing and reopening unit 2, both at 30.010 FPS with zero reported drops or cadence gaps. `pidin` confirmed `rpi5_drm_t` and `rpi5_screen_t` at `520:21003`, `rpi5_sensor_t` at `521:21001`, and both I²C runtime types at `0:21001`. The collector's error file was empty. The Sensor runtime mapped about 60 MiB of allocation-backed RAM split below 1 GiB and above 4 GiB. Its recorded connection to the DRM initialization channel follows the collector's channel labeling. The enforced policy already grants Sensor access to the DRM runtime channel. [DRM policy](../../deploy/qnx/security/processes/rpi5_drm.txt) · [Collection channel rules](../../deploy/qnx/security/collection/channels.txt)

The physical shutdown and reboot completed the diagnostic lifecycle. Launch Manager exited with status zero. Sensor Framework, both camera I²C servers, Screen and DRM exited after SIGTERM in reverse dependency order. After reboot, the same service types and credentials returned. Screen posted 587 frames with eight busy dequeues and a 135 µs maximum post time. IMX708 repeated the 151-frame and 60-frame captures at 30.010 FPS with zero drops or cadence gaps. The collector reported no errors after service shutdown or after the reboot probes. [Collection workflow](../security.md#exercise-the-service-and-collect-evidence)

### Physical memory grants and isolation tests

The lifecycle captures repeated the existing Sensor register and IRQ requirements. The collector also emitted connection suggestions for channels already authorized by the reviewed policy, including the Launch Manager's LoLa connection, and for multimedia initialization labels used only during collection. Screen registered `gltracelogger` names containing its PID for OpenGL tracing outside the presentation workload. The pre-shutdown capture recorded resource database access by DRM and Screen under their display user credentials. The pinned DRM binary creates and releases device numbers through that database. The collector identified a root peer during DRM initialization and left the peer UID unspecified in the non-root record. [QNX OpenGL tracing](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.screen/topic/manual/gltracelogger.html) · [LoLa policy](../../deploy/qnx/security/lola.txt)

The pinned DRM executable uses hard-coded system RAM pools for typed allocations and uses `shm_ctl_special(SHMCTL_PHYS)` to remap pages for operations such as DMA cache synchronization. It also maps the boot device tree separately, using its syspage entry. The observed RAM mappings changed across the two runs and include pages outside a single contiguous DMA allocation. A Screen allocator setting by itself cannot redirect those DRM allocations. The physical transcripts for collector baselines `9c05e660` and `b08f7cfd` are preserved in the local `build/rpi5-policy-evidence/` directory, with SHA-256 checksums. [QNX physical mappings](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/shm_ctl.html) · [Screen allocator configuration](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.screen.ddk/topic/manual/allocation_overview.html)

In an AArch64 QEMU TCG fixture using the pinned kernel, a process with a named system RAM grant wrapped and read a test page owned by a different UID under an immutable policy. A separate process with the same shared-memory ability and no physical range grant received `EPERM` for the same page. [QNX named ranges](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/named_range_file.html)

For the demonstrator, the approved immutable policy grants the multimedia initialization and runtime types physical mappings over the BCM2712 DRAM windows `0x0–0xfbffffff` and `0x100000000–0x3ffffffff`. The broad windows cover the board's supported memory sizes, including the FDT in the low window. DRM and Screen also receive resource database access as the display user. DRM can map memory for a UID-520 peer and its root initialization type can map memory for a UID-0 peer. The generated unrestricted peer suggestion and the tracing paths remain outside the reviewed policy. [Pi multimedia trust boundary](../security.md#raspberry-pi-5-multimedia-trust-boundary) · [Multimedia policy](../../deploy/qnx/security/processes/rpi5_multimedia.txt)

All six Pi images rebuilt with lockfile enforcement and passed the IFS audits. The normal and collection firmware images contained byte-identical Lifecycle configuration and LoLa manifests. The enforced multimedia builds for the first board retest used policy `2252927209`. The firmware image SHA-256 was `d1cd511c2247bd170be26b8a57a0718334818d45e1b3ef42a991b63abf5525a9`. The U-Boot image SHA-256 was `ee38d1f86be8a5ce4b359c3d006479c16710a206c02cd61b0b74c61bf045c35d`.

With the compiled policy in AArch64 QEMU TCG, all six multimedia types could map test pages below and above 4 GiB. The camera, viewer and estimator roles received `EPERM` for the same pages. Resource database attachment and cleanup passed under both DRM and Screen type pairs as UID 520. Peer mappings worked for the scoped UIDs and were denied for the camera UID. The camera role's attempt to adopt the viewer type was denied. The fixtures rendered through genuine LoLa shared memory and recorded zero-exit Launch Manager shutdown in both image modes. The physical HDMI and CSI paths require the Pi.

### DRM channel and descriptor exchange

The first physical boot with immutable policy `2252927209` reached `drm-start OK` and both DRM device nodes. Screen then exited after repeated GEM-to-DMA-BUF export failures. Sensor Framework startup follows Screen, so the camera probe found no accessible units. Screen requested the configured credentials `520:21003`. Console wraparound obscured the GID in the failed-command line.

The pinned DRM daemon creates an anonymous resource-manager channel during initialization. In an AArch64 QEMU TCG fixture, the pinned `libdrm` opened a named DRM endpoint under policy `2252927209` and returned `EPERM` from `drmPrimeHandleToFD()` when it tried to connect to the anonymous channel. It failed both before and after the provider's type transition. The policy now keeps the named DRM channels under their creator's type and gives the existing DRM clients access to both creator types. The collector retains its separate startup-label rules for Screen and Sensor. [DRM policy](../../deploy/qnx/security/processes/rpi5_drm.txt) · [Collection channel rules](../../deploy/qnx/security/collection/channels.txt)

The fixture with the revised immutable policy `2605651840` completed the DMA-BUF descriptor exchange with Screen before and after the DRM type and credential transition. Sensor, the viewer and the camera also completed the exchange. The estimator was denied access to both the named test endpoint and the anonymous channel. All six Pi variants rebuilt and passed their image audits. The enforced multimedia firmware image SHA-256 is `72a4c1ccf17604614a2a178534746f5c98bbaba44e5e25a6df27307f8f832c55`. The U-Boot image SHA-256 is `ad96aafd386ad86470d55ddf857cb1a20d621ca7955dc6caefccae221885985c`.

### Enforced probes, shutdown and reboot

The physical Pi passed both probes with immutable policy `2605651840`. The Screen probe ran as `21003:21003` and posted 587 RGBA8888 frames at 640 × 480 with a 2,560-byte stride, nine busy dequeues and a 97 µs maximum post time. The camera probe ran as `21001:21001` and captured IMX708 unit 2 at 2304 × 1296 NV12. It delivered 151 frames initially and 60 after reopening, both at 30.010 FPS, with zero reported drops, cadence gaps, invalid frames, timestamp regressions or disconnects.

The physical multimedia acceptance run passed orderly shutdown and reboot under the same immutable policy. Before shutdown, `pidin` reported `rpi5_drm_t` and `rpi5_screen_t` at `520:21003`, `rpi5_sensor_t` at `521:21001`, and both camera I²C runtime types at `0:21001`. The real, effective and saved IDs agreed for each service. Launch Manager exited with status zero and all five multimedia services exited in reverse dependency order. After reboot, Screen again posted 587 frames, with seven busy dequeues and a 98 µs maximum post time. IMX708 again delivered 151 frames initially and 60 after reopening at 30.010 FPS with zero reported drops or cadence gaps. The transcripts and their checksums are in the local `build/rpi5-policy-evidence/` archive. [Multimedia shutdown and reboot](../../deploy/qnx/rpi5/README.md#multimedia-shutdown-and-reboot)

The tested host package inputs were available through the existing entitlement and QNX feeds. Local staging covers image assembly while private GHCR publication of the separate multimedia bundle awaits license confirmation.

## Raspberry Pi 5 IFS assembly and board bring-up

These synthetic video tests used the earlier SDP 8.0.4 images. See the [subsequent build audit](pi5.md#raspberry-pi-5-image-audit--16-december-2026) for the SDP 8.0.5 outputs.

The first physical Pi 5 boot reached the kernel and serial shell. Board logs confirmed that `random` stopped at the missing `/etc/qcrypto.conf`. The extracted startup wrapper required `random` before starting fsevmgr, the RAM block driver and Lifecycle. No RAM block device or QNX6 mount appeared on the board. The early manual `io-sock` abort reported a resource-manager attach failure. The board logs did not establish its cause.

The second physical boot stopped on the first diagnostic after the pipe readiness check. QNX `sh` tried to execute `printf` and the IFS had no command link for it. The shell review also found missing `sed`, `readlink`, `cmp` and `diff` links for the SDK DHCP hook runner. The next image adds the five Toybox links and uses best-effort shell builtin diagnostics during platform startup. A QNX x86_64 TCG probe verified that closed stdout permits a successful step to continue and closed stderr preserves the failed command's exit status. It reached the writable QNX6 mount and received a file creation notification. The image-build audit rejected a deliberately broken IFS missing `printf` and linking `df` to an unavailable applet. [Shell review and build inputs](../../deploy/qnx/rpi5/README.md)

The third physical boot brought up random and filesystem notification, mounted writable QNX6 at `/tmp_discovery`, and activated the immutable policy. Launch Manager started all four vision roles. The genuine LoLa pipeline rendered advancing synchronized overlays and wrote the viewer-owned PPM. RP1 MSI-X setup, fan driver startup and `io-sock` succeeded. The onboard `cgem0` showed an active 100BASE-TX full-duplex link and an IPv4 address with `dhcpcd` running.

### Ethernet loss and cold boot

The optional startup script combined the mutually exclusive `if_up -p` and `-l` options after starting DHCP. The utility returned status 2. Ethernet stayed up, and the script exited before automatic DataRouter startup. The follow-up image uses separate bounded waits for interface presence, carrier and IPv4. A QNX SDP 8.0.4 guest with virtio Ethernet reproduced status 2 and confirmed that `if_up -l` also succeeds with carrier alone. [QNX if_up reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/i/if_up.html)

The follow-up Pi 5 boot passed the carrier, IPv4 and interface configuration checks. The onboard `cgem0` negotiated 1000BASE-T full duplex. The serial log then showed the automatically started DataRouter accepting connections from all four managed vision UIDs. Wireshark decoded DLT records from the board with ECU ID `VISN`, UDP source port `3491` and multicast destination `239.255.42.99:3490`. Successive viewer `OVERLAY` payloads advanced from sequence 1034 to 1052. [DLT multicast setup](../deployment.md#logging-profiles-and-datarouter)

During a live cable unplug, `cgem0` reported no carrier and the viewer's `OVERLAY` sequence advanced from 39997 to 40738 over about 25 seconds. After reconnect, the interface regained gigabit carrier and DHCP IPv4. Overlays reached sequence 41241 with the original camera and estimator epochs. DLT multicast stopped during the outage and resumed after reconnect.

A cold boot without Ethernet produced overlays after the optional link wait timed out. A late cable plug left DataRouter stopped, as expected after the optional startup script had exited. DHCP was started before the link wait. DataRouter can be started from serial after the board acquires IPv4. [Board checklist](../../deploy/qnx/rpi5/README.md#initial-physical-board-verification)

### Image inputs and virtual regression tests

The firmware and U-Boot images build with Bazel 8.8.2, the existing QNX SDP 8.0.4 and lockfile enforcement. The host checks cover the AArch64 boot header at `0x80000`, compiled policy, packaged shell scripts and runtime namespace. The installed crypto configuration matches the pinned BSP, and the block, QNX6, PCI, PHY, FDT and Cadence modules resolve at their expected paths. The images use native `df` and each Toybox link is checked against the pinned AArch64 binary. The firmware and U-Boot boot definitions use register and argument FDT modes respectively. The local BCM2712 PCI archive matched the locked checksum.

An x86_64 QNX 8.0.4 TCG probe exercised the Pi 5 platform wrapper with x86_64 services. Removing the crypto configuration reproduced the failure, skipped storage setup and preserved the serial shell. Restoring it brought up random, both filesystem notification endpoints and the writable QNX6 RAM mount. A test watch received a real QNX6 file-creation event. The probe reached immutable policy activation and started Launch Manager. Its software-emulated rendering check timed out. A separate x86_64 stack probe confirmed that `io-sock` requires `/dev/random` and starts under the project development type with random available.

The separate x86_64 autonomous crash and authorization and Alive Supervision tests passed under KVM after the Pi 5 fixes. They used genuine LoLa shared memory in independent guests. Earlier local checks also passed KVM preflight, the x86_64 build of the IFS and Logging targets, and a KVM serial boot that produced an overlay and shut down cleanly with Ethernet disabled. Linux matcher, manifest, formatting and native standalone LoLa restart passed, along with the 29 CI script tests.

At this stage the hosted AArch64 job and private GHCR publication were still open for the PCI archive. Other board checks remained for sustained cooling, SSH/SFTP, tracing, authorization, crash recovery and Alive Supervision. [Board checklist](../../deploy/qnx/rpi5/README.md#initial-physical-board-verification)
