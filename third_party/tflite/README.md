# MoveNet model and TensorFlow Lite runtime

The standard Pi multimedia deployment uses Google's MoveNet MultiPose Lightning TensorFlow Lite FP16 v1 model. The exact model is 9,585,276 bytes with SHA-256 `d4489f89e6bd6777a8b9a1a16189832131f84ff90d82fae729e670b84d7948dd`. The unmodified model is used with the existing NV12-to-RGB preprocessing and 17 COCO keypoints per person. [Google model listing](https://www.kaggle.com/models/google/movenet/tfLite/multipose-lightning-tflite-float16/1) · [MoveNet MultiPose model card](https://storage.googleapis.com/movenet/MoveNet.MultiPose%20Model%20Card.pdf)

Bazel verifies the same digest for the publisher's Kaggle endpoint and the pinned mirror. The mirror was checked byte-for-byte against the model previously validated in this project. For an offline build, stage those bytes as `1.tflite` in the Bazel distribution directory. The image includes the model's Apache-2.0 license. Google's archived TensorFlow Hub record specifies that license for the exact FP16 v1 model. [Publisher license](https://github.com/tensorflow/tfhub.dev/blob/81fdea8ffa53b5acbd66a012d17fb8f9602c714b/assets/docs/google/models/movenet/multipose/lightning/tflite/float16/lite/1.md#license) [Pinned mirror and license](https://github.com/kleincode/Webcam-Pose-Estimation/tree/fe226d846ff249ab3e6db96f6034278d4db405a2/assets) · [Model pin](dependencies.bzl)

## C runtime

The CPU C library uses TensorFlow Lite **2.16.1** with source archive SHA-256 `c729e56efc945c6df08efe5c9f5b8b89329c7c91b8f40ad2bb3e13900bd4876d`. Bazel compiles the Lite C API and built-in operator resolver with the project's QNX SDP **8.0.5** AArch64 toolchain. The build uses the upstream Lite CPU source set, a FarmHash compiler byte-order fix, and a linker version script for the exported C API. The math and threadpool dependencies are linked into the library. Each dependency's revision, archive, and SHA-256 are in the Bazel pins. [TensorFlow source and license](https://github.com/tensorflow/tensorflow/tree/v2.16.1) · [Archives and checksums](dependencies.bzl) · [Runtime build](runtime.BUILD)

| Component | Redistribution license |
| --- | --- |
| TensorFlow, Google MoveNet, Abseil, FlatBuffers, gemmlowp and Ruy | Apache-2.0 |
| Eigen | MPL-2.0 with separately licensed material listed in Eigen's COPYING files |
| pthreadpool | BSD-2-Clause |
| FarmHash and FXdiv | MIT |
| OouraFFT | Takuya Ooura's redistribution terms in `readme.txt` and `readme2d.txt` |

The IFS carries the license files under `/opt/score-vision/lifecycle/licenses/`. Eigen builds with `EIGEN_MPL2_ONLY`. The public runtime and model pins cover those components. QNX SDP and multimedia components use their separate licensed distribution process. [Image packaging](BUILD.bazel) · [QNX package staging](../../docs/qnx-sdp.md)

```sh
bazel build --lockfile_mode=error --distdir="$distdir" --config=qnx-aarch64 @tflite_cpu//:libtensorflowlite_c.so
```

## ARM acceleration on QNX

The pinned QNX AArch64 compiler defines `__ARM_NEON` for its default little-endian target. TensorFlow Lite selects its native NEON paths at compile time. Disassembly of the QNX `neon_tensor_utils` object shows four-lane vector operations such as `fmul v0.4s, v0.4s, v2.4s`. The FP16 model stores weights in half precision and uses the standard CPU op resolver.

## XNNPACK experiment deferred

We cross-built the TensorFlow Lite 2.16.1 delegate with its pinned XNNPACK `dcbfffb80fb4f6fcfcfb5b3723854ec8797fa546` and cpuinfo `ef634603954d88d2643d5809011288b890ac126e`. XNNPACK's FP16 headers were pinned at `0a92994d729ff76a58f692d3028ca1b64b145d91`. The prototype used Bazel, the existing QNX SDP 8.0.5 toolchain and the XNNPACK production AArch64 kernels with JIT disabled. [XNNPACK pin](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/tools/cmake/modules/xnnpack.cmake) · [cpuinfo pin](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/tools/cmake/modules/cpuinfo.cmake) · [XNNPACK FP16 pin](https://github.com/google/XNNPACK/blob/dcbfffb80fb4f6fcfcfb5b3723854ec8797fa546/cmake/DownloadFP16.cmake)

The QNX Ports XNNPACK change admits QNX in its CMake platform check. The QNX Ports cpuinfo implementation uses the system page for topology, requests privileged I/O for register reads, and reports several ARM extensions as unavailable. The prototype initialized the pinned cpuinfo API using the system page alone. It checked the QNX SIMD bit on every core and used the Arm Cortex-A76 MIDR to identify FP16 and DotProd support. The Pi executed both extensions on all four cores under the existing estimator UID and GID. [QNX Ports XNNPACK change](https://github.com/qnx-ports/XNNPACK/commit/e87a01517fa17d7a15dc8f52edfd813ae6ee36b7) · [QNX Ports cpuinfo import](https://github.com/qnx-ports/cpuinfo/commit/e24489bdfc03ecb422550d28d4382f3dafaaa4f2) · [QNX system page](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/syspage/cpuinfo.html)

TensorFlow Lite 2.16.1's C API uses a resolver without default delegates. After resizing the unchanged MoveNet input to `1 × 128 × 192 × 3`, an explicit probe on the physical Pi created the delegate and called `TfLiteInterpreterModifyGraphWithDelegate`. TensorFlow Lite returned `kTfLiteApplicationError` before partitioning. Tensor **327** is the values output of `TOPK_V2`, whose `k` comes from a shape-dependent calculation. The pinned kernel marks its output dynamic, and the pinned delegate only accepts graphs with static-sized tensors. Applying the delegate after a native warm-up returned the same error. Zero nodes were delegated, and native allocation and invocation succeeded. [C API resolver](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/core/create_op_resolver_with_builtin_ops.cc) · [TOPK_V2 prepare](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/kernels/topk_v2.cc) · [Delegate application](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/core/subgraph.cc#L2251-L2281)

QNX's separately released AArch64 TensorFlow Lite 2.21.0-r1 binary links XNNPACK, cpuinfo and pthreadpool. The MoveNet image uses native NEON kernels. Resuming the XNNPACK experiment requires validating a runtime with dynamic subgraph reshaping or backporting that support to the pinned runtime. The [live Hailo image](../../docs/quickstart/hailo.md) uses a separate YOLOv8s-pose model and HailoRT. [Experiment PR](https://github.com/kitsnet/score-vision-demo/pull/23) · [Newer delegate options](https://github.com/tensorflow/tensorflow/blob/v2.21.0/tensorflow/lite/delegates/xnnpack/xnnpack_delegate.h) · [Board results](../../docs/experiments/xnnpack.md#pi-5-xnnpack-experiment)
