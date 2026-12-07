# MoveNet model and TensorFlow Lite runtime

The multimedia deployment uses Google's MoveNet MultiPose Lightning TensorFlow Lite FP16 v1 model. The exact model is 9,585,276 bytes with SHA-256 `d4489f89e6bd6777a8b9a1a16189832131f84ff90d82fae729e670b84d7948dd`. The unmodified model is used with the existing NV12-to-RGB preprocessing and 17 COCO keypoints per person. [Google model listing](https://www.kaggle.com/models/google/movenet/tfLite/multipose-lightning-tflite-float16/1) · [MoveNet MultiPose model card](https://storage.googleapis.com/movenet/MoveNet.MultiPose%20Model%20Card.pdf)

Bazel verifies the same digest for the publisher's Kaggle endpoint and the pinned mirror. The mirror was checked byte-for-byte against the model previously validated in this project. For an offline build, stage those bytes as `1.tflite` in the Bazel distribution directory. The image includes the model's Apache-2.0 license. [Pinned mirror and license](https://github.com/kleincode/Webcam-Pose-Estimation/tree/fe226d846ff249ab3e6db96f6034278d4db405a2/assets) · [Model pin](dependencies.bzl)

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

## Optional XNNPACK experiment

Build the Pi multimedia image with `--define=vision_tflite=xnnpack` and the existing QNX AArch64 configuration. The runtime still exports the TensorFlow Lite C API and uses the built-in resolver for operators outside delegate partitions. Omit the define and rebuild to select the original native NEON runtime. The app, model, input sizes, thread settings and generated Lifecycle configuration are shared by both builds.

```sh
bazel build --lockfile_mode=error --distdir="$distdir" --config=qnx-aarch64 \
  --define=vision_tflite=xnnpack --define=vision_logging=remote-diagnostic \
  //deploy/qnx/rpi5:multimedia_image
```

The experiment keeps the TensorFlow Lite 2.16.1 XNNPACK pin `dcbfffb80fb4f6fcfcfb5b3723854ec8797fa546` and cpuinfo pin `ef634603954d88d2643d5809011288b890ac126e`. XNNPACK's FP16 headers are pinned at `0a92994d729ff76a58f692d3028ca1b64b145d91`. Bazel verifies their archive digests. The opted-in image adds their BSD-3-Clause, BSD-2-Clause and MIT license files, respectively. [Archive pins](dependencies.bzl) · [TensorFlow Lite's XNNPACK pin](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/tools/cmake/modules/xnnpack.cmake) · [TensorFlow Lite's cpuinfo pin](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/tools/cmake/modules/cpuinfo.cmake)

The QNX Ports XNNPACK change admits QNX in its CMake platform check. This build uses the pinned revision's production AArch64 kernels through Bazel and forwards the extension architecture flag to the QNX assembler for the assembly kernels. It leaves JIT disabled. The QNX Ports cpuinfo implementation reads topology from the system page, requests privileged I/O for register reads, and reports several ARM extensions as unavailable. The adapter uses the pinned cpuinfo API and Arm MIDR decoder with the QNX system page alone. It checks the kernel's SIMD bit on all CPUs and enables FP16 arithmetic and DotProd only when every CPU identifies as Arm Cortex-A76. BF16 and I8MM stay disabled. Optional instructions are compiled in separate kernel targets. [QNX Ports XNNPACK change](https://github.com/qnx-ports/XNNPACK/commit/e87a01517fa17d7a15dc8f52edfd813ae6ee36b7) · [QNX Ports cpuinfo import](https://github.com/qnx-ports/cpuinfo/commit/e24489bdfc03ecb422550d28d4382f3dafaaa4f2) · [QNX system page](https://qnx.com/developers/docs/8.0/com.qnx.doc.neutrino.building/topic/syspage/cpuinfo.html) · [Cortex-A76 technical reference](https://documentation-service.arm.com/static/5f562083235b3560a01e03bc)

The runtime logs the count of nodes and partitions replaced by XNNPACK. The count includes folded static weight unpacking. Use the MoveNet invoke and Screen statistics to measure the effect on the pipeline. [Board measurements](../../docs/status.md#pi-5-xnnpack-experiment)
