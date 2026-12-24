# Raspberry Pi 5 images and live operation

[Verification status](../status.md)

The build audit identifies assembled images. Each physical run below identifies the firmware and workload used for that measurement. For a new run, follow the [board guide](../../deploy/qnx/rpi5/README.md). For Hailo, see the [image selection and boot instructions](../quickstart/hailo.md) and [physical results by policy and fault](../status.md#hailo-on-raspberry-pi-5). See also [hardware bring-up](pi5-bring-up.md), [MoveNet profile selection](inference.md) and [Ethernet logging](logging.md#raspberry-pi-5-ethernet-capture-on-10-december-2026).

## Image variants and policy comparison

On 24 December 2026, the local QNX SDP 8.0.5 build compared `74223a3` with `8ad642a` using `--config=qnx-aarch64 --lockfile_mode=error --define=vision_viewer_hud=1`. All nine [image targets](../../deploy/qnx/rpi5/BUILD.bazel) passed. The two multimedia pairs and the Hailo probe also passed with `--define=vision_estimator=dummy`. These are assembly checks. The new images were not booted on a Pi.

For each default inference configuration, the before and after `dumpifs -V` inventories matched by path, mode, owner, group and link target. Excluding build timestamps, the only differences were the compiled policy files. All other file digests matched, including startup scripts, collector configurations, Launch Manager configuration, manifests and executables. The previous shell and multimedia report entries matched line for line. The [new audit](../../deploy/qnx/rpi5/audit/verify_image.py) also records the policy and Hailo selections.

| Image group | Entries per image | Boot formats |
| --- | ---: | --- |
| Synthetic | 270 | Firmware and U-Boot |
| Multimedia | 365 | Firmware and U-Boot |
| Multimedia collection | 370 | Firmware and U-Boot |
| Hailo probe collection | 378 | Firmware |
| Live Hailo collection | 361 | Firmware |
| Live Hailo enforced | 355 | Firmware |

The [policy split](../../deploy/qnx/security/README.md#pi-5-policy-composition) preserved all 27 multimedia statements in the reviewed policy and all 29 in the multimedia collection baseline. The source comparison ignored comments, whitespace and ordering and counted repeated statements. Each of the four compiled files differed only in the same four-byte ID repeated in the `PMR1`, `PMA1` and `DRVT` sections. The [compiler](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/s/secpolcompile.html) assigned the IDs automatically. The audit compares the complete packed bytes with the current compiler outputs, including IDs.

| Compiled policy | Previous ID | New ID |
| --- | ---: | ---: |
| Pi reviewed | 2632995929 | 3487152093 |
| Multimedia collection baseline | 4132126440 | 3273453382 |
| Live Hailo collection baseline | 4197818801 | 2994772394 |
| Live Hailo enforced | 2263495609 | 2300490705 |

All 19 Linux portable checks passed, including seven [image audit cases](../../deploy/qnx/rpi5/audit/image_audit_test.py). Four additional runs supplied conflicting expectations to the verifier on real images. It rejected a wrong compiled policy, a collection image presented as enforced, a live Hailo collector paired with the multimedia configuration and a synthetic image presented as live Hailo. None produced a flashable file or report.

## Estimator packaging

During the [estimator split](https://github.com/kitsnet/score-vision-demo/pull/56), five AArch64 images passed local audits. The synthetic, multimedia and Hailo probe images contained the standard estimator. Both live Hailo images contained the native client, worker, supervisor and `--hailo` launch argument. Within each group the installed estimators matched apart from ELF physical addresses. Both live images passed the subsequent logging change's audits. The immutable variant booted during the [UART recovery check](../experiments/hailo-qnx.md#worker-recovery-during-a-long-uart-read).

## Raspberry Pi 5 image audit · 16 December 2026

The copyright and SPDX headers added in PR #28 left 12 script hashes and three Bazel extension fingerprints stale. The new [source test](../testing.md#middleware-independent-unit-tests) reported all 12 mismatches before the review was updated and passed afterward. The extension refresh preserved all dependency pins.

The [PR #29](https://github.com/kitsnet/score-vision-demo/pull/29) local build used QNX SDP 8.0.5, remote diagnostic logging and strict Bazel lockfile checks. All six [Pi image targets](../../deploy/qnx/rpi5/README.md) ran `mkifs` and passed the packed IFS audit. Both multimedia configurations used MoveNet. Only the two diagnostic policy collection reports resolved `secpolgenerate`. Firmware uses `.bin` and U-Boot uses `.raw`.

| Locally audited image | Bytes | SHA-256 |
| --- | ---: | --- |
| `ifs-rpi5.bin` | 39,554,040 | `384eb518183d2699ffc3e8fc28ccfbd989b814f146e4bca18e2d2494e3ce40d9` |
| `ifs-rpi5.raw` | 39,554,040 | `5bd7fabf0a1c927d236fdb886f06e326d9c7bd54899c7d98458cd8fb3f915f46` |
| `ifs-rpi5-multimedia.bin` | 86,030,152 | `1c70721958a6ef9fa9ea2f377272ae06dec24a87111c4998cdd647d6d1d796d4` |
| `ifs-rpi5-multimedia.raw` | 86,030,152 | `c1ee51dc08d276a4e198304a4c1bea596e0988d80c93139715c420ec758853e5` |
| `ifs-rpi5-multimedia-policy-collection.bin` | 86,263,900 | `6765fd6fde08e4a0113df5d6ef4810e83ef97e436d405fe3501e951fd8af252a` |
| `ifs-rpi5-multimedia-policy-collection.raw` | 86,263,900 | `56a9f65a1e56f68c40c0aa093a61a76b752a7f766b4133529ece33f8f21fd5cd` |

These hashes identify this build. The images were not booted on hardware. Earlier physical measurements apply to the images tested at the time.

### Hosted synthetic images

The [AArch64 job on main](https://github.com/kitsnet/score-vision-demo/actions/runs/49847308496/job/153597275852) checked out `3ccf1f2637dc4f4cf601fc8ecdd1f04fdc20d662` after PR #29. It recorded both synthetic images on 16 December 2026. Their sizes matched the local outputs above, but their digests differed. No physical boot was part of this job.

| Hosted image | Bytes | SHA-256 |
| --- | ---: | --- |
| `ifs-rpi5.bin` | 39,554,040 | `e3df0c1354cddabe9803929b3ee531f3c1b934013a48a59489fffb8deffdb21e` |
| `ifs-rpi5.raw` | 39,554,040 | `45b03ce957e950acbf4f901c554800eebe7660de082f7f0d7379c4025a5846ba` |

## Managed Raspberry Pi 5 multimedia pipeline

The MoveNet integration cross-built the TensorFlow Lite 2.16.1 C library with the existing QNX SDP 8.0.5 AArch64 toolchain. The build linked against the image's existing QNX system libraries and produced native NEON code. The enforced firmware and U-Boot images passed the packed IFS audit with the model and exported C API. The firmware test image used a 256-pixel long edge, two threads, and SHA-256 `62db29d14c63ad27f7c53bbd348451cb83f2dcab865d0e48dc843089fb69b6bf`. Both dummy multimedia image variants also passed the IFS audit. [Inference sources and acceleration](../../third_party/tflite/README.md) · [Physical acceptance and measurement procedure](../../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance)

A Linux replay through genuine LoLa shared memory matched real two-person poses at long edges of 256 and 192 pixels. Killing the estimator between those runs let raw video advance and preserved the camera epoch when the real estimator returned. The fixture used the existing Linux TensorFlow Lite C library. The portable tests and the separate native standalone LoLa restart test also passed. Physical performance and recovery measurements use the PR #18 managed multimedia baseline described below.

### Demonstration status HUD

The HUD model, viewer, manifest and formatting tests passed. The separate Linux standalone restart test passed over LoLa shared memory. In managed Linux Docker runs over LoLa, the viewer reported RawVision with the correct recovery reason after estimator SIGKILL and SIGSTOP, then retained the reason, duration and request count after FullVision settled. A focused standalone MoveNet replay showed `NO RECENT RESULTS` before the estimator started and `NO PEOPLE` with a nonzero pose result rate for an empty scene. [HUD acceptance procedure](../../deploy/qnx/rpi5/README.md#demonstration-status-hud)

The separate autonomous crash and authorization test and the supervision test passed locally under x86_64 QNX KVM with LoLa shared memory. Under the immutable policy, the new Status event was readable as the viewer and denied as the estimator before and after crash recovery. [Authorization model](../security.md#integration-assumptions-and-enforcement)

On December 7, 2026, the physical Pi 5 booted the HUD-enabled QNX SDP 8.0.5 MoveNet firmware image from SD. The image passed the packed IFS audit and had SHA-256 `106af100c7ad0ba8c103b141459fc2796e83b15681bc8ce7fadc804066cb6e5d`. One estimator SIGKILL and one SIGSTOP were sent from the serial console. The viewer reported RawVision with the estimator unavailable and kept the correct reason after FullVision returned in both cases. SIGKILL showed `UNEXPECTED PROCESS EXIT` and request count 1. SIGSTOP caused native Alive expiry and a Launch Manager force-stop, then showed `ALIVE SUPERVISION FAILURE` and request count 2. Both durations displayed 3.04 s from settled fallback to settled FullVision. The camera and viewer PIDs stayed fixed, MoveNet overlays resumed with a replacement estimator over LoLa, and Screen continued posting at about 30 FPS through both interruptions. The observer confirmed moving HDMI video and the retained supervision label and counter after recovery.

### Low-latency live presentation

The managed Pi viewer uses live mode. A portable policy test and a Linux PPM replay with MoveNet at 192 pixels and one thread passed. The replay used genuine LoLa shared memory and rendered 79 of 79 camera publications in the sampled moving scene and 61 of 61 in the empty scene. After overlay expiry during estimator SIGKILL, the viewer rendered 27 of 29 camera publications in the sampled interruption. Overlays returned with a new estimator epoch. The camera epoch and both video process IDs were stable, and the viewer rendered zero repeated or regressing frame IDs. The exact matcher, separate standalone LoLa restart test, and Pi 5 firmware image build and audit passed.

The live firmware IFS, SHA-256 `af8d556e87a060f32b3c04a7ffbbf16b4dc92d554580345f806b95690911a440`, booted from SD on the physical Pi 5 with immutable policy `2605651840`. IMX708 published 768 × 432 NV12 at 30 FPS through genuine LoLa shared memory. Screen posted to a 1920 × 1080 display. MoveNet used the same 192-pixel input and one thread as the selected profile.

| Screen capture | Posts/s | Inter-post interval median / P95 / P99 | Capture-to-post median / P95 / P99 | Displayed pose age median / P95 / P99 |
| --- | ---: | ---: | ---: | ---: |
| Live, continuous movement | 30.03 | 33.89 / 39.73 / 43.61 ms | 21.99 / 26.58 / 29.01 ms | 152.64 / 188.06 / 190.20 ms |
| Live, empty scene after overlay clears | 30.03 | 33.83 / 39.65 / 42.24 ms | 22.08 / 26.52 / 28.03 ms | — |
| Live, window spanning estimator SIGKILL and recovery | 30.04 | 33.99 / 39.95 / 43.35 ms | 21.37 / 26.78 / 29.59 ms | 152.46 / 188.35 / 190.70 ms |
| Historical paced playback, mixed scene | 17.63 | 54.42 / 108.16 / 118.14 ms | 265.35 / 273.34 / 275.84 ms | — |

During movement, all 382 inference results detected a person and all 907 consecutive Screen posts included an overlay. In the empty-scene transition, the first raw post followed the first zero-person publication by 29.94 ms, and the sample ended with 845 consecutive raw posts. After SIGKILL, the last pose aged out and Screen posted 98 consecutive raw frames at 30.02 FPS. The first overlay with the replacement estimator epoch arrived 3.50 s after the fault marker. Camera and viewer PIDs and the camera epoch remained stable. Across the three live samples, Screen reported zero replaced, busy or unavailable submissions. Posted frame sequences advanced by one and the oldest displayed pose was 216.30 ms at the successful post. The live results use application submission to Screen as the endpoint. [Measurement procedure](../../deploy/qnx/rpi5/README.md#measure-live-presentation)

### PR #18 dummy-inference baseline

PR #17's enforced-policy Camera API transcript confirms that the IMX708 advertises 1536 × 864 NV12 at 30 FPS. The managed provider requests that mode and downsamples to packed 768 × 432 NV12. The portable downscaling test covers tight and padded Y and UV strides, a gap between the planes, separate U and V filtering, and invalid input layouts. The multimedia viewer uses the existing RGB renderer and QNX Screen. Both roles use the identities and policy established in PR #17.

The physical Pi 5 booted the managed firmware IFS from `b66d50a` with SHA-256 `b136b15ef95001cc742ed5b21298c10a36f6d8cb742fedc0e89166749cd2e210`. Immutable policy `2605651840` was active. Ethernet reported no carrier and HDMI was disconnected. All four roles reached ready under their configured credentials before IMX708 started. Camera unit 2 negotiated 1536 × 864 NV12 at 30 FPS with 1,536-byte Y and UV strides and UV offset 1,327,104. The viewer matched camera frames and dummy poses through genuine LoLa shared memory. Screen reported a 1024 × 600 logical display and accepted 768 × 432 buffers.

| Headless sample | Frames | Measured rate | Process CPU, percent of one core |
| --- | ---: | ---: | ---: |
| Camera callbacks and LoLa publications | 1,052 each in 35.014 s | 30.05 FPS each | 4.36% camera provider |
| Viewer renders and Screen posts | 451 each in 35.039 s | 12.87 FPS each | 6.40% viewer |

The seven steady-state intervals recorded zero invalid frames, inferred cadence gaps, driver or publication drops, timestamp fallbacks, Screen buffer contention or discarded submissions. Camera API timestamps passed the monotonic-domain and increasing-order checks throughout the sample.

SIGKILL of the estimator produced 77 advancing raw renders through fallback. The original camera epoch and both video process IDs survived, and synchronized overlays resumed with a new estimator epoch. A separate camera-provider SIGKILL produced a new camera PID and epoch. The original viewer kept its subscription and rendered 102 overlays matched to the replacement stream in the captured recovery window. Suspending the estimator separately produced an Alive expiry and manager-initiated termination, followed by raw video and restored overlays.

Stopping Sensor Framework for 12 seconds left the managed roles running. The viewer reported `CAMERA_OFFLINE` and stopped posting as frames expired. On the first image, Camera API returned `EBADF` when closing the disconnected handle and `EFAULT` on repeated close attempts. A manual replacement of the camera provider restored capture from the restarted Sensor Framework. The updated provider discards handles reported invalid and retries opening the camera. Three consecutive unexpected close failures exit the provider so Lifecycle can recover it. On the final HDMI-connected image, a second 12-second outage logged `IMX708_HANDLE_INVALID` and `CAMERA_OFFLINE`. The Screen window cleared its visible flag and stopped posting. Restarting Sensor Framework restored the same window, camera epoch and all vision PIDs without a Lifecycle recovery request.

Launch Manager exited with status zero on SIGTERM, and Sensor Framework, both camera I²C instances, Screen and DRM exited in reverse dependency order. The same firmware booted again under immutable policy `2605651840`. All four roles reached ready, new camera and estimator epochs appeared in matched overlays, and Screen resumed posting with Ethernet still disconnected.

On the next HDMI-connected boot, the maintainer saw live camera video and a moving green dummy skeleton, with red and blue reversed. Screen reported a fully visible 768 × 432 stream on a 1920 × 1080 display. The viewer now packs Screen's `RGBA8888` format as `0xAARRGGBB` using B, G, R, A byte order on the Pi. A portable test checks red, blue and the overlay color. The corrected firmware passed the IFS audit with SHA-256 `961b5a67afaa58a2a30296dc11976114e0549a5566c84471c22be8deb3f5ae3a`. The maintainer confirmed normal color reproduction on the corrected firmware. Screen reported a 768 × 432 source viewport, a 1920 × 1080 destination rectangle with no cropping, and a visible window. The board used immutable policy `2605651840`, with Ethernet carrier absent. [Qt's QNX buffer mapping](https://raw.githubusercontent.com/qt/qtbase/dev/src/plugins/platforms/qnx/qqnxbuffer.cpp) · [Packed pixel layout](https://doc.qt.io/qt-6/qimage.html#Format-enum)

| Corrected HDMI sample | Frames | Measured rate | Process CPU, percent of one core |
| --- | ---: | ---: | ---: |
| Camera callbacks and LoLa publications | 1,051 each in 35.017 s | 30.01 FPS each | 4.63% camera provider |
| Viewer renders and Screen posts | 449 each in 35.040 s | 12.81 FPS each | 6.27% viewer |

The corrected HDMI sample recorded zero drops and timestamp fallbacks. Separate ten-second samples of the first image showed the DRM service using roughly one core both with HDMI disconnected and with HDMI connected.

With HDMI connected, estimator SIGKILL again produced 77 advancing raw renders. The Screen worker posted 102 images in the five-second interval spanning fallback and overlay recovery, with zero busy or discarded submissions. SIGKILL of the camera produced a new epoch starting at sequence one. The same viewer PID rendered 76 overlays matched to the replacement stream in the captured recovery window. Launch Manager then exited with status zero and the five multimedia services stopped in reverse dependency order. The corrected image rebooted with Ethernet disconnected, returned to FullVision, and resumed HDMI posting and matched overlays with new producer epochs. [Managed multimedia acceptance](../../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance)
