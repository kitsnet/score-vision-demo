# Hailo-8 family on QNX

The manual `//third_party/hailo:qnx_build` target prepares the inputs for a Raspberry Pi 5 hardware experiment. The standard Pi images stay on BCM2712 PCI 3.0 and the estimator stays on MoveNet. It produces no boot image and runs no inference.

## Reproduce the build

Use a Linux x86_64 host with the [licensed QNX SDP 8.0.5 archive and activated compiler](../qnx-sdp.md#prerequisites-on-a-clean-linux-host). The [QNX driver](https://github.com/qnx/hailo8-qnx-pcie-driver/tree/bab8c63a8cc1da58b23b4f166825ce56812d4692) requires the experimental BCM2712 PCI 3.2 module. Download package `com.qnx.qnx800.target.pci.hw.bcm2712/3.2.0.03100T202609100457L` with QNX Software Center. Download-only is sufficient. Keep the existing SDK installation and the private CI archive unchanged.

With the SDK staged in `$distdir` and the PCI package in the Software Center cache, run from the repository root:

```bash
bazel build --config=qnx-aarch64 --lockfile_mode=error \
  --distdir="$distdir" --distdir="$HOME/.qnx/swupdate/cache/binary" \
  //third_party/hailo:qnx_build
```

Bazel fetches the remaining inputs by digest. Keep licensed packages and generated binaries out of Git. The [pins](../../third_party/hailo/dependencies.bzl) are separate from the [standard Pi image dependencies](../../deploy/qnx/rpi5/dependencies.bzl).

## What the build covers

- The standalone `/dev/hailo` PCIe resource manager uses GNU C11 for the driver's `typeof` alignment macro and links against the SDK's PCI, SMMU and slog2 libraries.
- [QNX HailoRT 4.14.0](https://github.com/qnx-ports/hailort/tree/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2) builds as a shared library. The [port's dependencies](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/pre_build/external/CMakeLists.txt) include spdlog, readerwriterqueue, pevents and protobuf-lite. Host protoc 3.19.4 generates the HEF and scheduler messages for the matching target library. The build excludes the service, CLI, Python and GStreamer.
- The port's C virtual streams example checks that a consumer can link to the public API. Its sample network is outside the build.
- The PCI module and [Hailo firmware](https://github.com/hailo-ai/hailort-drivers/blob/v4.14.0/download_firmware.sh) are separate inputs. The firmware has the Hailo-8 header magic `0x1dd89de0` and version fields 4 and 14. The driver expects `/lib/firmware/hailo/hailo8_fw.bin`.

The runtime output is named `libhailort.so`. Its ELF soname and the example’s dependency are both `libhailort.so.4.14.0`. Use the versioned name when staging it. PCI 3.2 replaces the hardware module only. The client library remains `libpci.so.3.0`. A fresh output directory with repository downloads disabled produced all three AArch64 binaries. An ELF check found the driver and runtime’s required system libraries in the [Pi image manifest](../../deploy/qnx/rpi5/system.build). The pinned SDK libraries supplied all 80 required dynamic symbols in the new PCI module, including those from the PCI client. This check cannot establish compatibility during PCI server startup.

## Choosing an 8L model

HailoRT 4.14 [requires HEF header version 0](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/src/hef/hef.cpp#L367). The first eight bytes of the [v2.19.0 YOLOv8s-pose HEF](https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v2.19.0/hailo8l/yolov8s_pose.hef) are `01 48 45 46 00 00 00 02`. The last four bytes encode version 2 in network byte order. That file fails the version check.

Two older YOLOv8s-pose files passed a static inspection. Both have version 0, the declared payload length and MD5, and [architecture 3 (Hailo-8L)](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/hef.proto#L80). Their required extension IDs 0, 3, 4, 12 and 26 appear in the [runtime's supported list](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/src/hef/hef_internal.hpp). Only the Hailo diagnostic images download the v2.11.0 model.

| Model Zoo HEF | Compiler SDK | File SHA-256 |
| --- | --- | --- |
| [v2.10.0](https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v2.10.0/hailo8l/yolov8s_pose.hef) | 3.26.0 | `93dd32a1925aeb6a298ccdd966299c78f99a9a05851df1eb3a0d9b6245619ec3` |
| [v2.11.0](https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v2.11.0/hailo8l/yolov8s_pose.hef) | 3.27.0 | `822b23156945120a14dd8f21ddc89cb0f01ef869d619d3a88ee706cdf1c13f6b` |

## Physical probe

Build the separate firmware image with the same SDK and package cache as above.

```bash
bazel build --config=qnx-aarch64 --lockfile_mode=error --define=vision_viewer_hud=1 \
  --distdir="$distdir" --distdir="$HOME/.qnx/swupdate/cache/binary" \
  //deploy/qnx/rpi5:hailo_policy_collection_image
```

Keep the known-good image and a copy of the original boot configuration. Copy `bazel-bin/deploy/qnx/rpi5/ifs-rpi5-hailo-policy-collection.bin` to the boot partition, verify its digest and select it with the Pi 5 `kernel=` line in [config.txt](../../deploy/qnx/rpi5/hailo-config.txt). Preserve the board's camera and HAT settings. This image uses a mutable [collection policy](../security.md#policy-development-for-hardware-and-services). The collector starts with the reviewed policy, retaining Screen and Sensor channel labels. Only the PCI server, Hailo driver and probe have [selective exceptions](../../deploy/qnx/security/collection/hailo.cfg). The Hailo processes start manually from the serial shell.

```sh
pci-tool -v
pe=/opt/score-vision/lifecycle/bin/policy_exec
LD_PRELOAD=/lib/dll/secpol-preload.so "$pe" rpi5_hailo_driver_t /sbin/hailo8-qnx-pcie-driver &
hpid=$!
waitfor /dev/hailo 10
slog2info | grep -i hailo | tail -18
HAILORT_LOGGER_PATH=NONE LD_PRELOAD=/lib/dll/secpol-preload.so "$pe" rpi5_hailo_probe_t /bin/hailo_probe
echo "probe status=$?"
```

Check for both RP1 and the accelerator before starting the driver. Require the firmware load or already-loaded message, a live driver and a successful probe exit. The probe prints device identity, virtual stream shapes, formats and quantization, runs one zero-filled frame and releases the network and device. `HAILORT_LOGGER_PATH=NONE` prevents attempts to write log files on the read-only IFS. Repeat the probe, then stop the idle driver with `kill -TERM "$hpid"`. Check that the PID and endpoint disappear before repeating the driver and probe steps. Capture `/dev/secpolgenerate/policy` and `/dev/secpolgenerate/errors` after shutdown. Follow the [multimedia shutdown sequence](../../deploy/qnx/rpi5/README.md#multimedia-shutdown-and-reboot) and restore the original boot configuration for normal use.

## Observations

On the first cold boot, QNX enumerated RP1 at bus 1 (`1de4:0001`) and the [accelerator](https://github.com/qnx/hailo8-qnx-pcie-driver/blob/bab8c63a8cc1da58b23b4f166825ce56812d4692/src/fw/nnc.c#L163) at bus 3 (`1e60:2864`). The driver enabled MSI on IRQ 287 and loaded firmware 4.14.0. The first probe required an 8L identity and stopped before inference. A revised probe transferred to RAM over serial succeeded twice, then once more after terminating and restarting the idle resource manager.

HailoRT returned `0000:03:00.0`, architecture 1, board name `Hailo-8` and empty part and product strings. It warned that the 8L network underuses Hailo-8. The [runtime accepts 8L networks on either variant](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/src/device_common/device_internal.cpp#L714). Successful execution alone cannot identify the SKU.

An independent check on the second boot identified the HAT as **Hailo-8L**. The Pi firmware device tree contained `/hat_type1/product` with value `Raspberry Pi AI Hat, Model Hailo-8L`, consistent with the [13 TOPS model](https://www.raspberrypi.com/documentation/accessories/ai-hat-plus.html). A temporary read-only helper used QNX `walk_asinfo("fdt", ...)`, mapped only that entry with `PROT_READ` and read the product with libfdt. The older `/hat` path was absent. The [runtime parses the firmware identity response](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/src/device_common/control.cpp) separately. The cause of the mismatch is unknown. Keep using 8L HEFs.

The [driver disables notification waits](https://github.com/qnx/hailo8-qnx-pcie-driver/blob/bab8c63a8cc1da58b23b4f166825ce56812d4692/src/fw/nnc.c#L767) for these HATs. Its disabled-wait log coincided with HailoRT reporting `HAILO_DRIVER_FAIL(36)` on the notification reader. Inference still completed.

The HEF has a 640 × 640 × 3 uint8 input and nine outputs. Each grid has three tensors with separate quantization parameters.

| Grid | Box distribution, 64 uint8 channels | Score, 1 uint8 channel | Keypoints, 51 uint16 channels |
| --- | --- | --- | --- |
| 80 × 80 | conv43 | conv44 | conv45 |
| 40 × 40 | conv57 | conv58 | conv59 |
| 20 × 20 | conv70 | conv71 | conv72 |

The first image reused the multimedia collector's relabeled channels while keeping multimedia services restricted. Sensor initialization could not connect to Screen and camera startup returned error 2. The revised image uses the reviewed channel labels. On the second cold boot (IFS SHA-256 `e5d9dd1e06090bc9051f983a94e03148b4822ae717ecebc7641c48d095996f3a`), the packaged probe passed twice and again after driver restart. The driver reported firmware already loaded on restart. The managed MoveNet estimator logged its first inference. IMX708 published 150 frames and Screen posted 150 in a five-second interval. Both continued across driver restart. The collector still recorded Screen trace path requests and DRM peer-memory denials during inspection. No application permissions were added.

The probe mapped dynamically allocated physical RAM during inference. Avoid copying observed addresses into a permanent policy. Resolve the DMA access model before granting any managed process accelerator access. The live image below exercises pose decoding separately. Accuracy, timing and enforced operation require their own evidence.

## Live camera image

Build from the repository root with the same package cache as the probe.

```bash
bazel build --config=qnx-aarch64 --lockfile_mode=error --define=vision_viewer_hud=1 \
  --distdir="$distdir" --distdir="$HOME/.qnx/swupdate/cache/binary" \
  //deploy/qnx/rpi5:hailo_live_policy_collection_image
```

Keep the known-good MoveNet IFS and a backup of the boot configuration. Copy `bazel-bin/deploy/qnx/rpi5/ifs-rpi5-hailo-live-policy-collection.bin` to the boot partition and compare SHA-256 digests before selecting `kernel=ifs-rpi5-hailo-live-policy-collection.bin` in the Pi 5 section. Restore the original Pi 5 kernel line for normal operation. This image has a mutable diagnostic policy. The board script starts the driver and worker automatically. Leave the standalone probe idle while the worker owns the device.

Launch Manager passes `--hailo` to the estimator. The worker uses one persistent set of virtual streams for the pinned 8L HEF. It centers the RGB image in a 640 × 640 square with padding value 114. Each head uses its own quantization. Following the [Hailo YOLOv8 pose decoder](https://github.com/hailo-ai/hailo_model_zoo/blob/master/hailo_model_zoo/core/postprocessing/pose_estimation_postprocessing.py), the worker converts four 16-bin distributions to box distances and applies a sigmoid to joint visibility. This experiment accepts person scores of at least 0.35 and suppresses boxes with intersection over union above 0.5 across all three grids. It removes padding, clears joints outside the camera image and returns at most 16 people.

Check `/var/score-vision/hailo.log` for the supervisor's `HAILO inference confirmed` message. Read `HAILO_STATS` from the estimator's `INFR` context in the managed log. Each report counts validated replies and sums their detections, including frames with zero people. Divide frames by elapsed milliseconds and multiply by 1,000 for FPS. The invocation time in microseconds describes the last frame. The first interval starts when the estimator constructs its client. Reports are emitted on the first successful reply at least five seconds after the previous boundary, so an outage delays the report and counts toward elapsed time.

```sh
tail -20 /var/score-vision/hailo.log
grep -E 'READY|HAILO_|IMX708_|SCREEN_|RAW|OVERLAY' /var/score-vision/lifecycle.log | tail -30
pidin -F "%a %48_ %n" | grep -E "hailo|vision_"
```

Require `HAILO_CONNECTED` and `HAILO_FIRST_NS`, sustained capture and presentation, and visible overlays that follow people and disappear in an empty scene. The first timing interval includes transfer to the worker. Compare estimator PIDs and camera epochs across a managed estimator restart. For shutdown, stop Launch Manager first, then [stop the supervisor](#automatic-service-recovery) and check that both services have exited. Follow the [multimedia shutdown sequence](../../deploy/qnx/rpi5/README.md#multimedia-shutdown-and-reboot) and collect policy observations.

### Live diagnostic observations

The first live boot (IFS SHA-256 `3afc4789a9621f93f7fd957baea954c3e778662cd0e9203936fb0320ba9ef27f`) kept IMX708 and Screen running near 30 FPS while the worker rejected the default layout. HailoRT 4.14 preserves FCR for several outputs in automatic mode. A replacement worker in RAM requested NHWC explicitly. The existing estimator connected and recorded its first inference. Two intervals processed 143 frames each in 5.024 and 5.018 seconds, about 28.5 FPS. Sampled accelerator calls took about 20.4 ms. These are single-frame, closed-loop observations with the estimator's 10 ms sleep, not a throughput benchmark.

The HDMI observer saw extra skeletons around a real person. The 20 × 20 score head (`yolov8s_pose/conv71`) reported a logical and padded width of 20, but its HEF core configuration specifies 20 buffers of 24 bytes. Peaks at offsets 234, 258, 282 and 306 in one frame were a row apart. Interpreting them at a stride of 20 paired them with unrelated boxes and joints. Some incorrect detections scored above 0.9. A RAM-only diagnostic indexed the available scores at stride 24 and cleared unavailable cells. The observer confirmed the overlay followed movement without the earlier duplicates. The managed estimator kept PID 327699 and reconnected across worker restarts. The diagnostic did not retain camera images.

A 400-byte buffer cannot hold all 20 padded rows. The [compatibility patch](../../third_party/hailo/conv71-padding.patch) sets the hardware width for this specific output and layout so the existing HailoRT NHCW-to-NHWC conversion can strip the four padding bytes from each row. The HEF and PCIe driver are unchanged. The worker refuses to start unless the physical score stream reports 480 bytes and a 24-element row. The temporary decoder workaround is absent from the image.

### Patched image cold boot

The Pi 5 cold-booted the image built from `7e7ff78` (IFS SHA-256 `6bd0e4d2e15754b6e0a7d1b76c6f9be3694e75c08989ab926a7851afdc19b5f3`) under selective policy collection. The packaged driver and worker started automatically. The estimator ran as UID and GID 21002 in `vision_estimator_t`, connected and recorded its first inference. The HDMI observer confirmed that the skeleton followed movement without the earlier duplicates and disappeared when the person left the scene.

The worker completed 143 frames in 5.031 seconds and 143 in 5.019 seconds, about 28.5 FPS. The last accelerator calls in those intervals took 20.36 and 20.35 ms. In a steady interval IMX708 published 150 frames in 5.001 seconds and Screen posted 150 in 5.003 seconds at 1920 × 1080 with 768 × 432 buffers. The optional Ethernet link timed out independently. The collector reported Screen trace-path requests.

A managed SIGKILL of estimator PID 327701 triggered RawVision. The State Manager requested FullVision once. Replacement PID 856086 connected to the existing worker and completed inference with a new estimator epoch. The HUD reported 3.04 seconds from fallback to restored FullVision. Camera 327698, viewer 327699, worker 401437 and driver 413706 retained their PIDs. The next steady worker interval reached 143 frames in 5.016 seconds.

### Alive supervision with Hailo inference

On a fresh Pi 5 boot with the packaged Hailo worker under selective policy collection, the only injected signal was SIGSTOP to estimator PID 327699. Launch Manager recorded four consecutive windows with zero Alive indications, marked supervision EXPIRED and forcefully stopped that PID (wait status 9). The viewer reported RawVision with 29.9 video FPS and zero pose FPS. Screen posted 150 frames in the five-second interval spanning fallback and restart.

The State Manager requested FullVision once. Replacement estimator PID 811027 subscribed to Camera, reconnected to the worker and recorded its first inference with a new estimator epoch. Alive supervision returned to OK. The HUD measured 3.04 seconds from fallback to restored FullVision, excluding the missed reporting windows. Camera 327698, viewer 327700, worker 401435 and driver 413706 retained their PIDs. The worker subsequently processed 143 frames in 5.018 seconds. The HDMI observer confirmed that tracking resumed and the HUD retained **ALIVE SUPERVISION FAILURE**.

Launch Manager's LoLa log contained an `Inotify Read() failed` error at initial startup and another at the FullVision request. Neither record included a numeric error code. Both activations completed. The pinned [LoLa discovery loop](https://github.com/eclipse-score/communication/blob/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/score/mw/com/impl/bindings/lola/service_discovery/client/service_discovery_client.cpp#L125-L134) reads again after handling an error. Its [worker test](https://github.com/eclipse-score/communication/blob/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/score/mw/com/impl/bindings/lola/service_discovery/client/service_discovery_client_worker_thread_test.cpp#L200-L224) verifies a second read after an injected generic error. The Pi error's cause and controlled accuracy comparisons remain open.

## Immutable live image

After the supervision run, Launch Manager exited with status zero. The worker and driver stopped, restarted and reached worker readiness, then stopped again before multimedia shutdown. Both Hailo endpoints disappeared. The collector showed changing physical descriptor pages within the BSP's low memory pool, two PCI controller mappings, the HAT register window and IRQ 287. The remaining errors were Screen trace paths. The [policy](../security.md#raspberry-pi-5-hailo-trust-boundary) scopes endpoint registration to the two service names and omits collector plumbing and unrelated Screen requests.

Build with the same prerequisites and HUD setting as the live collector.

```bash
bazel build --config=qnx-aarch64 --lockfile_mode=error --define=vision_viewer_hud=1 \
  --distdir="$distdir" --distdir="$HOME/.qnx/swupdate/cache/binary" \
  //deploy/qnx/rpi5:hailo_live_image
```

Verify the SHA-256 of the copied `bazel-bin/deploy/qnx/rpi5/ifs-rpi5-hailo-live.bin` before selecting `kernel=ifs-rpi5-hailo-live.bin` in the Pi 5 section. Keep a known-good boot option. Confirm that `/opt/score-vision/lifecycle/bin/policy_exec` reports an immutable policy, the collector is absent and the worker and driver run in their intended types. Repeat the [live checks](#live-camera-image) and service restart under enforcement. The standalone Hailo probe is absent from this image.

### Verification on the Pi 5

The HDMI observer confirmed live tracking and a nonzero pose rate. On the subsequent boot, firmware loaded 101166400 bytes from `ifs-rpi5-hailo-live.bin` (SHA-256 `3763e40994582e5c9ee9805ede11937816baf3cebf894f5b7dc804b57be5df86`). QNX reported immutable policy ID 2263495609 before Launch Manager started. The collector endpoint, collector executable and standalone Hailo probe were absent. The worker processed 143 frames in 5.023 seconds. Camera published 150 frames in 5.000 seconds and Screen posted 150 in 5.002 seconds.

Effective abilities showed the driver restricted to the three reviewed physical ranges, IRQ 287 and I/O level 0. The worker had physical access through `0x3defffff` and no interrupt or I/O ability. The estimator ran as 21002:21002 without physical mapping, interrupt or I/O abilities. These are policy and process inspections. This run did not inject unauthorized device requests.

Stopping worker 376858 and then driver 389130 removed both endpoints. The estimator reported `HAILO_UNAVAILABLE` while video continued. After manual restart in the same types, driver 888842 and worker 905237 served the original estimator 303122. It reconnected about 15 seconds after the first unavailable record. Camera 303121 and viewer 303124 also survived. No Alive expiry or recovery request appeared. The worker processed 143 frames in 5.025 seconds. The known notification and device identity warnings recurred on restart. The worker and driver remain outside managed recovery.

### Hailo service faults

On a fresh Pi 5 boot with immutable policy 2263495609, the serial observer injected the following faults in order. The worker processed live camera frames with zero people detected. Frame completions, thread states, connection records and process IDs provided the evidence. All restarts below were manual, using the same policy types and estimator UID as [board startup](../../deploy/qnx/rpi5/start-board.sh).

| Intervention | Observed behavior | Recovery |
| --- | --- | --- |
| Suspend worker 376860 during inference | After three seconds, estimator thread 1 was still in `REPLY` waiting on 376860. | `SIGCONT` restored processing to 143 frames in 5.014 s. The pause ended before the Alive expiry window. |
| Send `SIGKILL` to worker 376860 | Its name remained registered. A replacement started after three seconds failed with `HAILO_DEVICE_IN_USE`. The original worker still had one thread in `REPLY` waiting on driver 389130. | Sending `SIGTERM` to the driver cleared both processes and endpoints. Starting the driver and then the worker restored 141 frames in 5.019 s. |
| Send `SIGKILL` to driver 1097738 during inference | The interrupt thread reported `HAILO_DRIVER_FAIL`. A 500 ms stream timeout and cleanup errors followed. Worker 1114133 exited with `HAILO_TIMEOUT`. Both endpoints disappeared. | Starting the driver and then the worker restored 140 frames in 5.026 s. |
| Send `SIGTERM` to worker 1253397 | The worker exited cleanly and its name disappeared. Driver 1237002 stayed running. | Worker 1347605 reused the driver and processed 143 frames in 5.002 s after warm-up. |

Camera 303121, estimator 303122, viewer 307219 and State Manager 307216 retained their PIDs throughout. Screen continued posting about 30 frames per second during the outages. The sampling intervals above measure throughput after restart. They include no estimate of automatic recovery latency.

On the original channel, the [client](../../apps/pose_estimator/hailo_client.h) requested a 750 ms send and reply timeout but remained blocked beyond that deadline. The [worker](../../apps/pose_estimator/hailo_worker.cpp) handles disconnect pulses and executes inference on its receive thread. A stopped process cannot service cancellation there. This experiment did not test a prolonged suspension through Alive expiry.

For automatic recovery, distinguish an idle camera from a pending inference that has stopped progressing. Allow a clean worker restart to reuse the driver. After an abnormal failure, bound the wait for teardown, check both process exits and endpoint removal, then start the driver before the worker. Confirm recovery with a completed inference. A registered name alone survived a failed worker in this run.

### QNX reply timeout experiment

The [standalone test](../../tests/qnx/reply_timeout.cpp) runs the server and client in separate processes in a minimal QNX 8 x86_64 image. It uses no Hailo hardware, network, Lifecycle or server monitor. Run locally with explicit software emulation.

```sh
bazel build --config=qnx-x86_64 --lockfile_mode=error //tests/qnx:reply_timeout_image
timeout 20s qemu-system-x86_64 -accel tcg -machine pc -cpu max -smp 2 -m 1G \
  -display none -monitor none -serial stdio -nic none -no-reboot \
  -kernel bazel-bin/tests/qnx/reply_timeout.ifs
```

Look for `REPLY_TEST_PASS` on serial. The guest stays up after the test, so the outer timeout ends QEMU with status 124 even on success. A missing pass marker is a failure.

The client arms a 750 ms send and reply timer immediately before `MsgSendv`. After receiving the request the server checks the sending thread with `DCMD_PROC_TIDSTATUS` and requires `STATE_REPLY`. It waits 1250 ms before sampling the state again and replying. On three independent TCG boots, all nine initial state checks passed.

| Channel | First client call, elapsed ms | State before delayed reply | Unblock pulse | Delayed reply |
| --- | --- | --- | --- | --- |
| Default `name_attach` | 1293, 1287, 1287 | REPLY | Yes | Success |
| `_NTO_CHF_DISCONNECT \| _NTO_CHF_UNBLOCK` | 1282, 1278, 1282 | REPLY | Yes | Success |
| `_NTO_CHF_DISCONNECT` | 752, 751, 752 | SEND on retry | No | Failed with `ESRCH` |

Only the last case returned `ETIMEDOUT` before the server replied. All retries received the distinct second result over the same connection. These timings are guest observations under emulation. The Pi test below covers application integration.

The [QNX server-monitor](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/server-monitor.html) can take action against a server that fails to handle an unblock pulse. The revised inference channel requests no such pulse.

### Worker timeout regression check

This procedure reproduces the PR #50 result on an image without automatic service recovery. For current images use the [supervised checks](#automatic-service-recovery). Confirm steady inference and record the estimator, worker and driver PIDs by security type. From the serial shell, set `wp` and `ep` to the current worker and estimator PIDs and suspend only the worker. Use a timed resume so the test finishes without further input.

```sh
r=/var/score-vision
kill -STOP "$wp" && { pidin -p "$ep" threads | head -3; sleep 15; kill -CONT "$wp"; }
sleep 6
grep -E 'HAILO_|EXPIRED|READY pose_estimator|HUD_STATUS|SCREEN_STATS' "$r/lifecycle.log" | tail -15
pidin -F '%a %48_ %n' | grep -E 'hailo|vision_'
```

Require `REPLY` on the worker PID in the first thread sample. Repeat if only the send path was observed. Look for repeated `HAILO_UNAVAILABLE` records near 750000 microseconds, continuous Screen posts and no Alive expiry. Check the worker PID and endpoint after resume. If the worker exited, record its error and restore service before repeating. Require `HAILO_RESUMED` and renewed worker throughput to confirm recovery. An empty scene is sufficient.

#### Pi 5 results

The immutable image from [PR #50](https://github.com/kitsnet/score-vision-demo/pull/50) ran under policy 2263495609 without the collector endpoint. In two 15-second suspensions on the same boot, `pidin` showed estimator thread 1 in `REPLY` on the stopped worker. The first logged calls returned QNX error 260 (`ETIMEDOUT`) after 750277 and 750970 microseconds. Later retries also timed out while the worker was stopped. In the second run, the thread was already in `NANOSLEEP` two seconds into the pause.

| Worker | After SIGCONT | Evidence of recovery |
| --- | --- | --- |
| 376858 | HailoRT reported a 500 ms output stream timeout on `conv43`. The worker exited and the estimator reported error 2. | Manually starting worker 1093653 on the existing driver produced `HAILO_CONNECTED` and `HAILO_RESUMED`. It processed 140 frames in 5.034 s. |
| 1093653 | The worker continued serving requests. | The estimator logged `HAILO_RESUMED` without another `HAILO_CONNECTED`. The same worker processed 143 frames in 5.026 s. |

Neither pause expired Alive supervision. Screen continued posting about 30 frames per second. Camera 303121, estimator 303122, viewer 303123, State Manager 303124 and driver 389130 kept their PIDs. The client timeout protected estimator progress in both cases. Recovery must also account for a worker that exits on resume.

### Automatic service recovery

The two live images start `/bin/hailo_supervisor`. The standalone probe and MoveNet images do not. The [Linux process tests](../../deploy/qnx/rpi5/hailo_supervisor_test.cpp) exercise the production supervisor with substitute child processes, short deadlines and temporary endpoint files. They cover idle operation, worker replacement, pair escalation, startup timeout, driver death, suspension, budget exhaustion, endpoint conflicts and worker replacement with a full or disconnected diagnostic pipe.

On the immutable Pi image, check `pidin -F "%a %48_ %n"` and wait for `HAILO inference confirmed attempt=0` in `/var/score-vision/hailo.log`. Record the managed PIDs and refresh worker and driver PIDs after every fault. Inject one fault at a time, waiting for another confirmed inference and steady frame counts before proceeding.

| Fault | Expected behavior |
| --- | --- |
| TERM the worker | The worker exits and the replacement reuses the driver. |
| STOP the worker during inference | The estimator times out. The supervisor detects missing progress and replaces both services. Leave the worker stopped for the supervisor to handle. |
| KILL the driver | The supervisor stops any surviving worker and launches a fresh pair. |

Check `/var/score-vision/lifecycle.log` for continuing Screen posts, no Alive expiry and renewed pose processing. A registered endpoint alone does not demonstrate recovery. These three replacements use the full budget. On another failure, expect teardown and `HAILO recovery budget exhausted`. Reboot to start a fresh test.

For orderly shutdown, stop Launch Manager first. Identify the supervisor by executable in `pidin` and send it SIGTERM. Wait for the supervisor and both children to exit and verify that `/dev/hailo` and `/dev/name/local/vision-hailo` are absent before stopping multimedia. Terminating a child directly requests recovery while the supervisor is active.

#### Supervised Pi 5 results

The Pi loaded the 101186664-byte image from `7f9fae2` under immutable policy 2263495609. Supervisor 315402 started driver 393243 and worker 405527. The table measures the interval from the first estimator `HAILO_UNAVAILABLE` record to `HAILO_RESUMED` using the log's 100 µs ticks. The interval excludes time spent waiting for the initial error.

| Fault | Driver after recovery | Worker after recovery | Interval |
| --- | --- | --- | --- |
| TERM worker 405527 | 393243 | 782359 | 1.35 s |
| STOP worker 782359 | 884759 | 884763 | 3.96 s |
| KILL driver 884759 | 958491 | 958493 | 2.68 s |

The first STOP sample caught the estimator sleeping. Its next request timed out after 750374 µs. Killing the driver produced HailoRT transfer and cleanup errors before the new pair restored 143 frames in 5.005 s. A fourth fault (TERM worker 958493) exhausted the budget. The supervisor stopped the driver, removed both services and exited. Screen continued posting about 30 frames per second.

A manual supervisor relaunch on the same boot restored inference. KILL of worker 1081366 allowed worker 1138710 to reuse driver 1081365. This run did not reproduce the earlier lingering driver call. STOP of worker 1138710 caught estimator thread 1 in `REPLY`. Its request timed out after 750251 µs. The worker failed with `HAILO_TIMEOUT` on resume. The supervisor replaced both services and inference resumed 3.96 s after the first unavailable record. Camera 303121, estimator 303123, viewer 303124 and State Manager 303122 survived all faults without Alive expiry.

Sending TERM to the supervisor during active inference removed both endpoints, but the worker exited on signal 13. The supervisor had closed its pipe before the worker's final report. The Linux regression test reproduced the same SIGPIPE. The corrected supervisor keeps the reader open through teardown. The regression test now requires successful delivery of the final report.

#### Shutdown verification on the Pi 5

The corrected image from `1dd1503` (SHA-256 `abab201792af07e780ab34c81cb95884d41ea1b832cb57eaf9144f1db46c65ff`) booted under immutable policy 2263495609. To exercise the final report race, the observer kept the managed pipeline running and sent TERM only to the supervisor. Workers 401435, 847894 and 905238 each exited with status zero. Their drivers stopped on TERM and both endpoints disappeared after each shutdown. Immediately before the third TERM, `pidin` showed estimator thread 1 in REPLY on worker 905238. Both supervisors launched from the shell also returned zero.

The observer manually relaunched the supervisor after each intentional shutdown. Estimator 303123 logged three `HAILO_RESUMED` records without Alive expiry. All four managed PIDs stayed unchanged. The final worker processed 143 frames in 5.009 s and Screen posted 150 frames in 5.006 s.

### Sustained inference and serial console traffic

The Pi ran live IMX708 capture, Hailo inference and Screen under immutable policy `2263495609`. The worker and supervisor matched the files extracted from the [corrected image](#shutdown-verification-on-the-pi-5). The observation started about 39 minutes into the boot. The worker reported zero people throughout the steady run. No images were saved.

This run used the earlier worker's five-second serial records. For new runs, use the estimator's `HAILO_STATS` records. Once a minute, sample `pidin info`, the first thread of each process in `pidin mem`, `df -k /tmp_discovery` and the size of `/var/score-vision/lifecycle.log`. Compare sums of counts divided by sums of elapsed times. The worker and Lifecycle counters use independent intervals. Keep serial queries short during measurement.

| Observation | Result |
| --- | --- |
| Worker | 34,463 completed frames in 241 reports covering 1,208.145 s, averaging 28.53 FPS. The first and last 12 reports averaged 28.54 and 28.52 FPS. |
| IMX708 | 36,053 frames published in 240 intervals at 30.03 FPS. One discard and one cadence gap occurred in the same interval. No invalid frames, driver drops or publication drops. |
| Screen | 36,056 posts in 240 intervals at 30.03 FPS. No replacements, busy or unavailable counts. |
| Processes | All 21 snapshots showed the same eight PIDs and unchanged data sizes at the precision of `pidin mem`. The worker showed 84M, driver 36M and supervisor 300K. The sampling pipeline saw 35 processes and 268 threads each time. |
| RAM filesystem | Used space rose by 98 KiB while the [bounded Lifecycle log](../../deploy/qnx/common/bounded_log.cpp) grew by 100,320 bytes. |

There was no inference outage, service replacement or Alive expiry during this interval. The only LoLa inotify error in the log occurred at startup. The snapshots cannot exclude small leaks or establish cleanup across repeated crashes.

After the console tests below, the [read-only BCM2712 AVS probe](../verification/inference.md#sustained-selected-profile) sampled the Pi SoC every ten seconds for two minutes. The 13 readings ranged from 57.30 to 59.50 °C with a median of 58.95 °C. The fan setting was 200 of 255. This separate sample covers neither the accelerator temperature nor the full steady run. Ambient temperature and throttle flags were unavailable.

#### Serial output can stall inference

After the steady run, reading 520 camera and Screen records in one burst over the 115200 baud debug UART coincided with a worker progress timeout. The estimator timed out in 750,493 µs. The supervisor replaced worker 401436 and driver 393243 with worker 2379804 and driver 2379803 on attempt 1. Inference resumed 7.91 s after the first unavailable record. All managed PIDs survived without Alive expiry.

A shorter read of 105 log lines started about 4.46 s after a worker report. A background observer saved thread states to RAM one second into the read. Worker thread 1 was REPLY-blocked on PID 3 (`devc-serpl011-rpi5`) and estimator thread 1 was SEND-blocked on the worker. The estimator timed out in 750,305 µs and resumed 0.57 s after the unavailable record on the same connection. The next worker interval dropped to 106 frames in 5.015 s.

The original worker printed unbuffered statistics on the inference thread after reporting progress. A busy console delayed the next receive long enough to trigger recovery. The [estimator client](../../apps/pose_estimator/hailo_client.h) now reports throughput through `mw::log`. The [worker](../../apps/pose_estimator/hailo_worker.cpp) retains its nonblocking progress pipe and only writes to stderr on fatal failure.

To repeat the check, record the worker, driver and estimator PIDs and wait for steady `HAILO_STATS` reports. Read 105 lines, then 520 lines, over the debug UART. On a fresh boot with a short log, repeat complete records to reproduce the same serial volume. Check for continued five-second reports across both reads, unchanged PIDs, no `HAILO_UNAVAILABLE`, no supervisor restart and no Alive expiry.

#### UART regression with estimator logging

The Pi 5 booted the live HUD image from `20aabf7` (SHA-256 `54f02e5ebab95741fb31bd9c0f67d62b454e683a03c3a2a4743c145caa007d0d`) under immutable policy `2263495609`. The serial observer repeated recent IMX708 and Screen records from the short boot log. The host received exactly 105 and 520 records in the two bursts at 115200 baud.

After excluding the startup interval, all 11 distinct `HAILO_STATS` intervals through the first minute contained 143 validated replies each, totalling 1,573 in 55.199 s (28.50 FPS). Estimator 303121, worker 405532, driver 393242 and supervisor 315402 kept their PIDs, as did Launch Manager, State Manager, camera and viewer. The managed log showed one initial connection, no `HAILO_UNAVAILABLE`, no reconnection and no Alive expiry. The test covered steady inference during console traffic. It did not exercise supervisor diagnostics during a concurrent service failure.

#### Worker recovery during a long UART read

The Pi 5 booted the live HUD image from `7769c67` (SHA-256 `4242f47844bce6b7ccf4bce832a1315cf9d8d17ee316b3758c3879362a303b51`) under immutable policy `2263495609`. A separate writer captured supervisor and child output in the root-only `/var/score-vision/hailo.log`.

The serial shell repeated ten recent IMX708 and Screen records 52 times in RAM, then sent all 520 records over the 115200 baud UART. A background shell sent SIGTERM to worker 421913 one second into the read and saved both logs' recovery records in RAM four seconds later. The snapshot was present when the foreground read finished. It already contained the supervisor's confirmation for attempt 1 and the estimator's `HAILO_RESUMED`.

The worker exited with status zero. Supervisor 376860 reused driver 413726 and started worker 839705. The estimator recorded `HAILO_UNAVAILABLE` at tick 305557 and `HAILO_RESUMED` at 321666, a 1.6109 s interval. Launch Manager and all managed PIDs survived without Alive expiry. Screen posted 150 frames in 5.002 s across the outage. The next four full inference intervals each contained 143 validated replies. This run exercised a busy UART. The full and disconnected log pipe cases were tested separately on Linux.
