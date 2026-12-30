# Raspberry Pi 5 autonomous image

The default firmware image starts the synthetic NV12 camera, dummy pose estimator, PPM viewer and Vision State Manager under Launch Manager. It uses the same generated LoLa manifests, identities, immutable security policy, Alive Supervision and bounded recovery as the [x86_64 deployment](../../../docs/deployment.md). The firmware image and the U-Boot variant are QNX image filesystems (IFS).

For live IMX708 video on HDMI, choose the [MoveNet multimedia image](#managed-multimedia-image) or the [Hailo-8L live image](../../../docs/quickstart/hailo.md). The latter uses a separate PCI 3.2 package, firmware boot and a board supervisor. The PCI 3.0 instructions below apply to the standard images.

## BSP and SDK

Bazel pins the public QNX Raspberry Pi 5 BSP source at `573dda1a1ca387551e5413eeb84db5a4721e5ce3` (0.3.0). The build uses QNX SDP **8.0.5** with x86_64 Linux host tools and AArch64 target binaries. The BSP startup, PL011 serial driver, RP1 GPIO and MSI-X utilities, cooler driver and watchdog utility build in a temporary directory using the BSP Makefiles. Bazel assembles both IFS variants through `score_rules_imagefs` and the licensed SDP's `mkifs`. The Make invocation clears the SDP's `DEBUG=release` setting because this BSP revision passes `DEBUG` directly to the linker. The build reuses the public source and the pinned SDK kernel. [BSP source manifest](https://github.com/qnx/bsp_raspberrypi-bcm2712-rpi5/blob/573dda1a1ca387551e5413eeb84db5a4721e5ce3/source.xml) · [BSP release notes](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp.releasenotes/topic/rel_sdp80.bsp.broadcom.rpi5.bcm2712.html)

The board rule uses the same ImageFS build-file generation and toolchain as `qnx_ifs`. It also declares the BSP startup ELF as a bootstrap input because `mkifs` adds it when processing the boot definition.

QNX classifies the public BSP as experimental. A local trial of the complete upstream Make install failed in the SD/MMC sub-build when the generated driver name used the host name and had no matching use-message file. The Pi firmware handles the boot media, and the QNX runtime uses the RAM disk.

The BSP's `source.xml` lists the following packages under `com.qnx.qnx800.`

| Package suffix | Use in this image |
| --- | --- |
| `target.microkernel.core` ≥ 2.0.2 | The instrumented SMP kernel is in the pinned archive. |
| `target.net.devs.cgem` ≥ 0.0.3, `target.drivers.libfdt` ≥ 0.1.0, `target.net.openSSH` ≥ 0.1.0 | The Ethernet driver, FDT headers/libraries and OpenSSH binaries are in the pinned archive. |
| `target.pci.hw.bcm2712` | Required for RP1. The base archive omits this module. Bazel pins QNX package `3.0.0.03044T202509231229L` and uses its AArch64 PCI library. |
| `target.usb.hcd.xhci.dwc3`, `target.bsp.spi` ≥ 0.1.2 | The upstream reference includes USB and SPI. This IFS uses the debug UART and onboard wired Ethernet. |
| `target.driver.cypress_dhd_sdio_rpi5_2_11` ≥ 0.0.1.03043, `target.driver.cypress_dhd_sdio` ≥ 0.0.4, `target.net.wpa_supplicant_2.11.iosock` ≥ 0.0.5, `target.driver.dhd_utils` ≥ 0.0.6.03043 | Upstream Wi-Fi dependencies. This deployment uses wired networking. |

On a Linux x86_64 host, stage the shared SDK and licensed BCM2712 PCI archive with the same provisioner as CI. A matching `com.qnx.qnx800.target.pci.hw.bcm2712_3.0.0.03044T202509231229L.qpkg` from the QNX Software Center cache also works in your distdir. [SDK setup](../../../docs/qnx-sdp.md#stage-and-publish)

```sh
distdir=$(mktemp -d)
python3 .github/ci/qnx_sdk.py stage MODULE.bazel.lock --architecture aarch64 --distdir "$distdir"
bazel build --lockfile_mode=error --config=qnx-aarch64 --define=vision_logging=remote-diagnostic \
  --distdir="$distdir" //deploy/qnx/rpi5:image //deploy/qnx/rpi5:uboot_image
sha256sum bazel-bin/deploy/qnx/rpi5/ifs-rpi5.{bin,raw}
```

| Output | Use |
| --- | --- |
| `bazel-bin/deploy/qnx/rpi5/ifs-rpi5.bin` | Pi firmware loads it at `0x80000` and passes the device tree in a register. |
| `bazel-bin/deploy/qnx/rpi5/ifs-rpi5.raw` | On a board already running compatible U-Boot, load this file at `0x80000` and use `go 0x80000 ${fdtcontroladdr}`. The QNX startup receives the device tree as an argument. [QNX U-Boot guide](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/build_ifs_uboot.html) |
| [`config.txt`](config.txt) | Firmware settings for the `.bin` output. |

The manual **QNX AArch64 Build** job assembles both variants when it can stage the locked PCI archive. Its summary distinguishes an unavailable package from successful assembly, which records both image sizes and hashes. [CI dispatch](../../../CONTRIBUTING.md#optional-qnx-aarch64-build)

## Image variants and checks

The [image declarations](BUILD.bazel) pair the synthetic, multimedia and multimedia collection firmware targets with their U-Boot counterparts. The Hailo probe and the two live Hailo targets are firmware-only. The [image rule](ifs.bzl) shares each pair's payload, expected policy and verification settings while selecting the matching boot fragment.

The firmware-only [local return experiment](tryboot/README.md#local-return-by-button-or-timeout) adds a short-press handler and a two-minute reboot deadline to an enforced MoveNet image. Reserve `multimedia_return_image` for one-shot trials. The other images exclude both helpers.

The firmware-only test target `//deploy/qnx/rpi5:authorization_image` adds `/opt/score-vision/tests/authorization_probe` to the enforced synthetic payload. Only the [explicit observer option](../../../docs/quickstart/pi5-lifecycle.md#check-effective-authorization) deploys `ifs-rpi5-authorization.bin` to the trial slot. The audit requires an executable ELF at that path for this target and rejects the probe on all other Pi targets.

One [final audit](audit/verify_image.py) checks each assembled image before copying it to its published filename. It compares the packed policy with the declared compiler output. Collection images must also contain the matching baseline, service configuration and collector tools. Enforced images must exclude them. The audit checks the Hailo client, launch argument, worker, supervisor and probe against the selected variant. Multimedia images also undergo runtime library and, when selected, TensorFlow Lite export checks. [Policy variants](../security/README.md#pi-5-policy-composition)

The image targets inspect the packed `procnto` bootstrap and shell scripts with `dumpifs` before publishing flashable files. Each `mkifs` action links `procnto` in its own temporary file so concurrent builds can produce different layouts safely. The audit checks the bootstrap signature at the virtual address read by the BSP. The corresponding `.shell-audit.txt` reports list the resolved utilities for boot, Lifecycle, SSH, DataRouter, and the SDK's DHCP hook runner. The audit uses the packed binaries' build IDs and the pinned SDK symbol files to check QNX `sh` builtins and Toybox applets. It checks the boot and DHCP search paths separately. Update [the dependency review](shell-dependencies.json) when editing a packaged script. Review indirect calls and error branches, then record the SHA-256 of the script that will be installed. The generated identity settings are checked as literal assignments.

## Local OpenSOVD image

With the [multimedia packages](#managed-multimedia-image) staged, build the opt-in firmware variant using the QNX AArch64 Ferrocene toolchain.

```sh
bazel build --lockfile_mode=error --config=sovd-qnx-aarch64 --define=vision_logging=diagnostic \
  --distdir="$distdir" //deploy/qnx/rpi5:multimedia_sovd_image
```

The audited output is `bazel-bin/deploy/qnx/rpi5/ifs-rpi5-multimedia-sovd.bin`. It includes the [shared launcher](../common/start-sovd), eight LoLa manifests, the diagnostics publisher, the OpenSOVD gateway and the SDK curl client. The audit checks the executables and AArch64 library dependencies and compares the packed policy with the immutable SOVD policy. Other Pi images exclude the launcher, both applications, their manifests and curl.

The image boots into ordinary managed vision. Use the [attended UART trial](../../../docs/quickstart/pi5-lifecycle.md#check-local-opensovd) to start and stop diagnostics around local reads. The gateway needs the existing `io-sock` service for Unix sockets. The UART trial opens no TCP port.

### Read OpenSOVD from the host

For a manual demo, boot the SOVD image with the [firmware boot files](#firmware-boot-files) on a trusted, isolated development link. The gateway uses plaintext HTTP. Any client that can reach the selected Pi address can read the metadata. The host needs only Python 3. SSH and host port forwarding are unnecessary.

On the **Pi serial console**, check FullVision and the [Ethernet configuration](#first-boot-and-development-network). Replace `192.0.2.2` below with the IPv4 address assigned to `cgem0`. Use a fresh boot with neither diagnostics process running.

```sh
ifconfig cgem0
/opt/score-vision/lifecycle/bin/start-sovd diagnostics </dev/null &
/opt/score-vision/lifecycle/bin/start-sovd http 192.0.2.2 </dev/null &
```

On the **host**, use that same Pi address from the repository root.

```sh
python3 -m apps.sovd_client.main --host 192.0.2.2 --watch
```

The gateway listens on the selected address at port 8080. [Reading the display](../../../docs/quickstart/virtual-qnx.md#watch-vision-from-the-host) is the same as in QEMU. Stop the client with Ctrl-C. On serial, use `pidin ar` to identify the two executables. Send `kill -TERM` to the verified `sovd_gateway` PID and then the `vision_diagnostics` PID. The managed vision processes continue running.

## Firmware boot files

Use Raspberry Pi's `1.20250915` firmware release at commit `676efed1194de38975889a34276091da1f5aadd3`. The Pi 5 has boot firmware in EEPROM. The files below provide the device trees used by that firmware for the Pi 5 board revisions, plus its overlay map and D0 overlay. Prepare a directory of boot files on the host. Copy its contents manually to the root of an existing bootable FAT partition. The QNX image uses RAM for its runtime files. Retain the upstream `COPYING.linux` next to the downloaded device trees and overlays. The pin also carries separate [Broadcom firmware terms](../../../third_party/notices/raspberry-pi-firmware.txt). [Pinned firmware files](https://github.com/raspberrypi/firmware/tree/676efed1194de38975889a34276091da1f5aadd3/boot) · [QNX boot-file instructions](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/bsp_transfer.html)

```sh
boot_dir=$(mktemp -d)
mkdir "$boot_dir/overlays"
firmware=https://raw.githubusercontent.com/raspberrypi/firmware/676efed1194de38975889a34276091da1f5aadd3/boot
for file in bcm2712-rpi-5-b.dtb bcm2712d0-rpi-5-b.dtb bcm2712-d-rpi-5-b.dtb \
  overlays/overlay_map.dtb overlays/bcm2712d0.dtbo COPYING.linux; do
  curl -fL "$firmware/$file" -o "$boot_dir/$file"
done
cp deploy/qnx/rpi5/config.txt bazel-bin/deploy/qnx/rpi5/ifs-rpi5.bin "$boot_dir/"
```

On a prepared multiboot card, [run a synthetic or live MoveNet trial from WSL](tryboot/README.md). The command uses Pi OS for SFTP and returns there after checking FullVision over the debug UART.

## First boot and development network

Connect the Pi 5 dedicated debug UART to a 3.3 V serial adapter at **115200 baud, 8N1**, without flow control. Assert DTR when using the Raspberry Pi Debug Probe as the USB serial adapter. Expect BCM2712 and SMP kernel messages, then `VISION_BOOT Raspberry Pi 5 /dev/ser10`. The mandatory stages check `/dev/random` and `/dev/urandom`, both filesystem notification endpoints, and the QNX6 RAM mount. The wrapper tests a write, rename and read before starting Lifecycle. A failure reports the stage, command and status, then the serial shell opens. A healthy boot reports the immutable policy and Launch Manager PID before the serial shell opens. [QNX hardware setup](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/bsp_hw.html) · [Debug Probe UART](https://github.com/raspberrypi/debugprobe/blob/master/src/cdc_uart.c)

The board startup script owns PCI and RP1 MSI-X for all peripherals. It applies the QNX CTI interrupt routing and waits for the single `msix-rp1` server's ready marker. The server keeps its PCI attachment alive. Cooling and networking start as separate tasks after the marker. The cooler uses RP1 PWM1 and reports `VISION_BOOT cooling fan-duty OK`. [Pinned QNX CTI MSI-X rework](https://gitlab.com/qnx/custom-target-image-builds/repo/-/blob/68c32f6909a14ea79b2593bf0ec016f13641362e/targets/rpi5/msix-rp1-rework.patch)

Plug Ethernet into a development subnet with DHCP. The Ethernet path sets the PHY reset GPIO before starting `io-sock` with Cadence, FDT and PHY components. After starting DHCP, the script checks carrier and IPv4 separately and reports `ethernet-link OK` and `ethernet-ipv4 OK`. Use `ifconfig -a` to see the assigned address. For a direct link, stop `dhcpcd` from serial, then assign two addresses on the same subnet. Use `ifconfig cgem0 192.0.2.2/24 up` on QNX and `192.0.2.1/24` on the host. DHCP continues to listen after the initial wait expires. [QNX BSP driver commands](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/driver_commands.html) · [QNX if_up reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/i/if_up.html)

Enable SSH/SFTP for the current boot by provisioning a developer public key from serial. The `visiondev` account is unprivileged. The daemon accepts public-key authentication for that account. The startup script generates an Ed25519 host key in RAM and prints its fingerprint for verification on the client.

```sh
cat > /var/vision-ssh/authorized_keys <<'KEY'
PASTE_YOUR_PUBLIC_KEY_HERE
KEY
chmod 0644 /var/vision-ssh/authorized_keys
/proc/boot/start-ssh.sh
```

Use `ssh visiondev@BOARD_IP` or `sftp visiondev@BOARD_IP` from the host. Check the host fingerprint against serial on every boot. For a PPM download, copy `/var/score-vision/render/latest.ppm` to `/var/vision-ssh/home/latest.ppm` from serial and set the copy to mode `0644`. Fault injection, Run Target changes and security diagnostics use the physical serial console.

With `remote` or `remote-diagnostic` logging, the optional network script starts DataRouter if Ethernet receives an IPv4 address within the boot wait. Once started, DataRouter resumes multicast after a cable reconnect. If the boot wait expires, or if you configure a static address later, start DataRouter from serial with `/opt/score-vision/lifecycle/bin/start-datarouter </dev/null &` once the board has IPv4. Use a multicast-capable route through `cgem0` and a receiver on the same subnet. [DLT multicast setup](../../../docs/deployment.md#logging-profiles-and-datarouter)

## Initial physical-board verification

Record the image SHA-256, repository commit, board revision/RAM, EEPROM version and boot method. Boot with Ethernet connected to DHCP and capture the serial log from reset. After the shell opens, paste the following commands together. Repeat the render and interface checks as DHCP and FullVision settle.

```sh
ls -l /dev/random /dev/urandom /dev/fsnotify /dev/fsmgr /dev/ram0
dd if=/dev/urandom of=/dev/null bs=32 count=1
mount
df -k /tmp_discovery
/opt/score-vision/lifecycle/bin/policy_exec
pidin ar
grep -E 'READY|SUBSCRIBED|OVERLAY' /var/score-vision/lifecycle.log | tail -n 20
ls -l /var/score-vision/render/latest.ppm
ifconfig -a
slog2info | grep -Ei 'qcrypto|random|fsevmgr|io-blk|pci-server|io_sock|cgem' | tail -n 80
```

Look for `/dev/ram0 on /tmp_discovery type qnx6`, four role readiness records, advancing overlays and a `cgem0` IPv4 address. If Ethernet startup fails, include the first `optional-network FAILED` line and the complete `io_sock` slog records. If RP1 and GPIO setup completed, the immutable policy is active, and no `io-sock` process is running, capture security events during an Ethernet-only diagnostic retry.

```sh
timeout 20 secpolmonitor -ap > /tmp/rpi5-policy.log 2>&1 &
monitor=$!
timeout 12 on -T vision_development_t /sbin/io-sock -o foreground,bootverbose -m phy -m fdt -m phy_fdt -d cgem
wait "$monitor"
cat /tmp/rpi5-policy.log
slog2info | grep -Ei 'io_sock|cgem|secpol_resmgr_attach' | tail -n 80
```

For the full board regression, continue with the following checks after bring-up succeeds.

1. Boot with Ethernet unplugged. Capture the serial sequence, check the immutable policy with `/opt/score-vision/lifecycle/bin/policy_exec`, confirm the QNX6 mount with `df -k /tmp_discovery`, and record the managed PIDs, credentials and security types with `pidin -F '%a %e %48_ %n'` and `pidin users`. Confirm that all roles reach ready and the viewer produces successive PPM frames with overlays through genuine LoLa.
2. With the manager and applications healthy, SIGKILL the estimator from serial. Confirm the transition to RawVision, advancing raw frames, a replacement estimator PID, and resumed overlays with the original camera and viewer PIDs. On a fresh boot, SIGSTOP the estimator and confirm an Alive expiry and manager-initiated termination before the same recovery. [Expected events and timing](../../../docs/health-supervision.md#recovery-scope-and-fault-injection)
3. Check Ethernet link and IPv4, key-authenticated SSH and SFTP, rejection of root and password login, and the per-boot host key. Inspect policy events with `secpolmonitor` from serial. With the remote profile, capture DLTv1 and confirm the demo continues through link loss. Run a short capture with `tracelogger -n 1 -f /tmp/rpi5.kev` and inspect it with `traceprinter -f /tmp/rpi5.kev`. [QNX tracing commands](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/t/tracelogger.html)
4. Verify explicit RawVision and FullVision transitions and graceful Launch Manager shutdown from serial using the [deployment commands](../../../docs/deployment.md#inspect-and-control-the-guest).

Previous synthetic-image bring-up verified autonomous rendering, writable QNX6, gigabit Ethernet, automatic DataRouter startup and DLT multicast reception. Overlays continued during a live unplug and after a cold boot without Ethernet. A live reconnect restored gigabit carrier, IPv4 and DLT multicast. Repeat those checks with the shared PCI and RP1 startup and collect the probe results below. The [authorization trial](../../../docs/verification/pi5-bring-up.md#effective-authorization-on-the-trial-card) checked LoLa access and estimator recovery on a separate enforced synthetic image. Sustained cooling, QNX SSH/SFTP and tracing still need board checks. [Synthetic board results](../../../docs/verification/pi5-bring-up.md#raspberry-pi-5-ifs-assembly-and-board-bring-up)

<a id="multimedia-image-and-probes"></a>

## Managed multimedia image

The multimedia targets add the QNX Screen and DRM stack, two BSP camera I²C instances, RP1 CSI and PiSP support, and Sensor Framework with the IMX708 driver and IPA. Launch Manager starts the IMX708 provider, MoveNet MultiPose estimator, Screen viewer and State Manager independently of multimedia services and Ethernet. Bazel builds the TensorFlow Lite C runtime with the pinned QNX 8.0.5 SDK and packages it with the unchanged MoveNet model. The manual hosted AArch64 job cross-builds the runtime and synthetic deployment. Build the multimedia images locally with the separately staged packages. [Multimedia package inventory](../../../docs/qnx-sdp.md#stage-the-raspberry-pi-multimedia-bundle) · [Inference sources and licenses](../../../third_party/tflite/README.md)

Stage the shared SDK and PCI input as above, then add the separately packed multimedia bundle to the same distribution directory.

```sh
python3 deploy/qnx/rpi5/multimedia/stage.py --distdir "$distdir"
bazel build --lockfile_mode=error --config=qnx-aarch64 --define=vision_logging=remote-diagnostic \
  --distdir="$distdir" //deploy/qnx/rpi5:multimedia_image //deploy/qnx/rpi5:multimedia_uboot_image
sha256sum bazel-bin/deploy/qnx/rpi5/ifs-rpi5-multimedia.{bin,raw}
```

The MoveNet configuration uses a 192-pixel long edge and one thread. Vary these with `--define=vision_movenet_long_edge=256` and `--define=vision_movenet_threads=2`. Build with `--define=vision_estimator=dummy` to reproduce the original managed multimedia pipeline. That image omits the model and C runtime. Give each measured image a distinct saved filename before building another configuration. [Physical measurements](../../../docs/verification/inference.md#pi-5-movenet-configuration-sweep)

### Demonstration status HUD

Add `--define=vision_viewer_hud=1` to the multimedia image build to enable the lower-left status panel. For a direct launch, set `VISION_VIEWER_HUD=1` in the viewer's environment. With Screen, video FPS counts successful posts. With PPM alone it counts completed image writes. Pose FPS counts received results, including zero-person results. The managed target label reports the latest settled Run Target. The recovery counter reports automatic FullVision requests from the State Manager. Duration spans settled fallback to settled FullVision and appears when that recovery completes.

On HDMI, confirm that a fresh empty scene shows **NO PEOPLE** and a nonzero pose rate. Use the existing serial console to find the current estimator PID. Send `kill -KILL PID` once and check that RawVision and continuing video are followed by FullVision with **UNEXPECTED PROCESS EXIT** still displayed. Use the replacement PID for one `kill -STOP PID`. Check that the panel reports missing results while awaiting Lifecycle, then reports **ALIVE SUPERVISION FAILURE** through fallback and after recovery. Compare the panel with the native Lifecycle records and the viewer's `HUD_STATUS` records in `/var/score-vision/lifecycle.log`. [Fault injection procedure](../../../docs/health-supervision.md#recovery-scope-and-fault-injection)

### Boot the multimedia image

For firmware boot, follow [the boot file instructions](#firmware-boot-files) and install the multimedia IFS under the filename in `config.txt`. For U-Boot, use `ifs-rpi5-multimedia.raw` with the same load address and command as the synthetic image.

```sh
cp bazel-bin/deploy/qnx/rpi5/ifs-rpi5-multimedia.bin "$boot_dir/ifs-rpi5.bin"
```

### Managed pipeline acceptance

With power disconnected, attach the Camera Module 3, a powered display on HDMI0 and the debug UART. Boot the enforced multimedia image with Ethernet unplugged. Capture serial from reset and record the commit, IFS SHA-256, boot method and active immutable policy ID.

1. Confirm all four managed roles reach ready and the estimator records `MOVENET_LOAD_NS` and `MOVENET_FIRST_NS`. Observe live video on HDMI with recognizable colors and correct proportions. Move in front of the camera alone, then with at least one other person, then step out of frame. Verify that skeletons follow visible people and disappear in the empty scene. Check the corresponding people counts and camera frame IDs in the diagnostic records.
2. In the Lifecycle log, check `IMX708_STARTED` for 1536 × 864 at 30 FPS, `IMX708_LAYOUT` for the actual strides and offset, and `SCREEN_READY` for the physical display dimensions and 768 × 432 buffers. Capture steady-state throughput and CPU from several five-second intervals.
3. From serial, SIGKILL the estimator PID from its latest `READY` record. Confirm that raw video advances through RawVision and real overlays resume with a replacement estimator. The camera epoch, camera PID and viewer PID should stay the same. On a fresh boot, SIGSTOP the estimator and repeat the observations. Require a native Alive expiry and manager-initiated termination before recovery. [Fault verification](../../../docs/health-supervision.md#recovery-scope-and-fault-injection)
4. SIGKILL the camera PID. Leave the viewer running. Confirm the camera returns with a new PID and epoch, the original viewer resumes through its existing subscription, and the estimator returns in FullVision. For a sustained camera outage, stop Sensor Framework while the viewer runs and check that Screen hides the expired video. Restart Sensor Framework with its original settings and verify that capture and presentation resume. For a display outage, disconnect HDMI and confirm the application remains managed. After reconnect, check presentation where the pinned display service supports hotplug.
5. Stop Launch Manager with SIGTERM and wait for status zero. Stop multimedia services in reverse dependency order, reboot the same image and confirm video, overlays and fresh producer epochs again. [Shutdown commands](#multimedia-shutdown-and-reboot)

```sh
tail -n 150 /var/score-vision/lifecycle.log | grep -E 'READY|MOVENET_|IMX708_|SCREEN_|CAMERA_OFFLINE|RAW|OVERLAY'
```

Record `received`, `published`, `rendered` and `posted` divided by elapsed seconds. Record Camera API drops, inferred cadence gaps, invalid frames, latest-frame discards and publication drops separately. The Screen counters distinguish replaced frames, busy buffers and unavailable or stale submissions. Counts at different pipeline stages can describe the same frame. Divide `cpu_ms` by `elapsed_ms` and multiply by 100 for approximate camera or viewer utilization, expressed as a percentage of one core. Use `pidin times` snapshots for the estimator and platform services if measuring the whole deployment. `timestamp_fallback` counts camera timestamps that failed the monotonic-domain or ordering check.

The multimedia binaries also support direct startup as their existing unprivileged roles. Set `VISION_CAMERA_BACKEND=imx708` with the camera manifest and `VISION_VIEWER_BACKEND=screen` with the viewer manifest. Screen defaults to live presentation. Set `VISION_VIEWER_MODE=exact` for a diagnostic run that requires matching frame IDs. Set `VISION_VIEWER_MAX_POSE_AGE_MS` to override the live default of 250 ms. An optional viewer path such as `render/latest.ppm` enables atomic PPM alongside Screen. The generated multimedia configuration selects live mode and Screen alone. With the backend variables unset, the binaries retain the usual synthetic or replay input and exact matching for PPM output.

Future automated verification could capture the application window with `screen_read_window()` or use `screen_read_display()` from a separate privileged test observer to verify physical composition. The viewer uses an ordinary Screen application context. [QNX screenshot APIs](https://qnx.com/developers/docs/8.0/com.qnx.doc.screen/topic/manual/cscreen_screenshot.html)

### Measure live presentation

Use the enforced multimedia image, the existing IMX708 and HDMI setup, and the selected MoveNet configuration of 192 pixels and one thread. Keep the 250 ms pose age limit for the initial run. Capture debug timing records using an existing approved logging setup. Use separate capture windows for each phase.

1. Move continuously in view for at least 30 seconds. Confirm positive detections and observe motion and overlay behavior on HDMI.
2. Leave the scene empty for at least 30 seconds. Confirm zero-person results, disappearance of the overlay and continued presentation at the camera cadence.
3. Keep moving in view and send SIGKILL to the estimator PID from its latest `READY` record. Record before, during and after recovery in one capture. Check advancing raw frames, stable camera epoch and camera and viewer PIDs, and overlays returning with a new estimator epoch.

```sh
python3 deploy/qnx/rpi5/summarize_movenet.py moving.log --screen-only
python3 deploy/qnx/rpi5/summarize_movenet.py empty.log --screen-only
python3 deploy/qnx/rpi5/summarize_movenet.py recovery.log --screen-only
```

Use `--from-seconds` and `--until-seconds` to select phases relative to the first successful post in a capture. Report posts per second, median/P95/P99 inter-post intervals, capture-to-post latency and displayed pose age. Compare with camera publication FPS and examine `SCREEN_STATS` for contention or dropped submissions. `SCREEN_POST_NS` records the camera epoch, sequence, displayed estimator epoch, camera capture time, successful post time and displayed pose source capture time. Raw posts record zero for the pose fields. Intervals include gaps from dropped or missed presentations. Post time measures the application's handoff to Screen. Observe HDMI separately for visual acceptance.

### Measure MoveNet on the board

Use the enforced multimedia image, the same display mode and camera setup, and the same scene sequence for each build. Compare 192 and 256 long edges with 1, 2 and 3 threads. Include the dummy multimedia image as a baseline for camera and display load. At 768 × 432, the two real input sizes are 192 × 128 and 256 × 160 after padding.

For a sweep on one boot, build `//deploy/lifecycle:multimedia_config_lm_bin` with each set of values and stage the compiled configurations in a root-owned writable directory. Stop the active Launch Manager and wait for status zero. From `/var/score-vision`, start the packaged manager through `bin/policy_exec` in the `vision_launch_manager_t` type, using the existing manager logging configuration and the selected compiled file. Stop each instance cleanly before starting the next. Reboot the enforced image to return to its autonomous configuration.

Collect a boot log for startup timing and a steady run of at least 60 seconds per setting. Copy the complete Lifecycle log off the board or export decoded DataRouter records. With `vision_logging=remote`, debug records are available in DLT and filtered from the Lifecycle console log. With `diagnostic` or `remote-diagnostic`, copy `lifecycle.log.1` before `lifecycle.log` if the ring rotated. The short run and one process epoch per capture keep the timing windows comparable. [DLT capture](../../../docs/deployment.md#logging-profiles-and-datarouter)

```sh
python3 deploy/qnx/rpi5/summarize_movenet.py run.log --warmup 10
```

`MOVENET_LOAD_NS` measures dynamic library loading, model mapping and interpreter creation. `MOVENET_FIRST_NS` measures the first frame's full processing time, including tensor allocation in preprocessing. Per-frame records time preprocessing, Invoke, postprocessing and successful LoLa publication separately. `SCREEN_POST_NS` uses the return from a successful Screen post as the presentation endpoint. The asynchronous post measures application-to-Screen latency and excludes HDMI scanout and panel response.

Check `SCREEN_STATS` for busy buffers and replaced submissions. Compare raw and overlaid capture-to-post distributions and check that Screen sequences advance within each camera epoch. The summary can also read historical paced-viewer logs with five-field `SCREEN_POST_NS` and `VIEW_HISTORY` records.

From serial, record `pidin times` twice around a known wall-clock interval, `pidin mem` for the process mappings and `pidin info` for total and free memory. Aggregate CPU with the pinned SDK's `top -b -i 6 -D 10`, staged as a serial diagnostic if needed. Report per-process CPU as a percentage of one core and system utilization as a percentage of all four cores. Keep shared mapping sizes separate when interpreting process memory. [QNX pidin](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/p/pidin.html) · [QNX top](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/t/top.html)

Repeat the chosen profile for at least 20 minutes and record ambient conditions and cooling. From the privileged serial console use the matching BSP's `mbox-bcm temperature`, `mbox-bcm clockratemeasured:3` and `mbox-bcm throttled` when the diagnostic is available. Sample at regular intervals alongside inference and camera rates. Preserve the immutable policy for acceptance. If a probe requires additional permissions, collect the evidence separately before considering a narrowly scoped grant. [QNX mailbox utility](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/mbox-bcm.html) · [Policy collection](../../../docs/security.md#policy-development-for-hardware-and-services)

### Standalone hardware diagnostics

PR #17 verified both probes under the enforced immutable policy. Use them for isolated driver diagnostics after stopping Launch Manager so that managed capture has released its exclusive handle and the viewer has released its window. [Probe evidence](../../../docs/verification/pi5-bring-up.md#raspberry-pi-5-screen-and-imx708-prerequisites)

With power disconnected, attach a Pi Camera Module 3 (IMX708) using the Pi 5 22-pin to 15-pin cable. Attach a powered HDMI display to HDMI0 and connect the debug UART. Boot with Ethernet unplugged and capture the entire serial console log. After the shell opens, wait for the applicable boot steps and run Screen first.

```sh
/opt/score-vision/lifecycle/bin/policy_exec
pidin -F '%a %e %48_ %n'
ls -l /dev/pci /var/run/rp1-msix.ready /dev/fan /dev/dri/card0 /dev/dri/card1 /dev/screen/command
timeout 20 rpi5-probe screen
echo "screen exit=$?"
ls -l /dev/i2c4 /dev/i2c6 /dev/sensor
timeout 60 rpi5-probe camera
echo "camera exit=$?"
grep -E 'READY|OVERLAY' /var/score-vision/lifecycle.log | tail -n 12
ls -l /var/score-vision/render/latest.ppm
```

- Screen should show ten seconds of moving color bars and report UID/GID `21003:21003`, RGBA8888, stride, successful nonblocking posts, busy dequeues and maximum post time. Record the HDMI port and whether the colors and motion are correct.
- Camera should report UID/GID `21001:21001`, enumerate formats, resolutions and rates for the available IMX708 units, and attempt 640 × 480 NV12 at 30 FPS if advertised. Otherwise it measures the configured CTI default of 2304 × 1296 NV12 at 30 FPS. Record the actual rate, first and last sensor timestamps in microseconds, Y and UV strides, UV offset, minimum image span, reported drops and cadence gap estimate. The image span is derived from the descriptor through the last UV pixel. Check that the viewfinder produces frames again after stop, close and reopen.
- Reconnect Ethernet, check `ifconfig cgem0`, and confirm that PPM overlays continue. Verify DataRouter on a cold boot with DHCP or start it manually after a late link as described above.

If `pci-start` fails, capture the PCI log and policy events during a board-start retry from serial. Status 164 is the SDP 8.0.5 server's `PCI_ERR_NO_MODULE`, which can also follow a failure during the hardware module's initialization. Check that the PCI endpoint and RP1 ready marker are absent before retrying. Reboot before retrying if the PCI log shows `PCI_ERR_SERVER_ID_IN_USE` after a crash. [QNX PCI logging](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.pci_server/topic/envars.html) · [QNX security monitor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolmonitor.html)

```sh
ls -l /etc/system/config/pci/pci_server.cfg /lib/dll/pci/pci_hw-bcm2712-rpi5.so*
if [ ! -e /dev/pci ] && [ ! -e /var/run/rp1-msix.ready ]; then
    timeout 30 secpolmonitor -apnv > /tmp/rpi5-board-policy.log 2>&1 &
    monitor=$!
    sleep 1
    PCI_BASE_VERBOSITY=4 /proc/boot/start-board.sh
    wait "$monitor" || :
    cat /tmp/rpi5-board-policy.log
fi
slog2info > /tmp/rpi5-board-slog.log
grep -Ei 'pci[-_]server|msix|drm|screen|sensor' /tmp/rpi5-board-slog.log | tail -n 120
```

Once board startup completes, use these commands to capture policy and driver diagnostics during the unprivileged probes.

```sh
timeout 90 secpolmonitor -apnv > /tmp/rpi5-multimedia-policy.log 2>&1 &
monitor=$!
timeout 20 rpi5-probe screen
timeout 60 rpi5-probe camera
wait "$monitor"
cat /tmp/rpi5-multimedia-policy.log
slog2info | grep -Ei 'drm|screen|sensor|imx708|pisp|csi|i2c|pci' | tail -n 120
```

For a boot-only failure, capture from the first `VISION_BOOT` line and include the driver slog records. Use the [selective policy-collection image](../../../docs/security.md#policy-development-for-hardware-and-services) when a service needs to complete its lifecycle before permissions can be reviewed. Use the enforced multimedia image, physical board, HDMI display and Camera Module 3 for acceptance.

The physical Screen and IMX708 probes passed before shutdown and after reboot under immutable policy. The [verification status](../../../docs/verification/pi5-bring-up.md#raspberry-pi-5-screen-and-imx708-prerequisites) records the board results.

### Multimedia shutdown and reboot

After the managed acceptance run or standalone diagnostics, capture the running types and credentials. Expect `520:21003` for DRM and Screen, `521:21001` for Sensor Framework and `0:21001` for each camera I²C driver. Stop Launch Manager first. Run the blocks below in the same serial shell so the helper can look up each multimedia PID by runtime type.

```sh
pidin -F '%a %48_ %n'
pidin users

stop_multimedia_type() {
    process_list=$(pidin -F '%a %48_ %n') || return 1
    service_pid=$(printf '%s\n' "$process_list" |
        sed -n "s/^[[:space:]]*\\([1-9][0-9]*\\)[[:space:]][[:space:]]*$1[[:space:]].*/\\1/p")
    case "$service_pid" in
        ''|*[!0-9]*)
            echo "Expected exactly one process of type $1"
            return 1
            ;;
    esac

    kill -TERM "$service_pid" || return 1
    elapsed=0
    while kill -0 "$service_pid" 2>/dev/null; do
        if [ "$elapsed" -ge 15 ]; then
            echo "$1 is still running at PID $service_pid"
            return 1
        fi
        sleep 1
        elapsed=$((elapsed + 1))
    done
    echo "$1 stopped"
}

runtime=/var/score-vision
kill -TERM "$(cat "$runtime/launch_manager.pid")" &&
    waitfor "$runtime/launch_manager.exit" 40 &&
    cat "$runtime/launch_manager.exit" &&
    [ "$(cat "$runtime/launch_manager.exit")" = 0 ]
```

Continue only after a zero manager exit. **On live Hailo images**, find `/bin/hailo_supervisor` in the current `pidin -F '%a %48_ %n'` output. If running, send `kill -TERM PID` to that supervisor. Signalling a child directly can trigger [automatic recovery](../../../docs/experiments/hailo-qnx.md#automatic-service-recovery). Check that the supervisor, worker and driver have exited and that `/dev/hailo` and `/dev/name/local/vision-hailo` have disappeared.

Now stop the five multimedia services in reverse dependency order.

```sh
stop_multimedia_type rpi5_sensor_t &&
    stop_multimedia_type rpi5_i2c4_run_t &&
    stop_multimedia_type rpi5_i2c6_run_t &&
    stop_multimedia_type rpi5_screen_t &&
    stop_multimedia_type rpi5_drm_t &&
    pidin -F '%a %48_ %n'
```

Confirm that the five processes and their device endpoints disappeared. On a collection boot, save the [collector output](../../../docs/security.md#exercise-the-service-and-collect-evidence) before rebooting. Run `shutdown` from the root serial shell. Boot the same image, verify its policy mode, runtime types and service credentials, and repeat the [MoveNet](#managed-pipeline-acceptance) or [Hailo](../../../docs/quickstart/hailo.md#boot-and-verify-inference) acceptance checks for that image. [QNX shutdown](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/shutdown.html)
