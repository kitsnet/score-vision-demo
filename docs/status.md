# Verification status

## Raspberry Pi 5 image audit · 16 December 2026

The copyright and SPDX headers added in PR #28 left 12 script hashes and three Bazel extension fingerprints stale. The new [source test](testing.md#middleware-independent-unit-tests) reported all 12 mismatches before the review was updated and passed afterward. The extension refresh preserved all dependency pins.

With QNX SDP 8.0.5, remote diagnostic logging and strict Bazel lockfile checks, all six [Pi image targets](../deploy/qnx/rpi5/README.md) ran `mkifs` and passed the packed IFS audit. Both multimedia configurations used MoveNet. Only the two diagnostic policy collection reports resolved `secpolgenerate`. Firmware uses `.bin` and U-Boot uses `.raw`.

| Audited image | Bytes | SHA-256 |
| --- | ---: | --- |
| `ifs-rpi5.bin` | 39,554,040 | `384eb518183d2699ffc3e8fc28ccfbd989b814f146e4bca18e2d2494e3ce40d9` |
| `ifs-rpi5.raw` | 39,554,040 | `5bd7fabf0a1c927d236fdb886f06e326d9c7bd54899c7d98458cd8fb3f915f46` |
| `ifs-rpi5-multimedia.bin` | 86,030,152 | `1c70721958a6ef9fa9ea2f377272ae06dec24a87111c4998cdd647d6d1d796d4` |
| `ifs-rpi5-multimedia.raw` | 86,030,152 | `c1ee51dc08d276a4e198304a4c1bea596e0988d80c93139715c420ec758853e5` |
| `ifs-rpi5-multimedia-policy-collection.bin` | 86,263,900 | `6765fd6fde08e4a0113df5d6ef4810e83ef97e436d405fe3501e951fd8af252a` |
| `ifs-rpi5-multimedia-policy-collection.raw` | 86,263,900 | `56a9f65a1e56f68c40c0aa093a61a76b752a7f766b4133529ece33f8f21fd5cd` |

These hashes identify this build. The images were not booted on hardware. Earlier physical measurements apply to the images tested at the time.

## Public-release CI rollout

