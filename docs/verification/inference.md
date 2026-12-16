# MoveNet profile selection and replay

[Verification status](../status.md)

The Pi 5 sweep and sustained run used paced, exact overlays. For the subsequent live viewer, see [capture-to-post latency and displayed pose age](pi5.md#low-latency-live-presentation). The [replay measurements](#movenet-multipose-replay) cover earlier Linux and QNX x86_64 runs.

## Physical MoveNet and chronological playback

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

## Pi 5 MoveNet configuration sweep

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

## Sustained selected profile

The selected firmware IFS, SHA-256 `8198a8bc19394e8cbc9af5db47d7d16186e30806f5c32a950dfaa4b0e9f602ce`, booted autonomously from SD with immutable policy `2605651840`. All four roles reached ready. The boot measured 4.16 ms to load the interpreter and 157.17 ms for the first processed frame. The viewer posted advancing exact overlays for the new camera and estimator epochs and presented raw video when the scene cleared. Both selected image variants passed the packed IFS audit. The U-Boot variant has SHA-256 `54b424ee83f1c678e60b025bf6e43246996fa476fdd2b4cf253204c1a60de834`.

Over 20 minutes and 3 seconds, 41 SoC temperature samples ranged from 56.20 to 58.95 °C with a median of 57.85 °C. The fan driver reported its configured setting of 200 out of 255. Room temperature was unmeasured. The BSP mailbox queries for temperature, measured clock and throttle flags timed out on this boot. The serial observer sampled the read-only BCM2712 AVS temperature status under the enforced policy. [BSP mailbox utility](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/mbox-bcm.html) · [Pi thermal sensor configuration](https://github.com/raspberrypi/linux/blob/rpi-6.12.y/arch/arm64/boot/dts/broadcom/bcm2712-ds.dtsi) · [Temperature conversion](https://github.com/raspberrypi/linux/blob/rpi-6.12.y/drivers/thermal/broadcom/bcm2711_thermal.c)

Five evenly spaced samples sustained 12.38–12.96 inferences/s, with capture-to-pose P95 of 110.59–114.17 ms and camera publication near 30 FPS. Screen posted about 13 FPS in samples with a person and 30 FPS in samples with an empty scene. Viewer history recorded 958 retained pose arrivals with zero evictions, unavailable frames, or positive poses behind playback. Across the run the estimator averaged 84.2% of one core, the camera 8.0%, and the viewer 13.2%. At the midpoint and end, system utilization was about 34% of four cores and used memory was 856 MiB, including diagnostic logging.

## MoveNet MultiPose replay

The measurements below and the [alternative detector benchmarks](../experiments/pose-detectors.md) predate the directory refactor.

| Environment | Transport | Check |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | MoveNet MultiPose Lightning FP16 v1 with TensorFlow Lite 2.16.1 published two people on a matching replay frame. After SIGKILL, the viewer showed raw video. It accepted a dummy estimator and then a new MoveNet process with the same manifest. The camera and viewer kept their PIDs and the camera kept its epoch. |
| Linux x86_64 host | CMake and file snapshots (removed) | The same recording produced a matching multi-person overlay. Both estimator swaps recovered with the original camera and viewer PIDs. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | With KVM, the same model and QNX TensorFlow Lite 2.21.0-r1 produced about six matching overlays per second during a 20-second replay, including 31 matching results with two or more people. Capture-to-pose latency measured 172 ms median and 203 ms p95 after five warm-up results. |

The replay used stock footage of two people passing each other. The viewer showed both poses when the people were visible and briefly showed one pose during overlap. The model and recording are supplied separately from the build. [Replay instructions](../movenet-replay.md) · [Test footage](https://www.pexels.com/video/a-man-and-a-woman-walking-past-at-each-other-9155182/)

The MoveNet backend also cross-compiled with QNX SDP 8.0.4 for AArch64. The [physical Pi runs](#physical-movenet-and-chronological-playback) followed later.

### Timing probes

The MoveNet probes launched the Bazel-built guest image directly through ITF with two TensorFlow Lite threads. With KVM, 40 warm calls on the two-person frame took 144 ms median and 158 ms p95 for `Invoke()` on the host stopwatch. The full estimate took 145 ms median and 160 ms p95 including preprocessing and postprocessing. An idle two-second guest sleep took 2.04 seconds on the host.

Under TCG, the standalone probe measured three MoveNet invocations at 9.1–9.9 seconds on the host stopwatch and 92–101 seconds on the guest monotonic clock. A two-second guest sleep took about 0.20 seconds on the host. The guest clock in this setup ran roughly ten times fast. In the TCG replay, the viewer showed raw video after poses missed its freshness window.

On Linux x86_64, a model-only test used the same two-person frame, two CPU threads, five warm-up calls and 40 measured calls. With LiteRT 2.1.4, MoveNet at 256 pixels on the long edge measured 65.7 ms median and 73.6 ms p95 with built-in kernels, and 14.9 ms median and 18.1 ms p95 with XNNPACK. The published 416 × 416 RTMO-t export with ONNX Runtime 1.23.2 measured 72.8 ms median and 83.9 ms p95.

### MoveNet input size

The QNX LoLa replay looped the same 640 × 360 two-person frame and relaunched only the estimator. In the isolated 1 GiB KVM guest, a 256-pixel long edge measured 174 ms median and 192 ms p95 capture-to-pose, with two people detected. At 224 pixels the timings were 137 / 169 ms, and at 192 pixels they were 121 / 181 ms. Both smaller sizes detected one person on that frame. A separate run during a concurrent benchmark saw two samples above one second at 192 pixels.

The viewer matched poses at each tested size and kept producing 640 × 360 images. The camera epoch and the camera and viewer PIDs stayed fixed across the relaunches. A smoke test in the now-removed CMake snapshot build matched a pose at each of the eight allowed long-edge settings and rejected malformed and out-of-range values. [Resize setting](../movenet-replay.md)
