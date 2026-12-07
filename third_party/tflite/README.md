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

The XNNPACK revision selected by TensorFlow Lite 2.16.1 is `dcbfffb80fb4f6fcfcfb5b3723854ec8797fa546` with archive SHA-256 `91e60eff67bd47f4a3dae855f28f4da7cd95b50362aeebb3df6f0ee9a8042500`. Its hardware detection translation unit compiled with the pinned QNX toolchain, and the resulting object requires `cpuinfo_initialize` and `cpuinfo_isa`. The pinned upstream cpuinfo release has no QNX AArch64 initialization path. QNX Ports provides a separate XNNPACK and cpuinfo port. QNX's AArch64 TensorFlow Lite 2.21.0-r1 binary links XNNPACK, cpuinfo and pthreadpool, which shows that this combination can be built for QNX. The 2.16.1 deployment uses native NEON CPU kernels with the XNNPACK delegate disabled. Enabling the delegate requires a compatible, pinned cpuinfo port and validation of operator delegation and performance on this image. [TensorFlow's XNNPACK pin](https://github.com/tensorflow/tensorflow/blob/v2.16.1/tensorflow/lite/tools/cmake/modules/xnnpack.cmake) · [QNX Ports build instructions](https://github.com/qnx-ports/build-files/tree/main/ports/XNNPACK)
