# XNNPACK on the Raspberry Pi 5

[Verification status](../status.md)

The delegate failed to partition the MoveNet graph. The [deployed profile](../verification/inference.md#pi-5-movenet-configuration-sweep) uses native TensorFlow Lite kernels.

## Pi 5 XNNPACK experiment

The pinned TensorFlow Lite 2.16.1 XNNPACK prototype cross-built with QNX SDP 8.0.5 and passed the packed multimedia IFS audit. The physical Pi 5 reported MIDR `414fd0b1` and the QNX SIMD bit on all four cores. The per-core diagnostic executed scalar and vector FP16 arithmetic and DotProd with the estimator's UID and GID `21002:21002` under immutable policy `2605651840`. The probe successfully created the XNNPACK delegate using the staged runtime.

Applying the delegate to the unchanged model at 192 pixels and one thread returned `kTfLiteApplicationError` for dynamic tensor 327, both immediately after resizing and after native warm-up. **Zero nodes were delegated.** Inference completed with native kernels. Accelerated throughput, CPU consumption, skeleton age and output agreement could therefore not be measured. The experiment stayed at the initial profile and is deferred. [Port and graph findings](../../third_party/tflite/README.md#xnnpack-experiment-deferred)

| Native 192 pixels, one thread | Invoke median / P95 | Inferences/s | Capture-to-pose median / P95 | Estimator CPU | System CPU |
| --- | ---: | ---: | ---: | ---: | ---: |
| Historical IMX708 configuration sweep | 64.48 / 68.61 ms | 12.85 | 96.83 / 111.53 ms | 84.2% | 30.5% |
| Short fixed NV12 replay on the Pi | 61.85 / 64.75 ms | 13.38 | 78.86 / 97.31 ms | 83.8% | 56.5% |

The replay used the existing managed applications, genuine LoLa shared memory, the immutable policy and a 640 × 360 recorded frame. It produced one person on all 267 sampled inferences. Screen posted 28.43 frames/s at the file provider's cadence to its 1024 × 600 logical display and included an overlay on all 568 sampled posts. Displayed skeleton age was 113.71 ms median and 150.42 ms P95, with zero duplicate or regressing frame IDs. Estimator CPU uses one core as 100%. System CPU uses all four cores and includes different platform loads, with DRM alone consuming about one core during the replay. The existing physical IMX708 run with movement measured 30.03 posts/s and displayed skeleton age of 152.64 ms median and 188.06 ms P95. [Live presentation baseline](../verification/pi5.md#low-latency-live-presentation)

After the experiment the Pi rebooted autonomously into the stock native image with the same immutable policy. All four roles reached ready. Live 768 × 432 IMX708 video through LoLa produced 150 successful Screen posts in 5.003 seconds, with zero replaced, busy or unavailable submissions. The measurement ends at Screen submission.