The repository is public as a source-only distribution. The earlier manual regression on public `main` passed the QNX x86_64 build and all five KVM runtime targets. It staged the locked SDK from private GHCR, verified KVM inside the Bazel sandbox and removed the runner-local compiler license. [Public manual run](https://github.com/kitsnet/score-vision-demo/actions/runs/48396794004)

The protected rollout subsequently verified automatic QNX validation for a same-repository PR. Complete production acceptance of the external-contribution path remains outstanding. [QNX status publication](#qnx-status-publication) · [Owner checklist](publication.md)

In the earlier private rollout, the post-merge run after PR #24 staged the SDK but failed at compiler license staging because the reusable workflow received empty license and download credentials. PR #25 restored forwarding on the trusted reusable workflow calls and added an early credential check. Its 56 local CI policy tests passed. The original release preparation ran 54 policy tests and checked 972 combinations of repository, visibility, configuration, event and cache-maintenance guards. The nine public marker experiment runs are recorded separately. [Private rollout run](https://github.com/kitsnet/score-vision-demo/actions/runs/48370016796) · [PR #25](https://github.com/kitsnet/score-vision-demo/pull/25) · [CI trust decision and experiment](ci-trust-model.md)

## QNX status publication

An earlier production run for PR #26 validated `849826f4`. GitHub regenerated the merge commit with the same parents and tree, leaving the required status attached to the earlier SHA. The isolated GitHub marker experiments reproduced regeneration and verified strict protection with a head status, native checks, base updates and a reviewed fork head. [Earlier QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/48527648991) · [Marker evidence](ci-trust-model.md#required-check-marker-experiments)

[PR #27](https://github.com/kitsnet/score-vision-demo/pull/27) moved `qnx/validation` to the verified PR head. A [one-time metadata-only publisher](https://github.com/kitsnet/score-vision-demo/actions/runs/48565423453) reported the rollout PR’s own validation result while strict branch protection and all five required checks stayed in force. The temporary publisher branch was retired after merge. The `Hackathon-2026` tag preserves the [procedure](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/docs/qnx-status-rollout.md), [publisher template](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/docs/ci/qnx-status-bootstrap.yml) and [publisher tests](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/.github/ci/test_qnx_status_bootstrap.py).

PR #26 then passed the four Linux checks in run `48569765710` and automatic QNX validation in run `48569765721`. The QNX run published a successful `qnx/validation` status on the verified PR head `3ca5b640`. PR #26 merged with all five checks required. [Linux run](https://github.com/kitsnet/score-vision-demo/actions/runs/48569765710) · [Automatic QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/48569765721) · [PR #26](https://github.com/kitsnet/score-vision-demo/pull/26)

## CI runner time and validation

The December 4 hosted PR #14 baseline used 30m 37s of aggregate runner time and took 18m 29s elapsed. The updated Linux build and standalone test reused one Bazel output base locally. The standalone invocation took 5.9 s after the application and Logging build and exercised genuine LoLa shared memory. The managed bundle build reused 701 actions. Managed crash recovery, bounded initialization failure and Alive Supervision passed using genuine LoLa in an Ubuntu 24.04 container. The managed crash run also decoded multicast DLTv1 from all four roles. The matcher, manifest, and all three formatting checks passed locally with the standalone clang-format 22.1.8 package. The 47 CI policy tests passed, including large and mixed candidate diffs, renames, file modes, and symlinks.

The updated workflow triggers, required contexts, and runner-minute savings still need hosted verification from `main`. [Hosted baseline and refresh decisions](ci-caching.md#runner-time-and-cache-refresh-decisions) · [Rollout checks](../CONTRIBUTING.md#owner-setup-for-branch-protection)

## QNX SDP 8.0.5 migration

The existing myQNX entitlement installed the pinned 8.0.5 Software Center patch set and S-CORE recipe add-ons. A repeat installation and a cold Ubuntu 24.04 container both reproduced the SDK archive SHA-256 `a5cbeb787306436900f94b04110cbcf25575a0d96a8e5cba7a17b47dd8a494fe`. The cold installation required the existing activated client license file alongside the myQNX login. The provisioner verified local SDK and BCM2712 PCI staging. An ORAS OCI layout had the expected single layer and digest, and the cache-maintenance checksum selection excluded the new SDK and PCI blobs from a disposable repository snapshot. The trusted seed on `main` reproduced that digest on a hosted runner and published the archive to private GHCR using the repository token. [Hosted seed run](https://github.com/kitsnet/score-vision-demo/actions/runs/47409459433)

The Linux matcher, manifest and formatting checks, application and Logging builds, standalone process restart and managed crash and Alive Supervision scenarios passed. The integration scenarios exercised genuine LoLa shared memory. The managed run also decoded multicast DLTv1 records from all four application roles. Bazel reported 957 action cache hits in the combined Linux application and standalone restart invocation. All 39 CI script tests passed after rebasing onto the provisioning bootstrap.

All five uncached x86_64 KVM tests passed with SDP 8.0.5 and genuine LoLa shared memory. The initial autonomous boots failed at SSH preauthentication with `setgroups: Operation not permitted`. With the approved UID 15 and GID 6 grants, the preauthentication child adopted those real, effective and saved IDs and supplementary GID 6 under `vision_ssh_preauth_t`. Both autonomous tests ran their existing authorization, recovery, supervision and clean-shutdown checks under the immutable policy. The crash and authorization scenario also decoded multicast DLTv1 from all four applications, including the replacement estimator. A direct KVM boot with networking disabled produced overlays and a clean Launch Manager shutdown. The autonomous IFS was 77,827,856 bytes with SHA-256 `712dc13923ed17e99d8a1bbf54e066d01242611e3d0275d13a56ec1bb39d989b`. The local maintenance build of all six x86_64 targets completed from the staged SDK with 1,778 action cache hits. [SSH policy and credentials](security.md#what-secpol-controls)

The AArch64 application, Lifecycle configuration, Logging and policy targets built with the locked SDK. Both Raspberry Pi image variants rebuilt with the same immutable policy binary as x86_64 and passed the assembled shell audits. They contain the instrumented kernel, trace tools, QNX6 RAM disk inputs, random and qcrypto components, the pinned PCI hardware module and Cadence network stack. Both variants are 39,238,048 bytes. The local firmware IFS SHA-256 is `80c1ebf62b957626b64a4988cc33e5844f2b7ab5a083c17aa03b70a5056a1544` and the U-Boot IFS SHA-256 is `987d3a49b17aa1c2b5ae52fd0512d469dd84fd2f7c621e619e3e6d364c3d802f`.

A maintainer booted the 8.0.5 image on a physical Raspberry Pi 5 and observed DLT output. The board reported `QNX localhost 8.0.0 2026/06/05-16:21:14EDT RaspberryPi5 aarch64le`. The build timestamp matches `procnto-smp-instr` in the pinned 8.0.5 microkernel package `2.6.0.00145T202606051700L`. Detailed 8.0.5 board checks remain for Ethernet link behavior, unplugged startup, SSH, tracing and recovery. [Board checklist](../deploy/qnx/rpi5/README.md#initial-physical-board-verification)

## Managed Raspberry Pi 5 multimedia pipeline

The MoveNet integration cross-built the TensorFlow Lite 2.16.1 C library with the existing QNX SDP 8.0.5 AArch64 toolchain. The build linked against the image's existing QNX system libraries and produced native NEON code. The enforced firmware and U-Boot images passed the packed IFS audit with the model and exported C API. The firmware test image used a 256-pixel long edge, two threads, and SHA-256 `62db29d14c63ad27f7c53bbd348451cb83f2dcab865d0e48dc843089fb69b6bf`. Both dummy multimedia image variants also passed the IFS audit. [Inference sources and acceleration](../third_party/tflite/README.md) · [Physical acceptance and measurement procedure](../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance)

A Linux replay through genuine LoLa shared memory matched real two-person poses at long edges of 256 and 192 pixels. Killing the estimator between those runs let raw video advance and preserved the camera epoch when the real estimator returned. The fixture used the existing Linux TensorFlow Lite C library. The portable tests and the separate native standalone LoLa restart test also passed. Physical performance and recovery measurements use the PR #18 managed multimedia baseline described below.

### Demonstration status HUD

The HUD model, viewer, manifest and formatting tests passed. The separate Linux standalone restart test passed over LoLa shared memory. In managed Linux Docker runs over LoLa, the viewer reported RawVision with the correct recovery reason after estimator SIGKILL and SIGSTOP, then retained the reason, duration and request count after FullVision settled. A focused standalone MoveNet replay showed `NO RECENT RESULTS` before the estimator started and `NO PEOPLE` with a nonzero pose result rate for an empty scene. [HUD acceptance procedure](../deploy/qnx/rpi5/README.md#demonstration-status-hud)

The separate autonomous crash and authorization test and the supervision test passed locally under x86_64 QNX KVM with LoLa shared memory. Under the immutable policy, the new Status event was readable as the viewer and denied as the estimator before and after crash recovery. [Authorization model](security.md#integration-assumptions-and-enforcement)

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

During movement, all 382 inference results detected a person and all 907 consecutive Screen posts included an overlay. In the empty-scene transition, the first raw post followed the first zero-person publication by 29.94 ms, and the sample ended with 845 consecutive raw posts. After SIGKILL, the last pose aged out and Screen posted 98 consecutive raw frames at 30.02 FPS. The first overlay with the replacement estimator epoch arrived 3.50 s after the fault marker. Camera and viewer PIDs and the camera epoch remained stable. Across the three live samples, Screen reported zero replaced, busy or unavailable submissions. Posted frame sequences advanced by one and the oldest displayed pose was 216.30 ms at the successful post. The live results use application submission to Screen as the endpoint. [Measurement procedure](../deploy/qnx/rpi5/README.md#measure-live-presentation)

### Pi 5 XNNPACK experiment

The pinned TensorFlow Lite 2.16.1 XNNPACK prototype cross-built with QNX SDP 8.0.5 and passed the packed multimedia IFS audit. The physical Pi 5 reported MIDR `414fd0b1` and the QNX SIMD bit on all four cores. The per-core diagnostic executed scalar and vector FP16 arithmetic and DotProd with the estimator's UID and GID `21002:21002` under immutable policy `2605651840`. The probe successfully created the XNNPACK delegate using the staged runtime.

Applying the delegate to the unchanged model at 192 pixels and one thread returned `kTfLiteApplicationError` for dynamic tensor 327, both immediately after resizing and after native warm-up. **Zero nodes were delegated.** Inference completed with native kernels. Accelerated throughput, CPU consumption, skeleton age and output agreement could therefore not be measured. The experiment stayed at the initial profile and is deferred. [Port and graph findings](../third_party/tflite/README.md#xnnpack-experiment-deferred)

| Native 192 pixels, one thread | Invoke median / P95 | Inferences/s | Capture-to-pose median / P95 | Estimator CPU | System CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical IMX708 configuration sweep | 64.48 / 68.61 ms | 12.85 | 96.83 / 111.53 ms | 84.2% | 30.5% |
| Short fixed NV12 replay on the Pi | 61.85 / 64.75 ms | 13.38 | 78.86 / 97.31 ms | 83.8% | 56.5% |

The replay used the existing managed applications, genuine LoLa shared memory, the immutable policy and a 640 × 360 recorded frame. It produced one person on all 267 sampled inferences. Screen posted 28.43 frames/s at the file provider's cadence to its 1024 × 600 logical display and included an overlay on all 568 sampled posts. Displayed skeleton age was 113.71 ms median and 150.42 ms P95, with zero duplicate or regressing frame IDs. Estimator CPU uses one core as 100%. System CPU uses all four cores and includes different platform loads, with DRM alone consuming about one core during the replay. The existing physical IMX708 run with movement measured 30.03 posts/s and displayed skeleton age of 152.64 ms median and 188.06 ms P95. [Live presentation baseline](#low-latency-live-presentation)

After the experiment the Pi rebooted autonomously into the stock native image with the same immutable policy. All four roles reached ready. Live 768 × 432 IMX708 video through LoLa produced 150 successful Screen posts in 5.003 seconds, with zero replaced, busy or unavailable submissions. The measurement ends at Screen submission.

### Physical MoveNet and chronological playback

The paced firmware image with SHA-256 `af74e1e9f38146153a6559adbac9c30986107a77434763d5744665d6024ab8e1` booted from SD on the 16 GB Pi 5, revision `e04171`, with immutable policy `2605651840`. It reached FullVision before IMX708 and Screen were ready. The camera negotiated the existing 1536 × 864 NV12 mode, published 768 × 432 frames through genuine LoLa shared memory, and the viewer posted them to a 1920 × 1080 HDMI display.

The maintainer observed real skeletons following two people. The first implementation returned to older frames when a pose arrived during raw playback. The physical log captured 317 backward transitions in 7,883 Screen posts. The paced implementation uses a 250 ms playback delay and advances the camera sequence within each epoch. On the repeated HDMI check, the maintainer reported that the backward jumps were gone and saw the lower frame rate during continuous overlays. A mixed scene sample contained zero-, one- and two-person results and 329 exact overlay posts. No sequence moved backward in the 1,043 sampled Screen posts.

With the 256-pixel long edge and two threads, the interpreter loaded in 4.35 ms and completed its first frame in 339.34 ms. A later mixed scene sample sustained 7.89 inferences/s, 30.04 camera publications/s and 16.87 successful Screen posts/s. The 24-frame history recorded 512 retained pose arrivals, with zero evictions, unavailable frames or positive results behind playback. The Screen endpoint is successful application submission before HDMI scanout and panel response.

| Mixed scene timing | Median | P95 |
| --- | ---: | ---: |
| Preprocessing | 1.66 ms | 1.79 ms |
| TFLite Invoke | 110.31 ms | 125.56 ms |
| Postprocessing | 1.54 µs | 3.32 µs |
| Capture to LoLa pose publication | 146.26 ms | 169.64 ms |
| Capture to successful Screen post | 267.57 ms | 275.93 ms |

Two separate faults on the paced firmware kept the original camera and viewer PIDs and camera epoch. SIGSTOP caused four failed Alive windows and a manager-initiated termination. There were 368 successive raw Screen posts before the first exact overlay from the replacement, about 12.5 seconds after the last pre-fault post. SIGKILL caused an immediate unexpected exit and fallback, with 107 raw Screen posts before the next replacement's first exact overlay about 3.7 seconds after the last pre-fault post. Both restored overlays matched positive detections in independent estimator records and no Screen post moved backward in either recovery window. The same image's Launch Manager then shut down with status zero.

### Pi 5 MoveNet configuration sweep

Each profile used the same enforced Pi image, 30 FPS camera and HDMI display, and a fresh managed launch. The real profiles used native TensorFlow Lite kernels. The measurement window was 60 seconds after a 12-second warm-up. The physical scene varied between profiles. With a continuously detected person the viewer tends to post at the pose cadence. In an empty scene the viewer posts raw video at the camera cadence. The camera published at 29.97–30.04 FPS throughout the sweep.

| Long edge | Threads | Inferences/s | Capture to pose median / P95 | Screen posts/s | System CPU | Estimator CPU | Used RAM |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| **192** | **1** | **12.85** | **96.83 / 111.53 ms** | 18.09 | **30.5%** | 84.2% | 852 MiB |
| 192 | 2 | 12.97 | 96.84 / 112.12 ms | 12.98 | 51.2% | 154.7% | 870 MiB |
| 192 | 3 | 11.86 | 104.46 / 118.40 ms | 29.96 | 62.3% | 179.7% | 871 MiB |
| 256 | 1 | 7.66 | 150.84 / 164.21 ms | 30.04 | 36.0% | 89.8% | 856 MiB |
| 256 | 2 | 8.30 | 140.51 / 150.34 ms | 8.29 | 52.5% | 157.4% | 875 MiB |
| 256 | 3 | 7.30 | 154.45 / 178.45 ms | 19.64 | 66.2% | 192.7% | 876 MiB |
| Dummy | — | — | — | 12.81 | 5.7% | 1.9% | 828 MiB |

System CPU is a percentage of all four cores sampled by QNX `top`. Process CPU uses one core as 100% over the measurement window. At the selected 192-pixel long edge with one thread, camera used 8.0%, viewer 11.3%, DRM 5.7%, Screen 2.6%, Sensor Framework 4.6%, and Launch Manager and State Manager each 0.1%. `pidin mem` reported 35 MiB of data mappings for camera, 41 MiB for estimator, and 56 MiB for viewer. Those figures include shared mappings. Estimator data mappings at 192 pixels with two threads were 59 MiB and at 256 pixels with two threads were 63 MiB.

| Selected profile | Median | P95 |
| --- | ---: | ---: |
| Preprocessing | 0.94 ms | 1.02 ms |
| TFLite Invoke | 64.48 ms | 68.61 ms |
| Postprocessing | 1.56 µs | 3.22 µs |
| Capture to LoLa pose publication | 96.83 ms | 111.53 ms |
| Capture to successful Screen post | 265.34 ms | 273.23 ms |
| Capture to exact overlay Screen post | 265.55 ms | 273.75 ms |

Model loading took 4.31 ms and the first processed frame took 153.87 ms. The longest capture-to-pose interval in the sweep was 184.79 ms. The sweep recorded 3,660 retained pose arrivals, zero evicted or unavailable source frames, zero positive poses behind playback, and zero regressing Screen posts. The 24-frame bound was sufficient for those runs. With a 192-pixel long edge, one thread delivered 99% of the two-thread throughput and used 20.7 percentage points less system CPU. The standalone defaults remain independent of the multimedia configuration.

The paired Linux replay used the same 34 frames from the existing multiperson clip. There were 16 frames with a detection at either size. The 192-pixel profile detected a person on 16 of those frames and at least two people on 8. The 256-pixel profile detected a person on 15 and at least two on 9. Median keypoints scoring at least 0.3 across those 16 frames were 15.5 and 18.5 respectively. This small, unlabelled sample measures agreement and keypoint scores. It provides limited evidence about detection quality in other scenes.

### Sustained selected profile

The selected firmware IFS, SHA-256 `8198a8bc19394e8cbc9af5db47d7d16186e30806f5c32a950dfaa4b0e9f602ce`, booted autonomously from SD with immutable policy `2605651840`. All four roles reached ready. The boot measured 4.16 ms to load the interpreter and 157.17 ms for the first processed frame. The viewer posted advancing exact overlays for the new camera and estimator epochs and presented raw video when the scene cleared. Both selected image variants passed the packed IFS audit. The U-Boot variant has SHA-256 `54b424ee83f1c678e60b025bf6e43246996fa476fdd2b4cf253204c1a60de834`.

Over 20 minutes and 3 seconds, 41 SoC temperature samples ranged from 56.20 to 58.95 °C with a median of 57.85 °C. The fan driver reported its configured setting of 200 out of 255. Room temperature was unmeasured. The BSP mailbox queries for temperature, measured clock and throttle flags timed out on this boot. The serial observer sampled the read-only BCM2712 AVS temperature status under the enforced policy. [BSP mailbox utility](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/mbox-bcm.html) · [Pi thermal sensor configuration](https://github.com/raspberrypi/linux/blob/rpi-6.12.y/arch/arm64/boot/dts/broadcom/bcm2712-ds.dtsi) · [Temperature conversion](https://github.com/raspberrypi/linux/blob/rpi-6.12.y/drivers/thermal/broadcom/bcm2711_thermal.c)

Five evenly spaced samples sustained 12.38–12.96 inferences/s, with capture-to-pose P95 of 110.59–114.17 ms and camera publication near 30 FPS. Screen posted about 13 FPS in samples with a person and 30 FPS in samples with an empty scene. Viewer history recorded 958 retained pose arrivals with zero evictions, unavailable frames, or positive poses behind playback. Across the run the estimator averaged 84.2% of one core, the camera 8.0%, and the viewer 13.2%. At the midpoint and end, system utilization was about 34% of four cores and used memory was 856 MiB, including diagnostic logging.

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

With HDMI connected, estimator SIGKILL again produced 77 advancing raw renders. The Screen worker posted 102 images in the five-second interval spanning fallback and overlay recovery, with zero busy or discarded submissions. SIGKILL of the camera produced a new epoch starting at sequence one. The same viewer PID rendered 76 overlays matched to the replacement stream in the captured recovery window. Launch Manager then exited with status zero and the five multimedia services stopped in reverse dependency order. The corrected image rebooted with Ethernet disconnected, returned to FullVision, and resumed HDMI posting and matched overlays with new producer epochs. [Managed multimedia acceptance](../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance)

## Raspberry Pi 5 Screen and IMX708 prerequisites

The local SDP 8.0.5 AArch64 build assembled both firmware and U-Boot multimedia IFS variants, both synthetic-only variants, and the Logging build targets. The multimedia IFS audits checked the boot scripts, the packaged Screen and Camera API runtime, both AArch64 probe ELFs and their shared library dependencies. The multimedia images each occupy 71,328,256 bytes. The local SHA-256 values were `8a7500935a9be2879e40ef1b865850da993a0e4350a6cf8bdfd0848fc3069200` for firmware and `8e283d7447f43f97101cac66367d3431db284380f48b4df6f361aeb906f617dd` for U-Boot. [Pinned dependency inventory](../deploy/qnx/rpi5/multimedia/packages.json)

Linux matcher, manifest, formatting, native standalone LoLa restart and all 47 CI policy tests passed locally. All five x86_64 KVM scenarios passed using genuine LoLa shared memory, including the independent autonomous crash and authorization and Alive Supervision boots. The managed initialization-failure scenario hit the previously observed single-readiness assertion on two attempts, then passed in isolation on both the Pi change and `main` with byte-identical Lifecycle test IFS files. [Earlier initialization-failure result](#private-qnx-provisioning-and-bazel-caching)

The first physical multimedia boot loaded the Pi IFS, mounted QNX6, activated the immutable policy and started Launch Manager. The PCI server returned status 170 with a page-size error. RP1, Screen and Sensor Framework startup had yet to run, so the two probe calls found no services.

The pinned PCI server uses a read-only 4 KiB mapping at physical address zero, locks it and queries the contiguous length to determine page size. The board policy now includes that specific physical range and `mem_lock` for `rpi5_pci_t`. An isolated QNX x86_64 KVM fixture with the SDP 8.0.5 PCI server reproduced status 170 with the previous grants and with the mapping grant alone. With both grants it passed the page-size check and reached the fixture's deliberately missing PCI hardware module. All four AArch64 IFS variants rebuilt with lockfile enforcement and passed their image audits. The revised multimedia firmware and U-Boot images each occupy 71,328,288 bytes. Their local SHA-256 values are `9ad2d40580065235de2fec3e9a42bde438b10d7140720418db376fa4afac602f` and `b23b44abe729292cf4c5424d9bdd372a3e631db347394f12acd0e5027620e6b4`, respectively. [PCI policy](../deploy/qnx/security/processes/rpi5_board.txt)

The second physical boot activated policy `3272963987` and the PCI server returned status 164. A local AArch64 QEMU diagnostic boot with the same policy ID reproduced the status. The runtime linker loaded the pinned BCM2712 module, then `secpolmonitor` recorded a denied mapping of the PCIe reset controller page at `0x1001504000–0x1001504fff`. The updated policy grants this page to `rpi5_pci_t`. With policy `2459995770`, the same diagnostic reached a read at `0x1001504330` and QEMU raised a bus error because its virtual machine lacks the reset controller. The actual register access and PCI enumeration require the Pi. All four AArch64 IFS variants rebuilt and passed their audits. The latest multimedia firmware and U-Boot images each occupy 71,328,304 bytes with local SHA-256 values `9a2392cf25b973e540f17e5674f5c2fd64c1ae9e4f1490473fc64c3cc8f9541b` and `bb680184c12d7e3e27975454373ebc47bac09fee1104ad6a25ff0e1b71c58d28`, respectively. [PCI policy](../deploy/qnx/security/processes/rpi5_board.txt)

On the next physical boot, PCI started and registered `/dev/pci` with policy `2459995770`. The RP1 utility reported that it could not find MSI-X capability `0x11` at `01:00.0` and exited before writing its ready marker. The QNX Screen and Sensor Framework startup steps had yet to run. The Pi firmware detected IMX708 on port 1 and loaded the sensor overlay. The local serial-only hardware diagnostic images skip policy activation, Lifecycle and networking. [Serial-console verification](../deploy/qnx/rpi5/README.md#multimedia-image-and-probes)

On the physical diagnostic boot with policy ID 0, RP1 reported 61 MSI-X IRQs, the fan started, and both DRM nodes and camera I²C devices appeared. The viewer probe at UID/GID `21003:21003` showed moving color bars on HDMI. It posted 589 RGBA8888 frames at 640 × 480 with a 2,560-byte stride, one busy dequeue, and a maximum post time of 54 µs.

The camera probe at UID/GID `21001:21001` found IMX708 unit 2. The sensor advertised 2304 × 1296 and 1536 × 864 at 30 FPS in NV12, YCbYCr, CbYCrY, and BGR8888. The probe selected 2304 × 1296 NV12 and measured 30.010 FPS over 151 frames and again over 60 frames after stop, close and reopen. Both runs reported zero drops, cadence gaps, invalid frames, timestamp regressions and disconnections. The Y and UV strides were 2,304 bytes, the UV offset was 2,985,984 bytes, and the reported minimum image span was 4,478,976 bytes.

The first physical policy-collection boot reached RP1, cooling and both DRM nodes. Screen exited during initialization while already running as UID 520, and Sensor Framework had yet to start. The generator identified two fixed PCIe register windows for the RP1 client, a fan attachment, and fixed DRM and Screen initialization permissions. The reviewed policy includes these scoped grants. DRM, Screen and Sensor Framework now start in their dedicated initialization types with root credentials, following the CTI sequence. They receive their service UID and GID through the driver's own options and transitions. [Pi startup](../deploy/qnx/rpi5/multimedia/start-multimedia.sh) · [QNX Screen security policies](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.screen/topic/manual/cscreen_security.html)

The physical collection with the corrected startup reached both display privilege transitions and camera capture. `pidin users` reported real, effective, and saved UID/GID values of `520:21003` for DRM and Screen and `521:21001` for Sensor. The viewer probe posted 588 frames with two busy dequeues and a 39 µs maximum post time. The camera probe again captured at 30.010 FPS with zero reported drops before and after reopening. The generator could not create the two I²C runtime types within the configured type count. The reviewed policy now declares both I²C transitions, gives the multimedia services exact credential and type transitions, and grants the probes connections to the multimedia endpoints used during capture and presentation.

The generator recorded physical mappings of dynamically allocated RAM in DRM, Screen and Sensor after they switched to their runtime types. This prompted the address-range investigation below. [QNX typed memory](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.sys_arch/topic/ipc_Typed_memory.html)

Both dedicated Pi policy-collection variants and all four enforced Pi variants built with lockfile enforcement and passed the IFS audits. The four multimedia IFS files contain byte-identical baseline policies and Lifecycle configuration, including the LoLa manifests. The image audit rejected a collection IFS when checked as an enforced image. An AArch64 `virt` fixture in QEMU TCG booted the collection payload, rendered an overlay through genuine LoLa shared memory, and shut down Launch Manager with status zero. The camera role's attempt to adopt the viewer type failed. A test operation in the relaxed Sensor initialization type appeared as a generated rule, and the same PCI test in the restricted RP1 type hit an ability denial. The diagnostic firmware and U-Boot binaries still need physical-board runs, followed by the immutable-policy retest. [Collection workflow](security.md#policy-development-for-hardware-and-services)

A direct x86_64 QEMU TCG boot of the normal IFS confirmed immutable policy activation, absence of the collector endpoint, an overlay through genuine LoLa shared memory and zero-exit Launch Manager shutdown. The hosted KVM acceptance scenarios remain pending for this change.

A physical Pi boot of the rebuilt firmware IFS stopped at `missing bootstrap signature` before the kernel started. Concurrent `mkifs` actions using `+keeplinked` shared a relocated `procnto-smp-instr.sym` and could mix kernel layouts. A local parallel reproduction showed the synthetic image using the multimedia kernel layout. The build now uses private temporary linker outputs, and the IFS audit rejects the failing image by finding the signature mismatch at the ELF entry point. All six Pi variants rebuilt in parallel and passed the audit. The rebuilt multimedia kernel is byte-identical to the one in the earlier image that booted on the Pi. The enforced firmware IFS for the bootstrap retest had SHA-256 `f72a9e44bea8a19401a749326b8ea90745a57e8cccb3466ecac51d7c88d32cb0`. [Image checks](../deploy/qnx/rpi5/README.md#bsp-and-sdk)

The next physical run booted past the kernel bootstrap, started the PCI server and found all 61 RP1 MSI-X interrupts. Enabling MSI-X returned `PCI_ERR_EIO` before the RP1 readiness marker. The pinned QNX capability module can return that status when mapping the vector or pending-bit table fails. In AArch64 QEMU TCG under immutable policy, a probe in `rpi5_pci_t` received `EPERM` on `mmap_peer()` into a UID-0 `rpi5_rp1_t` peer. With the root-only `mem_peer:0` grant, it mapped and unmapped successfully. An equivalent attempt against a peer with the camera identity at UID 21001 was still denied. All six Pi image variants rebuilt and passed their audits. The AArch64 fixture confirmed these mapping results with the shipped policy ID `2617632352`. [Board policy](../deploy/qnx/security/processes/rpi5_board.txt) · [QNX peer mappings](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/m/mmap_peer.html)

The physical Pi then reached `rp1-ready OK`, `rp1-running OK` and `fan-duty OK` with immutable policy `2617632352`. DRM initialization stopped after `shm_ctl_special()` returned `EPERM` and the subsequent `mmap()` returned `EBADF`. The Screen probe ran as `21003:21003` and found no Screen service. `io-sock` reached interface and DHCP startup, then timed out waiting for carrier. The current selective multimedia collection image includes the verified RP1 grant. A physical collection run is needed to identify the DRM operation and observe the full multimedia workload. [Collection workflow](security.md#exercise-the-service-and-collect-evidence)

The next selective physical boot completed service startup. The generated policy recorded DRM allocations in system RAM below 1 GiB and above 4 GiB. One coalesced interval also covered the device-tree region. The Screen probe failed with `EPERM` under UID 21003, and the Camera API returned error 5 under UID 21001. The collector attributed the failures to connection checks against `rpi5_screen_init_t` and `rpi5_sensor_init_t`. In AArch64 QEMU TCG, a test resource manager reproduced the initialization channel label under collection and used the reviewed runtime channel label under immutable enforcement. With the new collection-only rules, the viewer and camera identities opened their test endpoints after the server type transitions, and the estimator was denied access to the Screen test endpoint. The enforced images still contain the original reviewed policy and deploy the same LoLa manifests. The physical display and capture run with the revised collector remains open. [Collection channel rules](../deploy/qnx/security/collection/channels.txt) · [Collection workflow](security.md#policy-development-for-hardware-and-services)

On the physical Pi with the revised collector (baseline `b08f7cfd`), the Screen probe passed twice as `21003:21003`, posting 587 frames per run at 640 × 480 with an RGBA8888 stride of 2,560 bytes. The two runs reported nine and eight busy dequeues and maximum post times of 131 and 102 µs. The collector's error file was empty. Across the two collection boots, DRM used different physical ranges. The display workload also recorded Screen mapping `0x2b000000–0x2b4affff` in the board's low system RAM. The generated `mem_peer` entry for DRM initialization leaves the peer UID unspecified in the non-root case. [Collection workflow](security.md#exercise-the-service-and-collect-evidence)

On the same collector baseline, the physical IMX708 probe passed as `21001:21001` at 2304 × 1296 NV12. It delivered 151 frames initially and 60 after closing and reopening unit 2, both at 30.010 FPS with zero reported drops or cadence gaps. `pidin` confirmed `rpi5_drm_t` and `rpi5_screen_t` at `520:21003`, `rpi5_sensor_t` at `521:21001`, and both I²C runtime types at `0:21001`. The collector's error file was empty. The Sensor runtime mapped about 60 MiB of allocation-backed RAM split below 1 GiB and above 4 GiB. Its recorded connection to the DRM initialization channel follows the collector's channel labeling. The enforced policy already grants Sensor access to the DRM runtime channel. [Multimedia policy](../deploy/qnx/security/processes/rpi5_multimedia.txt) · [Collection channel rules](../deploy/qnx/security/collection/channels.txt)

The physical shutdown and reboot completed the diagnostic lifecycle. Launch Manager exited with status zero. Sensor Framework, both camera I²C servers, Screen and DRM exited after SIGTERM in reverse dependency order. After reboot, the same service types and credentials returned. Screen posted 587 frames with eight busy dequeues and a 135 µs maximum post time. IMX708 repeated the 151-frame and 60-frame captures at 30.010 FPS with zero drops or cadence gaps. The collector reported no errors after service shutdown or after the reboot probes. [Collection workflow](security.md#exercise-the-service-and-collect-evidence)

The lifecycle captures repeated the existing Sensor register and IRQ requirements. The collector also emitted connection suggestions for channels already authorized by the reviewed policy, including the Launch Manager's LoLa connection, and for multimedia initialization labels used only during collection. Screen registered `gltracelogger` names containing its PID for OpenGL tracing outside the presentation workload. The pre-shutdown capture recorded resource database access by DRM and Screen under their display user credentials. The pinned DRM binary creates and releases device numbers through that database. The collector identified a root peer during DRM initialization and left the peer UID unspecified in the non-root record. [QNX OpenGL tracing](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.screen/topic/manual/gltracelogger.html) · [LoLa policy](../deploy/qnx/security/lola.txt)

The pinned DRM executable uses hard-coded system RAM pools for typed allocations and uses `shm_ctl_special(SHMCTL_PHYS)` to remap pages for operations such as DMA cache synchronization. It also maps the boot device tree separately, using its syspage entry. The observed RAM mappings changed across the two runs and include pages outside a single contiguous DMA allocation. A Screen allocator setting by itself cannot redirect those DRM allocations. The physical transcripts for collector baselines `9c05e660` and `b08f7cfd` are preserved in the local `build/rpi5-policy-evidence/` directory, with SHA-256 checksums. [QNX physical mappings](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.lib_ref/topic/s/shm_ctl.html) · [Screen allocator configuration](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.screen.ddk/topic/manual/allocation_overview.html)

In an AArch64 QEMU TCG fixture using the pinned kernel, a process with a named system RAM grant wrapped and read a test page owned by a different UID under an immutable policy. A separate process with the same shared-memory ability and no physical range grant received `EPERM` for the same page. [QNX named ranges](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.security.system/topic/manual/named_range_file.html)

For the demonstrator, the approved immutable policy grants the multimedia initialization and runtime types physical mappings over the BCM2712 DRAM windows `0x0–0xfbffffff` and `0x100000000–0x3ffffffff`. The broad windows cover the board's supported memory sizes, including the FDT in the low window. DRM and Screen also receive resource database access as the display user. DRM can map memory for a UID-520 peer and its root initialization type can map memory for a UID-0 peer. The generated unrestricted peer suggestion and the tracing paths remain outside the reviewed policy. [Pi multimedia trust boundary](security.md#raspberry-pi-5-multimedia-trust-boundary) · [Multimedia policy](../deploy/qnx/security/processes/rpi5_multimedia.txt)

All six Pi images rebuilt with lockfile enforcement and passed the IFS audits. The normal and collection firmware images contained byte-identical Lifecycle configuration and LoLa manifests. The enforced multimedia builds for the first board retest used policy `2252927209`. The firmware image SHA-256 was `d1cd511c2247bd170be26b8a57a0718334818d45e1b3ef42a991b63abf5525a9`. The U-Boot image SHA-256 was `ee38d1f86be8a5ce4b359c3d006479c16710a206c02cd61b0b74c61bf045c35d`.

With the compiled policy in AArch64 QEMU TCG, all six multimedia types could map test pages below and above 4 GiB. The camera, viewer and estimator roles received `EPERM` for the same pages. Resource database attachment and cleanup passed under both DRM and Screen type pairs as UID 520. Peer mappings worked for the scoped UIDs and were denied for the camera UID. The camera role's attempt to adopt the viewer type was denied. The fixtures rendered through genuine LoLa shared memory and recorded zero-exit Launch Manager shutdown in both image modes. The physical HDMI and CSI paths require the Pi.

The first physical boot with immutable policy `2252927209` reached `drm-start OK` and both DRM device nodes. Screen then exited after repeated GEM-to-DMA-BUF export failures. Sensor Framework startup follows Screen, so the camera probe found no accessible units. Screen requested the configured credentials `520:21003`. Console wraparound obscured the GID in the failed-command line.

The pinned DRM daemon creates an anonymous resource-manager channel during initialization. In an AArch64 QEMU TCG fixture, the pinned `libdrm` opened a named DRM endpoint under policy `2252927209` and returned `EPERM` from `drmPrimeHandleToFD()` when it tried to connect to the anonymous channel. It failed both before and after the provider's type transition. The policy now keeps the named DRM channels under their creator's type and gives the existing DRM clients access to both creator types. The collector retains its separate startup-label rules for Screen and Sensor. [Multimedia policy](../deploy/qnx/security/processes/rpi5_multimedia.txt) · [Collection channel rules](../deploy/qnx/security/collection/channels.txt)

The fixture with the revised immutable policy `2605651840` completed the DMA-BUF descriptor exchange with Screen before and after the DRM type and credential transition. Sensor, the viewer and the camera also completed the exchange. The estimator was denied access to both the named test endpoint and the anonymous channel. All six Pi variants rebuilt and passed their image audits. The enforced multimedia firmware image SHA-256 is `72a4c1ccf17604614a2a178534746f5c98bbaba44e5e25a6df27307f8f832c55`. The U-Boot image SHA-256 is `ad96aafd386ad86470d55ddf857cb1a20d621ca7955dc6caefccae221885985c`.

The physical Pi passed both probes with immutable policy `2605651840`. The Screen probe ran as `21003:21003` and posted 587 RGBA8888 frames at 640 × 480 with a 2,560-byte stride, nine busy dequeues and a 97 µs maximum post time. The camera probe ran as `21001:21001` and captured IMX708 unit 2 at 2304 × 1296 NV12. It delivered 151 frames initially and 60 after reopening, both at 30.010 FPS, with zero reported drops, cadence gaps, invalid frames, timestamp regressions or disconnects.

The physical multimedia acceptance run passed orderly shutdown and reboot under the same immutable policy. Before shutdown, `pidin` reported `rpi5_drm_t` and `rpi5_screen_t` at `520:21003`, `rpi5_sensor_t` at `521:21001`, and both camera I²C runtime types at `0:21001`. The real, effective and saved IDs agreed for each service. Launch Manager exited with status zero and all five multimedia services exited in reverse dependency order. After reboot, Screen again posted 587 frames, with seven busy dequeues and a 98 µs maximum post time. IMX708 again delivered 151 frames initially and 60 after reopening at 30.010 FPS with zero reported drops or cadence gaps. The transcripts and their checksums are in the local `build/rpi5-policy-evidence/` archive. [Multimedia shutdown and reboot](../deploy/qnx/rpi5/README.md#multimedia-shutdown-and-reboot)

The tested host package inputs were available through the existing entitlement and QNX feeds. Local staging covers image assembly while private GHCR publication of the separate multimedia bundle awaits license confirmation.

## Raspberry Pi 5 IFS assembly and board bring-up

The first physical Pi 5 boot reached the kernel and serial shell. Board logs confirmed that `random` stopped at the missing `/etc/qcrypto.conf`. The extracted startup wrapper required `random` before starting fsevmgr, the RAM block driver and Lifecycle. No RAM block device or QNX6 mount appeared on the board. The early manual `io-sock` abort reported a resource-manager attach failure. The board logs did not establish its cause.

The second physical boot stopped on the first diagnostic after the pipe readiness check. QNX `sh` tried to execute `printf` and the IFS had no command link for it. The shell review also found missing `sed`, `readlink`, `cmp` and `diff` links for the SDK DHCP hook runner. The next image adds the five Toybox links and uses best-effort shell builtin diagnostics during platform startup. A QNX x86_64 TCG probe verified that closed stdout permits a successful step to continue and closed stderr preserves the failed command's exit status. It reached the writable QNX6 mount and received a file creation notification. The image-build audit rejected a deliberately broken IFS missing `printf` and linking `df` to an unavailable applet. [Shell review and build inputs](../deploy/qnx/rpi5/README.md)

The third physical boot brought up random and filesystem notification, mounted writable QNX6 at `/tmp_discovery`, and activated the immutable policy. Launch Manager started all four vision roles. The genuine LoLa pipeline rendered advancing synchronized overlays and wrote the viewer-owned PPM. RP1 MSI-X setup, fan driver startup and `io-sock` succeeded. The onboard `cgem0` showed an active 100BASE-TX full-duplex link and an IPv4 address with `dhcpcd` running.

The optional startup script combined the mutually exclusive `if_up -p` and `-l` options after starting DHCP. The utility returned status 2. Ethernet stayed up, and the script exited before automatic DataRouter startup. The follow-up image uses separate bounded waits for interface presence, carrier and IPv4. A QNX SDP 8.0.4 guest with virtio Ethernet reproduced status 2 and confirmed that `if_up -l` also succeeds with carrier alone. [QNX if_up reference](https://www.qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.utilities/topic/i/if_up.html)

The follow-up Pi 5 boot passed the carrier, IPv4 and interface configuration checks. The onboard `cgem0` negotiated 1000BASE-T full duplex. The serial log then showed the automatically started DataRouter accepting connections from all four managed vision UIDs. Wireshark decoded DLT records from the board with ECU ID `VISN`, UDP source port `3491` and multicast destination `239.255.42.99:3490`. Successive viewer `OVERLAY` payloads advanced from sequence 1034 to 1052. [DLT multicast setup](deployment.md#logging-profiles-and-datarouter)

During a live cable unplug, `cgem0` reported no carrier and the viewer's `OVERLAY` sequence advanced from 39997 to 40738 over about 25 seconds. After reconnect, the interface regained gigabit carrier and DHCP IPv4. Overlays reached sequence 41241 with the original camera and estimator epochs. DLT multicast stopped during the outage and resumed after reconnect.

A cold boot without Ethernet produced overlays after the optional link wait timed out. A late cable plug left DataRouter stopped, as expected after the optional startup script had exited. DHCP was started before the link wait. DataRouter can be started from serial after the board acquires IPv4. [Board checklist](../deploy/qnx/rpi5/README.md#initial-physical-board-verification)

The firmware and U-Boot images build with Bazel 8.8.2, the existing QNX SDP 8.0.4 and lockfile enforcement. The host checks cover the AArch64 boot header at `0x80000`, compiled policy, packaged shell scripts and runtime namespace. The installed crypto configuration matches the pinned BSP, and the block, QNX6, PCI, PHY, FDT and Cadence modules resolve at their expected paths. The images use native `df` and each Toybox link is checked against the pinned AArch64 binary. The firmware and U-Boot boot definitions use register and argument FDT modes respectively. The local BCM2712 PCI archive matched the locked checksum.

An x86_64 QNX 8.0.4 TCG probe exercised the Pi 5 platform wrapper with x86_64 services. Removing the crypto configuration reproduced the failure, skipped storage setup and preserved the serial shell. Restoring it brought up random, both filesystem notification endpoints and the writable QNX6 RAM mount. A test watch received a real QNX6 file-creation event. The probe reached immutable policy activation and started Launch Manager. Its software-emulated rendering check timed out. A separate x86_64 stack probe confirmed that `io-sock` requires `/dev/random` and starts under the project development type with random available.

The separate x86_64 autonomous crash and authorization and Alive Supervision tests passed under KVM after the Pi 5 fixes. They used genuine LoLa shared memory in independent guests. Earlier local checks also passed KVM preflight, the x86_64 build of the IFS and Logging targets, and a KVM serial boot that produced an overlay and shut down cleanly with Ethernet disabled. Linux matcher, manifest, formatting and native standalone LoLa restart passed, along with the 29 CI script tests.

The hosted AArch64 job and private GHCR publication remain open for the PCI archive. Other board checks remain for sustained cooling, SSH/SFTP, tracing, authorization, crash recovery and Alive Supervision. [Board checklist](../deploy/qnx/rpi5/README.md#initial-physical-board-verification)

## Private QNX provisioning and Bazel caching

The CI provisioning utility deduplicated the current lockfile's QNX entries and verified and staged the existing 923,703,816-byte SDK archive from a local Bazel repository cache. The unit tests cover metadata, archive validation, fallback, publisher rechecks and maintenance decisions. The introductory hosted candidate passed all four Linux checks and the five uncached QNX x86_64 KVM integration targets over genuine LoLa. That run used Bazel's authentication fallback, which exposed the QNX Download Center redirect to `support7.qnx.com`. The updated provisioner accepts that QNX origin for the same archive path. The local QNX AArch64 cross-build passed, including the Logging client and DataRouter. [Hosted Linux baseline](https://github.com/kitsnet/score-vision-demo/actions/runs/47078728455) · [Hosted QNX baseline](https://github.com/kitsnet/score-vision-demo/actions/runs/47078728422)

The first hosted x86_64 maintenance run verified the SDK download, then hit an ORAS copy failure and a Bazel build configuration error. The pinned ORAS 1.3.4 reproduced `unknown flag: --registry-config`. The current lockfile's checksum contains `403`, which the old diagnostic parser could also mistake for an HTTP status on a missing tag. With `--to-registry-config`, a synthetic archive passed digest-only upload to a TLS Distribution registry with authentication enabled. The checksum tag stayed absent until the publisher set it, and fetching the blob by digest restored the original bytes. An anonymous upload was rejected. [First maintenance run](https://github.com/kitsnet/score-vision-demo/actions/runs/47098202265)

The local `bash .github/ci/build.sh qnx-x86_64` maintenance invocation passed with Bazel 8.8.2, a fresh output base and disk cache, and the locked QNX SDP 8.0.4 archive. It built the five QNX integration targets and the Logging client and DataRouter. A build with the runtime configuration in a separate output base reused all 1,333 cached subprocess actions. The three IFS images, Logging client and DataRouter were byte-identical across the two output bases. That cache probe filtered out QEMU execution.

After local KVM access was restored, the uncached preflight passed. The x86_64 runtime command passed standalone restart, managed lifecycle recovery, autonomous deployment and autonomous supervision over genuine LoLa. The initialization-failure test reached bounded recovery but failed its single-readiness assertion because Launch Manager stopped and relaunched Camera during startup. The failure reproduced on a focused rerun and on the `main` baseline at `d08fdea` with a byte-identical lifecycle IFS.

Initial GHCR publication using the repository token, a cross-architecture GHCR read and fresh-runner cache performance measurements require the trusted workflows on `main`. [Hosted cache measurements](ci-caching.md#runner-time-and-cache-refresh-decisions)

## Linux managed startup in PR #12

The hosted Linux job passed managed crash recovery and the intentional estimator initialization failure. Its supervision invocation failed during initial FullVision readiness. The job output retained restart and shutdown records. The original initialization diagnostics and service IDs were lost with the temporary deployment. [Failed job](https://github.com/kitsnet/score-vision-demo/actions/runs/47209205270/job/144621736231)

The same two commands passed on `main` at `374a691` and the prospective merge commit `b549194` in Ubuntu 24.04 containers over genuine LoLa. Supervision also passed independently from a fresh container on each revision. Successful shutdown could leave LoLa discovery directories, provider-owned usage markers and shared-memory objects after all managed processes exited.

An ordinary invocation left a Pose usage marker owned by UID 21002. Forcing the following supervision run to use its ID for Camera reproduced the hosted symptom. Camera, running as UID 21001, opened the marker during `OfferService` and got `EPERM` from `chmod`. The console reported `could not offer Vision/Camera` and the process exited before constructing its Alive client or reporting readiness. Staging the same retained-marker layout reproduced the failure on both baseline revisions. The hosted job's missing initialization records leave its exact error unverified.

With the Linux ID check, the managed command pair passed with the retained marker still present under its original UID and mode. The runs checked multicast DLTv1, the intentional estimator initialization failure, estimator suspension and loop stalls, bounded recovery and zero-exit shutdown. Running the failure with the updated diagnostics kept the first camera error in the console output and saved the complete log.

## Launch Manager fallback activation failure

A separate Ubuntu 24.04 probe removed the Camera service instance from its role manifest. Lifecycle 0.11.0 started Camera 37 times and activated fallback 36 times in five seconds, with zero Vision State Manager recovery requests. Launch Manager passed the strict SIGTERM shutdown checks. Camera is required by FullVision and RawVision. Failed fallback activation returns the upstream graph to its undefined state, where Launch Manager requests fallback again. The Vision State Manager budget applies to its own FullVision requests after successful fallback. Upstream is tracking the terminal behavior of a failed fallback activation. [Pinned Launch Manager](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/daemon/src/process_group_manager/process_group_manager.cpp#L429-L448) · [Upstream Lifecycle PR #1139](https://github.com/eclipse-score/lifecycle/pull/1139)

## Application logging and DataRouter

### Raspberry Pi 5 Ethernet capture on 10 December 2026

TShark 5.0.0 on the Windows workstation decoded 2,697 verbose DLTv1 records in 238 UDP datagrams from the already deployed QNX 8 Pi 5 multimedia image. The capture spanned 23.8 seconds and covered IMX708 video, MoveNet inference, HDMI presentation and one estimator SIGKILL recovery. The Ethernet stream carried ECU `VISN` from UDP port `3491` to `239.255.42.99:3490`. These selected records are from that capture.

```text
Packet  App   Context  Decoded payload
1       CAM   DIAG     FRAME 11594404428580629923 31211 0
1       VIEW  DIAG     OVERLAY 11594404428580629923 31211 805341258826053369
51      VSM   DIAG     RUN_TARGET fallback_run_target recovery
53      VIEW  DIAG     RAW 11594404428580629923 31369 0
79      VIEW  DIAG     RAW 11594404428580629923 31450 0
81      POSE  DIAG     READY pose_estimator 1126419 uid=21002 gid=21002 supplementary_groups=0
81      VSM   DIAG     RECOVERY_REQUEST FullVision 2
82      VSM   DIAG     RUN_TARGET FullVision request
83      VIEW  DIAG     OVERLAY 11594404428580629923 31462 16019091805775080671
```

Serial checks confirmed the estimator changed from PID 909331 to 1126419. The camera, viewer and DataRouter kept their PIDs. The camera epoch stayed fixed and the resumed overlay used the replacement estimator's epoch.

The initial Windows UDP probe joined the group successfully, then its first blocking receive timed out after 1.5 seconds. On retry, `netsh interface ipv4 show joins` showed one reference to `239.255.42.99` on Ethernet 4 while the socket was open. The membership disappeared when the socket closed. The receiver got live DLTv1 datagrams with ECU `VISN`, and Windows receive metadata confirmed the incoming Ethernet adapter and destination `239.255.42.99:3490`. The original timeout did not recur in the retry.

Chipmunk CLI 0.3.0 and the portable COVESA DLT Viewer from release 2.31.1 each decoded all 2,697 records offline after adding DLT storage headers to the captured messages. The COVESA command-line PCAP import did not produce an export in the workstation test. Live UDP multicast delivery to the Chipmunk and COVESA viewers remains unverified. [Pi 5 viewer settings](quickstart/raspberry-pi-5.md#watch-remote-diagnostics)

### Earlier Linux and QNX runs

On Linux x86_64, native and Docker standalone SIGKILL/restart passed over genuine LoLa. Docker Lifecycle passed crash recovery, initialization failure, bounded recovery and Alive Supervision. In the crash scenario the non-root DataRouter sent decoded verbose DLTv1 records from all four vision apps to the multicast listener in the container. Those records included a replacement estimator's READY. The pinned Baselibs console-recorder unit target passed with the single-write record change. The Linux Docker Lifecycle test took 109.2 seconds including all three scenarios.

The QNX x86_64 KVM autonomous deployment used genuine LoLa and the enforced immutable policy. DataRouter ran as UID/GID 21006 in `vision_datarouter_t` outside Launch Manager and registered its logging endpoint. The guest-local receiver decoded verbose DLTv1 `DIAG` from all four apps, including the replacement estimator's READY. The policy denied Camera registration of the logging endpoint and DataRouter registration of a LoLa endpoint. `secpolmonitor` had identified the non-root socket client's missing `network/jailroot` ability before the grant was added. The deployment test took 52.4 seconds and verified zero-exit shutdown. A separate KVM boot with the remote-enabled configuration and no network adapter reported readiness and rendered synchronized overlays. [Deployment](deployment.md#logging-profiles-and-datarouter) · [DataRouter policy](security.md#datarouter-policy)

The local QNX AArch64 cross-build passed with QNX SDP 8.0.4 and lockfile enforcement. It covered the vision apps, Launch Manager, DataRouter, both compiled Lifecycle configurations, the per-process logging configurations, policy activation helper and Logging verification targets. The final x86_64 and AArch64 builds produced byte-identical policy binaries.

## Previous dependency alignment and Logging build verification

On Linux x86_64, the C++17 vision apps, Launch Manager bundle, remote Logging client and DataRouter linked with the lockfile enforced. The client exited successfully with the default console fallback. Its symbol table included both the remote registrant and recorder factory. Unit tests and C++, Python and Starlark formatting passed. The native and Docker ITF standalone restart tests and Docker ITF managed crash recovery, initialization failure and Alive Supervision passed using typed `mw::com` over genuine LoLa.

The local QNX AArch64 cross-build passed with QNX SDP 8.0.4 and the lockfile enforced. It built the five deployment binaries, both compiled Lifecycle configurations, the security policy and activation helper, and both Logging executables. The client contained the remote registrant and recorder factory. The trusted AArch64 workflow on the previous main revision builds the deployment payload. The updated hosted target list requires a dispatch from main after merge.

The local QNX x86_64 KVM preflight and all five uncached integration targets passed with C++17, QNX SDP 8.0.4 and the lockfile enforced. The remote Logging client and DataRouter linked for QNX x86_64. The staged and autonomous tests used genuine LoLa and exercised restart, bounded initialization failure, managed recovery, enforced authorization, and all five autonomous supervision scenarios. Both autonomous tests booted the same 74,463,844-byte IFS with SHA-256 `2191bdc03a29b531c9472e28b4a2261b79bcf917d85f0c8ecbbd2047a53d47d5`. They verified the active immutable policy and zero-exit Launch Manager shutdown. The five tests totaled 208.5 s. The warm combined invocation took 225.3 s.

The serial policy observer recorded the old policy denying Lifecycle 0.11.0’s `SPAWN_SETUID` request. The final policy generated from the same managed identities compiled byte-identically for both QNX builds. The autonomous tests confirmed all four security-type and credential assignments across recovery and verified the expected authorization denials. That baseline verified the client and DataRouter builds. [Selected versions, flags and build commands](testing.md#logging-build-verification) · [QNX authorization](security.md#what-secpol-controls)

## QNX runtime and AArch64 build verification

`qnx/validation` covers the five serial x86_64 KVM integration targets and logs the byte size and SHA-256 of the tested autonomous IFS. The separate manual AArch64 workflow records the checked-out commit and the Raspberry Pi 5 image assembly outcome. [Verification strategy](testing.md#verification-strategy)

Local WSL KVM verification passed the in-sandbox preflight and all five uncached integration targets with typed `mw::com` over LoLa. The tests totalled 217.5 s, and the warm Bazel invocation took 251.2 s. The two autonomous test runfiles resolved to the same 74,332,840-byte IFS with SHA-256 `26e5c711d78d48ccb3949000be83b8790474175fad9baefd84409ddb0f80ab05`. The pinned SDK's `dumpifs` listed all five executables, the boot and logging support, the compiled Launch Manager configuration, all six generated manifests and the compiled policy. Both guests booted that image and verified active immutable policy and zero-exit Launch Manager shutdown.

## KVM-only QNX validation and shared timing

The PR #5 hosted KVM run is the baseline. Its combined Bazel test execution was 577.7 s. The x86_64 build-and-test invocation took 1,443.3 s and the AArch64 cross-build took 704.1 s. The hosted build job took 42 min 5 s including runner setup, provisioning and cleanup. The old autonomous target ran two guests inside one Bazel test. ITF's logged starts and stops attribute about 100.1 s to crash and authorization and 254.8 s to supervision. [PR #5 hosted run](https://github.com/kitsnet/score-vision-demo/actions/runs/46850294076)

| Bazel integration scenario | PR #5 hosted KVM | Optimized WSL KVM |
| --- | ---: | ---: |
| Standalone LoLa restart | 14.5 s | 16.2 s |
| Staged lifecycle recovery | 80.2 s | 32.7 s |
| Staged initialization failure | 127.2 s | 31.8 s |
| Autonomous crash and authorization | ≈100.1 s of shared target | 49.6 s |
| Autonomous Alive Supervision | ≈254.8 s of shared target | 80.0 s |
| **Combined Bazel test time** | **577.7 s** | **210.3 s** |

A second, uncached sequential run with warm WSL build outputs passed all five targets again. The tests totalled 212.5 s, and the full warm invocation took 225.4 s. Both runs preserved the expected authorization decisions, replacement PIDs and security types, surviving LoLa subscriptions, and zero-exit shutdowns. The observed expiries corresponded to the injected faults. Hosted tests stay serial. Each guest has two vCPUs and 1 GiB RAM, and the standard private-repository Linux runner has two vCPUs and 8 GB RAM. [GitHub-hosted runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for-private-repositories)

The initial optimized run rebuilt affected C++ and IFS outputs with the existing SDK. The full invocation took 313.6 s. The Bazel profile recorded compilation and linking before guest execution and about 13–14 s for each IFS generation action, with image builds overlapping. ITF observed autonomous readiness at 5.06–5.18 s from QEMU launch and rendered overlays at 5.13–5.26 s, including SSH. A direct no-network KVM boot reached readiness and an overlay in 1.39 and 1.44 s and recorded zero exit 0.37 s after SIGTERM.

| Autonomous injected fault | PR #5 expiry / restored overlay | Optimized WSL expiry / restored overlay |
| --- | ---: | ---: |
| Estimator SIGSTOP | 24.93 / 40.11 s | 9.22 / 12.43 s |
| Estimator loop stall | 28.81 / 43.90 s | 9.29 / 12.55 s |
| Camera SIGSTOP | 28.42 / 43.66 s | 9.06 / 12.20 s |
| Viewer SIGSTOP | 55.50 / 70.82 s | 9.89 / 13.29 s |
| State Manager SIGSTOP | 25.40 / 40.65 s | 10.13 / 13.34 s |

The optimized crash cases restored rendered overlays 3.22–3.40 s after fault submission. The corresponding hosted baseline was 15.24–15.41 s. Managed ITF shutdown took 0.45–0.56 s from SIGTERM to observed zero exit. Authorization used 13.3 s before crash testing and 7.6 s afterward. The supervision observer spent 16.2 s reading and parsing 461 lifecycle log snapshots over the course of the run. Most of that work coincided with waits for configured timers. Observations include SSH, SFTP and polling delays.

The staged initialization-failure baseline took 127.2 s. Four configured 15 s delays accounted for about 60 s. ITF spent about 8 s at boot and SSH preflight. The remaining time included manager startup, failed readiness and fallback handling, the four-second exhaustion observation, and shutdown. An estimator that fails before its readiness report still exercises Launch Manager's startup handling. The accelerated configuration observed requests at 3.09, 6.17, 9.29 and 12.38 s from scenario start. Failed startup and fallback added roughly a tenth of a second between requests in that sample. The test verified stable exhaustion for at least 4 s with camera and viewer still progressing. The scenario took 17.12 s from managed startup to the final assertion, with the remaining Bazel test time including guest boot, manifest staging and cleanup.

The first PR #6 hosted run passed a QMP check outside Bazel, then failed all five in-sandbox KVM checks with permission denied. The required status recorded a failure. The workflow retains the previously verified udev device setup for its ephemeral runner and performs its early check through a small, unprivileged Bazel test inside the Linux sandbox. [First PR #6 hosted run](https://github.com/kitsnet/score-vision-demo/actions/runs/46951085384)

The final PR #6 hosted run passed the KVM preflight, all five x86_64 integration targets and the AArch64 build. [PR #6 hosted run](https://github.com/kitsnet/score-vision-demo/actions/runs/46956021616)

| Phase | PR #6 hosted time |
| --- | ---: |
| Combined x86_64 integration tests | 191.4 s |
| Full x86_64 build and test | 1,458.4 s |
| AArch64 cross-build | 1,183.1 s |
| Complete QNX build job | 46 min 31 s |

The PR #5 and #6 AArch64 build phases took roughly 12–20 minutes. These historical durations indicate how much work is being moved out of the required job. Job savings vary with compilation, toolchain provisioning and dependency retrieval. The historical workflow provisioned QEMU and the licensed SDK before the integration run and ran both architectures' Bazel commands in the same job. The baseline did not isolate dependency download, SDK extraction, compilation and image generation as separate nonoverlapping wall-clock intervals. A local Bazel profile can distinguish those action types. Cold-run build profiling and caching eligible public dependencies independently of SDK material are separate opportunities.

## Lifecycle Alive Supervision before the shared timing change

The four managed roles use native Lifecycle 0.10.1 Alive Supervision. The Linux Docker test with genuine LoLa passed estimator suspension, execution-loop stall, surviving Camera and Viewer processes and subscriptions, replacement identities, and strict zero-exit shutdown. Four automatic FullVision requests were followed by stable RawVision on the fifth estimator fault. The separate crash, explicit Run Target transition and persistent initialization-failure scenarios also passed.

The Linux observer saw advancing raw video about 0.7–0.8 seconds after injection, and saw the loop-stall marker after 0.06–0.13 seconds. It saw expiry, Launch Manager's kill record and the exit in the same polling samples at about 10 seconds. Replacement startup and readiness were observed around 13 seconds, with synchronized overlays at 13.13–13.18 seconds. The Linux recovery delay is 3 seconds. These host monotonic observations include log and image polling. They do not resolve the time between events seen in the same poll.

Direct QEMU KVM boot of the 6-second-window image verified immutable secpol, synchronized overlays and manager-initiated termination of a suspended estimator with genuine LoLa. The serial observer saw the termination record 29.6 host seconds after the SIGSTOP acknowledgment and a synchronized overlay with the original camera epoch and a new estimator epoch after 45.7 seconds. This includes guest polling and a one-second post-activation settle in the serial probe. The system shut down with status zero, rebooted into new camera and estimator epochs, and shut down with status zero again.

In the autonomous TCG supervision scenario, all five injected faults recovered with replacement identities, enforced secpol, preserved surviving subscriptions and zero-exit shutdown. Host polling observed estimator suspension at 3.14 seconds to expiry, 3.27 seconds to exit, 5.44 seconds to replacement start, 6.22 seconds to ready, and 7.81 seconds to a restored overlay. The loop-stall marker appeared at 0.65 seconds, with expiry at 3.04 seconds and overlay recovery at 7.14 seconds. Camera, Viewer and State Manager suspensions recovered in 8.93, 8.92 and 10.19 host seconds respectively. These TCG timings include SSH and file polling and reflect distorted guest-clock behavior.

Linux matcher, manifest, formatting and native standalone LoLa restart passed. QNX TCG standalone LoLa and manually staged lifecycle and initialization failure passed. The supervised AArch64 payload cross-built with the pinned SDK.

The enforced autonomous QNX image uses the existing permission grants for Alive shared-memory setup and SIGKILL. The separate autonomous crash and authorization scenario exposed a false Viewer expiry under TCG load with 6-second windows. That configuration used 12-second windows for the QNX viewer. Prior intermittent TCG shutdown aborts and timeouts remain tracked below. See [supervision design and timing](health-supervision.md) for phase-dependent detection, the Health Monitor deferral and remaining hardware work.

## Enforced QNX development policy · 2 December 2026

The pinned SDP 8.0.4 compiled the immutable policy and the x86_64 IFS booted in QEMU TCG with genuine LoLa. Direct serial boot with networking disabled reported an immutable kernel policy, reached FullVision, produced a new PPM overlay after an in-guest reboot and showed different camera and estimator epochs on the two boots. A direct run shut down Launch Manager with status zero on both boots. A separate direct run with overlays on both boots returned status 134 on the second shutdown. The boot wrapper surfaced that abort. The strict zero-exit and child-shutdown assertions remain in ITF.

ITF verified the boot order, the Launch Manager type, and the managed UIDs, GIDs, supplementary groups and security types. With the Camera UID and GID held fixed, the staged probe observed these kernel decisions.

| Operation | Camera type | Development positive control |
| --- | --- | --- |
| Register `/dev/vision-secpol-probe` | `EACCES` | Registered and detached the same path |
| Connect to an existing public development channel | `EPERM` | Connected to the same PID and channel |
| Switch to the development type | `EPERM` | The trusted observer had already launched the probe in that type for the controls |

The Unix write and signal cases and LoLa strict consumer and provider-owner cases retained their prior results. The diagnostic type read Lifecycle Control and requested Run Target transitions. The autonomous ITF test passed repeated estimator SIGKILLs, camera and viewer SIGKILLs, replacement security types, surviving subscriptions, synchronized overlays and graceful shutdown. The secpol and LoLa consumer and Control denials held after recovery. One earlier TCG run fell back during explicit FullVision reactivation. A direct serial reproduction reached FullVision, and the next ITF run passed both transitions. A policy trace saw a denied priority-253 check on a successful launch, so the policy retains ordinary scheduling priority. [Authorization design](security.md) · [Test guide](testing.md#autonomous-boot)

Local Linux matcher, manifest, formatting and native LoLa restart checks passed. Managed Linux Docker LoLa passed recovery, Run Target transitions, bounded initialization failure and graceful shutdown. The separate QNX 8 x86_64 TCG standalone LoLa restart, manually staged lifecycle recovery and manually staged initialization-failure tests passed. Local access to KVM was denied, so the QNX runtime results above are from TCG. The AArch64 policy, autonomous Lifecycle config and activation helper built locally. The two target configurations produced byte-identical policy files. AArch64 guest runtime verification remains open.

## Distinct application identities · 1 December 2026

Native Linux standalone LoLa restart, matcher and identity/manifest unit tests, and C++, Python and Starlark formatting passed locally. Linux Docker with genuine LoLa passed the managed recovery and initialization-failure scenarios, including OS and application UID/GID checks, diagnostic Run Target transitions and graceful shutdown.

The autonomous QNX 8 x86_64 TCG guest reached FullVision with genuine LoLa. The four managed applications reported the configured effective IDs and empty supplementary groups, corroborated by `pidin users`. The external probe verified its own assigned credentials and tested the following operations against the running image.

| Operation | Observed result |
| --- | --- |
| Write executable, compiled Lifecycle configuration or role manifest | Denied for all five roles by the read-only IFS |
| Open Launch Manager's PID record for writing or create its exit record | Denied for all five roles |
| Open or unlink viewer output as Camera or Estimator | Denied. The viewer created files in the render directory and produced synchronized overlays. |
| Signal 0 across roles | ID checks denied Camera and Estimator access to the viewer and all five roles access to Launch Manager. The viewer's same-UID check succeeded. |
| Consume Camera or Pose as an unauthorized role | Discovery returned the active service. The OS denied opening its LoLa data and control SHM and the binding rejected proxy creation. |
| Connect to Lifecycle Control with the diagnostic manifest as Camera | LoLa SHM access was denied during proxy creation for each attempted target, including Off. The diagnostic identity could read FullVision. |
| Offer isolated Camera and Pose from a foreign UID | LoLa let both UIDs offer. The viewer received samples from the assigned UIDs and rejected the foreign SHM owners. |

The same autonomous LoLa run passed two estimator SIGKILLs, camera and viewer SIGKILL recovery, diagnostic RawVision and FullVision transitions, and Launch Manager shutdown with status zero. Replacement processes kept their configured credentials. During estimator recovery, the camera and viewer kept their PIDs and existing subscriptions, the camera kept its epoch, and advancing raw video preceded restored synchronized overlays. Camera/Pose consumer denial and Lifecycle Control denial were repeated after recovery.

The initial unprivileged QNX boot reached process creation but LoLa's named endpoint registration failed with EPERM. That deployment granted inheritable `pathspace` to the Launch Manager subtree. The separate manually staged QNX fixture retains that setup. The enforced autonomous image uses a policy attachment rule and retains LoLa's shared discovery leaves and restart markers. [Authorization design](security.md)

## Autonomous QNX 8 x86_64 deployment · 1 December 2026

The Bazel IFS is approximately 70.7 MiB. Direct QEMU boot with KVM and TCG and guest networking disabled reached FullVision, produced the 921,615-byte PPM, and shut down Launch Manager with status zero. An in-guest KVM reboot of the same IFS recreated volatile state and reached FullVision again. Development SFTP retrieved the PPM with the green overlay through a loopback-only socket. [Deployment guide](deployment.md)

The autonomous KVM ITF test used typed `mw::com` over genuine LoLa shared memory. It observed Launch Manager starting before SSH, verified the parentage and readiness of all four components, matched the rendered overlay against Camera and Pose records, and exercised two estimator kills, camera and viewer recovery, RawVision and FullVision transitions, and graceful shutdown. The estimator recovered with a new PID and epoch. The camera and viewer kept their PIDs, and the viewer kept its LoLa subscriptions. [Autonomous integration test](testing.md#autonomous-boot)

The autonomous TCG ITF run passed the same recovery, transition and shutdown checks. An earlier run reached the boot PID but exceeded the pinned ITF preflight's five-second SSH connection timeout while the workload was active. The autonomous test now waits for the SSH startup marker on serial and gives authentication a longer connection budget. A separate direct TCG shutdown trial produced no exit status within 120 host seconds. A forced Launch Manager SIGKILL confirmed that surviving children could keep the log pipe open and delay reporting. The wrapper now publishes abnormal exits immediately, and a KVM probe observed status 137 in the runtime file and on serial before the children closed the pipe.

In the direct KVM sample, readiness and the first overlay were observed at 4.4 and 4.6 host seconds after QEMU launch. The reboot sample took 4.0 and 4.2 seconds. A direct TCG run during a parallel build reached those observations at 65.7 and 71.4 host seconds. ITF observed restored overlays about 15.3 host seconds after each estimator SIGKILL with KVM and 4.5–4.7 seconds with TCG, including polling and SSH. The recovery timer is 15 guest seconds, and the guest clock can advance faster under TCG. The normal QNX6 filesystem sample used about 2.9 MiB of 32 MiB. A separate QNX6 probe verified log rotation at the 8 MiB limit.

The existing QNX standalone restart and manually started Lifecycle cases passed with KVM and LoLa, including bounded initialization failure. The AArch64 lifecycle binaries and compiled configuration cross-built with the pinned QNX SDP. The matcher, deterministic manifest test, C++, Python and Starlark formatting checks and native Linux standalone LoLa restart passed locally. Linux Docker with LoLa passed managed recovery, explicit transitions, bounded initialization failure and graceful shutdown.

## Bazel-only cleanup · 1 December 2026

The viewer matcher unit test now runs under Bazel without middleware. All multiprocess integration tests use typed `mw::com` over LoLa. The standalone restart test is available both as a Bazel target and as a direct Python command. [Test guide](testing.md)

| Environment | Transport | Verification after cleanup |
| --- | --- | --- |
| Native Linux x86_64 under WSL2 | None | Matcher unit test and C++, Python and Starlark formatting checks passed. |
| Native Linux x86_64 under WSL2 | Typed mw::com over LoLa | Built all three vision apps, Launch Manager, the State Manager and the Linux bundle. Both standalone SIGKILL entry points passed. The README shell launch and estimator relaunch passed. MoveNet replay matched two-person poses and recovered through swaps in both directions. |
| Linux x86_64 Docker / ITF | Typed mw::com over LoLa | Standalone restart and managed lifecycle passed, including explicit Run Target transitions, bounded recovery after estimator initialization failure, and shutdown. |
| QNX 8 x86_64 QEMU / ITF with KVM | Typed mw::com over LoLa | Standalone restart, managed recovery, explicit Run Target transitions, bounded estimator initialization failure, and shutdown passed. MoveNet replay matched a two-person pose to the published video. |
| QNX 8 x86_64 QEMU / ITF with TCG | Typed mw::com over LoLa | Standalone restart, managed recovery, explicit Run Target transitions, bounded estimator initialization failure, and shutdown passed. |
| QNX 8 AArch64 | Typed mw::com over LoLa | Cross-built all three vision apps, the State Manager, Launch Manager, and the compiled deployment config with QNX SDP 8.0.4. Runtime verification remains open. |

The Linux lifecycle bundle unpacked and prepared its manifests on the native host. Starting Launch Manager with the deployed credentials requires sudo, which requires a password on this host. The managed Linux launch ran in Docker.

## Managed lifecycle verification · 1 December 2026

The demo pins S-CORE Lifecycle 0.10.1, the release closest to the reference integration baseline that introduced this repository’s communication pin. The communication commit, baselibs 0.2.19, Bazel C++ toolchains 1.0.5 and ITF 0.7.0 remain selected. The local patches make console logging work with C++17 and give the QNX readiness handshake more time under emulation. [Dependency pins](../MODULE.bazel) · [Earlier reference baseline](https://github.com/eclipse-score/reference_integration/blob/379151e17062/known_good.json) · [Registry entry](https://github.com/eclipse-score/bazel_registry/tree/main/modules/score_lifecycle/0.10.1)

| Environment | Transport | Verification |
| --- | --- | --- |
| Native Linux x86_64 under WSL2 | Typed mw::com over LoLa | Lifecycle recovery, explicit Run Target transitions, bounded estimator initialization failure and graceful shutdown passed. Standalone LoLa SIGKILL tests passed. |
| Linux x86_64 Docker / ITF | Typed mw::com over LoLa | Lifecycle and standalone LoLa restart tests passed. |
| QNX 8 x86_64 QEMU / ITF | Typed mw::com over LoLa | KVM and TCG passed FullVision, repeated estimator recovery, explicit transitions, camera and viewer recovery, bounded estimator initialization failure, and clean shutdown. The standalone LoLa restart test passed under both accelerators. |
| QNX 8 AArch64 | Typed mw::com over LoLa | Cross-built Launch Manager, the State Manager, all three applications and the compiled deployment config with QNX SDP 8.0.4. Recompiled the final State Manager source with the AArch64 toolchain after adding its discovery retry. Runtime verification on AArch64 remains open. |
| Linux x86_64 CMake (removed) | File snapshots | Development restart and matcher tests passed. |

Across estimator recovery, the camera and viewer retained their PIDs, the camera retained its epoch, and the viewer kept one Camera and one Pose subscription. The replacement estimator reported readiness with a new PID and produced poses with a new estimator epoch. The test matched recovered overlays against publisher records and checked pixels in the rendered PPM. Camera or viewer recovery preserved the other video process and relaunched the estimator when FullVision resumed. A native Linux check also killed the camera during an explicit RawVision activation. The viewer received a new camera epoch on its original subscription and the estimator stayed stopped.

| Estimator SIGKILL to observation | Detection | Replacement startup | Readiness | Matching overlay |
| --- | --- | --- | --- | --- |
| Native Linux | 51–53 ms | 3.06 s | 3.06 s | 3.21–3.29 s |
| Linux Docker / ITF | 51–52 ms | 3.04–3.07 s | 3.04–3.07 s | 3.17–3.19 s |
| QNX 8 QEMU / KVM | 85–122 ms | 15.05–15.12 s | 15.05–15.12 s | 15.12–15.18 s |
| QNX 8 QEMU / TCG | 530–637 ms | 2.45–2.47 s | 3.11–3.41 s | 4.30–4.73 s |

These are test-observed times from SIGKILL submission. The QNX measurements include SSH overhead. The recovery delay was 15 guest seconds in that QNX test image, and the guest clock advanced faster under TCG. The repository’s C++, Python and Starlark formatting checks passed. [Test guide](testing.md#lifecycle-and-lola)

## Directory refactor verification · 1 December 2026

| Environment | Transport | Check rerun after the move |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | Built the three app packages with the checked-in lockfile. Passed the SIGKILL restart scenario and the README launch and estimator relaunch. |
| Linux x86_64 in Docker | Bazel, typed mw::com over LoLa | Passed the ITF restart scenario using the new runfiles paths. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | Cross-built all three apps and the guest image with SDP 8.0.4. The ITF restart scenario passed with KVM in 14.8 seconds and with TCG in 48.9 seconds. |
| Linux x86_64 host | CMake and file snapshots (removed) | Passed the development restart scenario and matcher unit test. |

MoveNet replay produced matching two-person overlays on native Linux and in the QNX KVM guest with LoLa. The same replay passed in the now-removed file snapshot build. On Linux, the same camera and viewer processes recovered through MoveNet-to-dummy and dummy-to-MoveNet estimator swaps. The standalone backend also cross-compiled for QNX AArch64. The S-CORE format checks passed for C++, Python, and Starlark. [Test guide](testing.md)

## Earlier integration verification · 30 November 2026

| Environment | Transport | Check |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | Built all three applications with Bazel 8.8.2 and the checked-in module lockfile. Ran the three-process restart scenario with local IPC enabled. |
| Linux x86_64 in Docker | Bazel, typed mw::com over LoLa | Ran the same restart scenario inside ITF’s disposable container. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | Cross-built the applications and guest image using SDP 8.0.4. Passed the same restart scenario under software emulation with `itf-qnx-x86_64` and a cached SDK. Bazel picked up the credential helper from the config. |
| Linux x86_64 host | CMake and file snapshots (removed) | Passed the development restart scenario and matcher unit test. |

The manual Linux launch also produced the image shown in the README. The S-CORE C++, Python and Starlark format checks passed. See the [test guide](testing.md) for the commands and the observations each restart test checks.

### QNX restart-test timing

The 53.3-second Bazel test run took 5.8 host seconds from QEMU launch to starting the guest SSH daemon, then 6.1 seconds to finish the SSH and SFTP readiness checks. The scenario and its cleanup took 39.6 seconds.

A separate instrumented ITF run used the same Bazel-built image and restart scenario. Of 38.8 host seconds in the scenario, six remote process launches took 15.6 seconds, 11 SSH commands took 10.4 seconds, and 72 SFTP reads took 6.4 seconds. Both runs used TCG after QEMU received `Permission denied` for KVM. The measurements cover the dummy-estimator LoLa restart test.

After the account was added to the `kvm` group, the existing Bazel server still had its original group list. The same Bazel test passed in 15.0 seconds with KVM when launched in a fresh Bazel process under `sg kvm`.

## MoveNet MultiPose replay

The measurements below and the alternative detector benchmarks predate the directory refactor.

| Environment | Transport | Check |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | MoveNet MultiPose Lightning FP16 v1 with TensorFlow Lite 2.16.1 published two people on a matching replay frame. After SIGKILL, the viewer showed raw video. It accepted a dummy estimator and then a new MoveNet process with the same manifest. The camera and viewer kept their PIDs and the camera kept its epoch. |
| Linux x86_64 host | CMake and file snapshots (removed) | The same recording produced a matching multi-person overlay. Both estimator swaps recovered with the original camera and viewer PIDs. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | With KVM, the same model and QNX TensorFlow Lite 2.21.0-r1 produced about six matching overlays per second during a 20-second replay, including 31 matching results with two or more people. Capture-to-pose latency measured 172 ms median and 203 ms p95 after five warm-up results. |

The replay used stock footage of two people passing each other. The viewer showed both poses when the people were visible and briefly showed one pose during overlap. The model and recording are supplied separately from the build. [Replay instructions](movenet-replay.md) · [Test footage](https://www.pexels.com/video/a-man-and-a-woman-walking-past-at-each-other-9155182/)

The MoveNet backend also cross-compiled with QNX SDP 8.0.4 for AArch64. Raspberry Pi execution still needs verification.

### Timing probes

The MoveNet probes launched the Bazel-built guest image directly through ITF with two TensorFlow Lite threads. With KVM, 40 warm calls on the two-person frame took 144 ms median and 158 ms p95 for `Invoke()` on the host stopwatch. The full estimate took 145 ms median and 160 ms p95 including preprocessing and postprocessing. An idle two-second guest sleep took 2.04 seconds on the host.

Under TCG, the standalone probe measured three MoveNet invocations at 9.1–9.9 seconds on the host stopwatch and 92–101 seconds on the guest monotonic clock. A two-second guest sleep took about 0.20 seconds on the host. The guest clock in this setup ran roughly ten times fast. In the TCG replay, the viewer showed raw video after poses missed its freshness window.

On Linux x86_64, a model-only test used the same two-person frame, two CPU threads, five warm-up calls and 40 measured calls. With LiteRT 2.1.4, MoveNet at 256 pixels on the long edge measured 65.7 ms median and 73.6 ms p95 with built-in kernels, and 14.9 ms median and 18.1 ms p95 with XNNPACK. The published 416 × 416 RTMO-t export with ONNX Runtime 1.23.2 measured 72.8 ms median and 83.9 ms p95.

### MoveNet input size

The QNX LoLa replay looped the same 640 × 360 two-person frame and relaunched only the estimator. In the isolated 1 GiB KVM guest, a 256-pixel long edge measured 174 ms median and 192 ms p95 capture-to-pose, with two people detected. At 224 pixels the timings were 137 / 169 ms, and at 192 pixels they were 121 / 181 ms. Both smaller sizes detected one person on that frame. A separate run during a concurrent benchmark saw two samples above one second at 192 pixels.

The viewer matched poses at each tested size and kept producing 640 × 360 images. The camera epoch and the camera and viewer PIDs stayed fixed across the relaunches. A smoke test in the now-removed CMake snapshot build matched a pose at each of the eight allowed long-edge settings and rejected malformed and out-of-range values. [Resize setting](movenet-replay.md)

## Alternative pose detectors

The x86_64 CPU comparison used two inference threads, five warm-up calls and 40 timed calls on the same prepared two-person frame. Timing covers model calls and output retrieval. A separate count check sampled 16 frames from the recorded NV12 clip, including six with two visible people. All models used a 0.25 person score cutoff. YOLOv8s used host non-maximum suppression with a 0.45 IoU cutoff. The count check covers this clip only. Landmark accuracy needs labelled keypoints.

| Model | Input size | Linux CPU median / p95 | QNX KVM CPU median / p95 | Person counts matched on Linux |
| --- | --- | --- | --- | --- |
| MoveNet MultiPose Lightning FP16 v1 | 256 × 160 | 16.6 / 21.2 ms | 141.0 / 155.3 ms | 14/16 |
| RTMO-t | 416 × 416 | 74.4 / 96.8 ms | 75.5 / 97.3 ms | 15/16 |
| YOLO26n-pose | 640 × 640 | 89.1 / 121.9 ms | 98.3 / 129.6 ms | 16/16 |
| YOLOv8s-pose | 640 × 640 | 277.8 / 307.5 ms | 297.8 / 372.9 ms | 15/16 |

Linux used LiteRT 2.1.4 with XNNPACK for MoveNet and ONNX Runtime 1.23.2 for the alternatives. Both YOLO models returned two detections on all six two-person samples. On the fixed timing frame, RTMO-t returned four detections for two people on both platforms. All four models returned 17 keypoints per detection. [RTMO-t ONNX export](https://download.openmmlab.com/mmpose/v1/projects/rtmo/onnx_sdk/rtmo-t_8xb32-600e_body7-416x416-f48f75cb_20231219.zip) · [Ultralytics model assets](https://github.com/ultralytics/assets/releases/tag/v8.4.0)

The QNX numbers use the guest monotonic clock. The standalone ONNX C API probe ran all three alternatives with two threads and 40 measured calls after five warm-ups. It staged ONNX Runtime 1.24.4 from the QNX 8.0.5 package repository in the existing SDP 8.0.4 guest. The release printed duplicate ONNX schema registration warnings at startup and completed inference. The alternative models still need end-to-end testing as LoLa estimator processes. [QNX ONNX Runtime package listing](https://repo.oss.qnx.com/8.0.5/extra/x86_64/)

Hailo publishes a 640 × 640 YOLOv8s-pose HEF for Hailo-8L and reports 107 FPS at batch size one on its PCIe test host. The Pi application still has to resize and convert NV12, transfer the tensors, decode poses, and publish them. QNX publicly announced Hailo-8 support on SDP 8.0 and tested it on a Pi 5. The Hailo-8L driver, firmware and HailoRT combination still needs verification on the project’s QNX image. [Hailo-8L model table](https://github.com/hailo-ai/hailo_model_zoo/blob/v2.19.0/docs/public_models/HAILO8L/HAILO8L_pose_estimation.rst) · [QNX and Hailo announcement](https://qnx.software/en/press-release/2026/qnx-and-hailo-join-forces-to-advance-reliable-physical-ai-at-the-edge)

### YOLOv7 W6 and the Hailo Model Zoo graph

The official YOLOv7 W6 Pose checkpoint was exported to FP32 ONNX at three input sizes. The 960-pixel run uses the upstream notebook’s 64-pixel stride-aware letterbox on our 640 × 360 footage. Hailo’s published FP32 ONNX graph was also run at its fixed 640 × 640 input size. These probes used the same frame sample, two inference threads, five warm-up calls and 40 measured calls. YOLOv7 and YOLOv8s used a 0.25 score cutoff and 0.45 IoU suppression for the count check. [YOLOv7 weights and notebook](https://github.com/WongKinYiu/yolov7#pose-estimation) · [Hailo Model Zoo graph config](https://github.com/hailo-ai/hailo_model_zoo/blob/v2.19.0/hailo_model_zoo/cfg/networks/yolov8s_pose.yaml)

| Model | Input size | Linux CPU median / p95 | QNX KVM CPU median / p95 | Person counts matched on Linux |
| --- | --- | --- | --- | --- |
| Hailo Model Zoo YOLOv8s-pose, FP32 ONNX | 640 × 640 | 287.7 / 325.8 ms | 368.8 / 413.6 ms | 15/16 |
| YOLOv7 W6 Pose | 960 × 576 | 1,628.6 / 1,851.3 ms | 1,737.8 / 2,331.7 ms | 15/16 |
| YOLOv7 W6 Pose | 640 × 384 | 605.8 / 744.7 ms | 763.9 / 876.2 ms | 16/16 |
| YOLOv7 W6 Pose | 384 × 256 | 245.2 / 307.4 ms | 253.8 / 326.0 ms | 15/16 |

The 384-pixel YOLOv7 export missed the second person on the most occluded sample. The QNX timing probe used 3 GiB of guest RAM to stage the large FP32 exports. The Hailo graph’s nine raw output tensors were decoded on CPU, reproducing the full graph’s bounding boxes, scores, and 17 keypoints on the timing frame. Hailo-8L execution still needs verification.

## Open work

- **Raspberry Pi 5 network boot (post-hackathon).** Resume physical Ethernet boot verification once separate EEPROM recovery media is available. Start with native DHCP/TFTP and keep the known-good QNX SD as the recovery path. [Investigation and recovery notes](rpi5-network-boot.md)
- **Raspberry Pi 5 synthetic deployment.** Complete the physical checks for SSH, effective authorization, recovery, supervision and shutdown. [Board checklist](../deploy/qnx/rpi5/README.md#initial-physical-board-verification)
- **Inference.** Broaden detection-quality measurements with labelled footage from the intended camera position. Default integration tests continue to use dummy inference.
- **Crash behavior under load.** Exercise longer runs, repeated forced exits and a consumer killed while holding a middleware sample. Resource cleanup and throughput under those conditions still need measurement.
- **CI.** Verify reviewed fork dispatch and merge enforcement after the workflows reach `main` and the repository plan supports branch protection.

## Pull request and CI workflow

| GitHub-hosted workflow | Transport | Verification before the trigger change |
| --- | --- | --- |
| Linux x86_64 | Typed `mw::com` over LoLa for integration | Matcher and formatting, all application builds, standalone LoLa restart, and managed lifecycle recovery passed. [Linux run](https://github.com/kitsnet/score-vision-demo/actions/runs/46685351804) |
| Licensed QNX 8 x86_64 QEMU / ITF with KVM | Typed `mw::com` over LoLa | Runner license and SDK provisioning, standalone LoLa restart, normal lifecycle recovery and bounded initialization failure passed. The same run cross-built the AArch64 lifecycle binaries and compiled configuration. [QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/46706742789) |

An intermittent Launch Manager shutdown abort was previously observed under TCG. The existing assertion that Launch Manager exits successfully on shutdown remains in the test. The QNX SDP, S-CORE modules and lockfile pins remain in use.

The original pre-merge QNX workflow wrote `qnx/validation` to the tested synthetic merge SHA. Linux and internal QNX validation ran before merge, and fork PRs used a maintainer-dispatched QNX run from `main`. Both workflows still allow manual regression runs. [Test configuration](testing.md#github-actions-qnx-ci) · [Owner setup and rollout](../CONTRIBUTING.md#owner-setup-for-branch-protection)

On the first internal PR run after the trigger change, Actions resolved the prospective merge SHA and published `qnx/validation` as pending there. The SDK download connection timed out before the build and tests. The reporting job published failure on the same merge SHA. [QNX PR run, first attempt](https://github.com/kitsnet/score-vision-demo/actions/runs/46719299559/attempts/1)

GitHub returned HTTP 403 for the `main` branch-protection endpoint on the current private repository plan. Private fork PR workflows are currently disabled, with secret forwarding and write tokens also disabled. The fork workflow and merge enforcement need hosted verification after rollout and owner configuration.

The demo has no production safety qualification.
