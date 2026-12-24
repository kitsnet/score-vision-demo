# Run live Hailo pose estimation on Raspberry Pi 5

Use `//deploy/qnx/rpi5:hailo_live_image` to run YOLOv8s-pose on a Hailo-8L HAT with QNX 8. The image boots through Pi firmware, enforces an immutable security policy and starts the accelerator services automatically. The managed estimator publishes the same 17 COCO keypoints per person as MoveNet. Camera and viewer need no changes.

## Choose the image

All three [Hailo targets](../../deploy/qnx/rpi5/BUILD.bazel) use the experimental BCM2712 PCI 3.2 module and support firmware boot only.

| Target under `//deploy/qnx/rpi5` | What runs on the accelerator | Policy |
| --- | --- | --- |
| `hailo_live_image` | Live camera inference with automatic service recovery | Enforced, immutable |
| [`hailo_live_policy_collection_image`](../experiments/hailo-qnx.md#live-camera-image) | Live inference with the same supervisor, plus an idle probe executable | Mutable, selective collection |
| [`hailo_policy_collection_image`](../experiments/hailo-qnx.md#physical-probe) | Manually launched probe with a zero-filled input. The managed pipeline defaults to MoveNet. | Mutable, selective collection |

Reserve the collection images for [policy development](../security.md#policy-development-for-hardware-and-services). The standard [MoveNet image](raspberry-pi-5.md) needs no accelerator and uses PCI 3.0. Choose the backend when building the image. A Hailo outage leaves the live image showing raw video until inference returns.

## Prepare and build

1. Start with a Pi 5, Camera Module 3 (IMX708), HDMI0 display, debug UART and known-good SD boot media. Check the [camera and display](raspberry-pi-5.md#boot-and-check-the-physical-pipeline) before adding the HAT. The reviewed [hardware permissions](../security.md#raspberry-pi-5-hailo-trust-boundary) assume the tested single-HAT layout.
2. On x86_64 Linux, activate the [QNX SDP 8.0.5 compiler license](../qnx-sdp.md#prerequisites-on-a-clean-linux-host). Set `distdir` to the private directory with the [staged SDK](../qnx-sdp.md#stage-and-publish) and [Pi multimedia bundle](../qnx-sdp.md#stage-the-raspberry-pi-multimedia-bundle). Reuse both from a MoveNet build.
3. In QNX Software Center, download `com.qnx.qnx800.target.pci.hw.bcm2712/3.2.0.03100T202609100457L` into the package cache. Download-only is sufficient. The [Bazel pins](../../third_party/hailo/dependencies.bzl) select the PCIe driver, firmware, HailoRT 4.14.0 and the Model Zoo v2.11.0 compiled 8L network (HEF). The [model format matters](../experiments/hailo-qnx.md#choosing-an-8l-model).

From the repository root, build with the HUD and local frame diagnostics enabled.

```sh
bazel build --config=qnx-aarch64 --lockfile_mode=error \
  --distdir="$distdir" --distdir="$HOME/.qnx/swupdate/cache/binary" \
  --define=vision_viewer_hud=1 --define=vision_logging=diagnostic \
  //deploy/qnx/rpi5:hailo_live_image
sha256sum bazel-bin/deploy/qnx/rpi5/ifs-rpi5-hailo-live.bin
```

## Boot and verify inference

Keep a backup of the working boot configuration. Copy `ifs-rpi5-hailo-live.bin` alongside the [firmware and device trees](../../deploy/qnx/rpi5/README.md#firmware-boot-files) on the SD boot partition. Compare its SHA-256 with the build output. In the active Pi 5 section of `config.txt`, select `kernel=ifs-rpi5-hailo-live.bin`. Preserve the camera and HAT settings. The repository's [`hailo-config.txt`](../../deploy/qnx/rpi5/hailo-config.txt) selects the diagnostic probe image.

With power disconnected, fit the HAT and connect the camera, HDMI and [serial console](../../deploy/qnx/rpi5/README.md#first-boot-and-development-network). Capture serial from reset. Record the revision, image hash and immutable policy ID. From the serial shell, check the following.

```sh
/opt/score-vision/lifecycle/bin/policy_exec
pidin -F '%a %48_ %n' | grep -E 'hailo|vision_'
cd /var/score-vision
tail -20 hailo.log
grep -E 'READY |HAILO_CONNECTED|HAILO_FIRST_NS' lifecycle.log | tail -12
grep -E 'HAILO_STATS|HAILO_UNAVAILABLE|HAILO_RESUMED|IMX708_STATS|SCREEN_STATS' lifecycle.log | tail -12
```

- **Boot.** Confirm immutable policy activation before Launch Manager and absence of `/dev/secpolgenerate`. Look for the driver in `rpi5_hailo_driver_t`, the worker in `rpi5_hailo_probe_t` and the estimator in `vision_estimator_t`. The worker uses the probe type even though this image omits the probe.
- **Inference.** Role readiness can precede the first frame. Look for `HAILO_CONNECTED`, `HAILO_FIRST_NS` and advancing `HAILO_STATS` in the managed log. The supervisor logs `HAILO inference confirmed attempt=0` on the first successful reply. If it reports a restart, check the attempt number and recent records in both [rotating logs](../deployment.md#logging-profiles-and-datarouter).
- **Display.** Move across the camera view and then leave it. Verify that a single skeleton follows each visible person, the overlay clears and video continues. A zero-person reply counts as a completed inference. The HUD distinguishes `NO PEOPLE` from `NO RECENT RESULTS`.

For inference rate, use `1000 × frames / elapsed_ms` from `HAILO_STATS`. The estimator counts validated replies. Each interval includes any outage and closes on the first success after at least five seconds. `invoke_us` describes only the last invocation. Compare with successful `SCREEN_STATS` posts separately. The [20-minute measurement](../experiments/hailo-qnx.md#sustained-inference-and-serial-console-traffic) used an empty scene and an earlier worker counter.

If the HAT reports `Hailo-8` in HailoRT, check the [device identity observations](../experiments/hailo-qnx.md#observations) before changing models. The tested board's device tree identified a Hailo-8L. The discrepancy remains unexplained.

## Distinguish the two recovery paths

| Fault | What to expect | Evidence |
| --- | --- | --- |
| Managed estimator exits or stops reporting Alive | Launch Manager activates fallback. The State Manager requests FullVision. A new estimator epoch appears while the camera, viewer and healthy accelerator services keep their PIDs. | [Crash](../experiments/hailo-qnx.md#patched-image-cold-boot) and [Alive expiry](../experiments/hailo-qnx.md#alive-supervision-with-hailo-inference) on separate collection boots |
| Worker exits, stalls or loses its driver | The board supervisor replaces the worker or the pair. The same estimator can report `HAILO_UNAVAILABLE` then `HAILO_RESUMED` while FullVision stays active. | [Service faults under immutable policy](../experiments/hailo-qnx.md#supervised-pi-5-results) |

FullVision describes which applications are running. Confirm renewed inference with fresh replies and overlays. The HUD counts automatic FullVision requests, up to four per State Manager process. The board supervisor logs up to three service restart attempts per supervisor process in `hailo.log`.

On an authorized development board, follow the [service fault procedure](../experiments/hailo-qnx.md#automatic-service-recovery) separately from the [managed estimator checks](../../deploy/qnx/rpi5/README.md#demonstration-status-hud). The three service faults consume the supervisor's entire restart budget.

For shutdown, [stop Launch Manager, then the Hailo supervisor, then multimedia](../../deploy/qnx/rpi5/README.md#multimedia-shutdown-and-reboot). Stopping a child first can trigger recovery. To return to MoveNet, restore the saved boot configuration with the board powered down.

[How the worker communicates and recovers](../architecture.md#advanced-hailo-integration) · [Hardware bring-up and fault records](../experiments/hailo-qnx.md) · [Verification limits](../status.md#limits-of-the-results)
