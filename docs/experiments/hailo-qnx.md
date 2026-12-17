# Hailo-8L build experiment on QNX

The manual `//third_party/hailo:qnx_build` target prepares the inputs for a Raspberry Pi 5 hardware experiment. It leaves the Pi images on BCM2712 PCI 3.0 and the estimator on MoveNet. It produces no boot image and runs no inference.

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

Two older YOLOv8s-pose files passed a static inspection. Both have version 0, the declared payload length and MD5, and [architecture 3 (Hailo-8L)](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/hef.proto#L80). Their required extension IDs 0, 3, 4, 12 and 26 appear in the [runtime's supported list](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/src/hef/hef_internal.hpp). The build downloads neither model.

| Model Zoo HEF | Compiler SDK | File SHA-256 |
| --- | --- | --- |
| [v2.10.0](https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v2.10.0/hailo8l/yolov8s_pose.hef) | 3.26.0 | `93dd32a1925aeb6a298ccdd966299c78f99a9a05851df1eb3a0d9b6245619ec3` |
| [v2.11.0](https://hailo-model-zoo.s3.eu-west-2.amazonaws.com/ModelZoo/Compiled/v2.11.0/hailo8l/yolov8s_pose.hef) | 3.27.0 | `822b23156945120a14dd8f21ddc89cb0f01ef869d619d3a88ee706cdf1c13f6b` |

## What remains on the Pi

The [driver](https://github.com/qnx/hailo8-qnx-pcie-driver/blob/bab8c63a8cc1da58b23b4f166825ce56812d4692/src/fw/nnc.c#L163) looks for PCI ID `1e60:2864`. The [runtime](https://github.com/qnx-ports/hailort/blob/50d78d2c8d5b5a8a8895bd41b76d05f3986e10f2/hailort/libhailort/src/device_common/device_internal.cpp#L715) checks for an 8L HEF on an 8L device. Neither establishes that the installed accelerator works with the port.

Use a separate [diagnostic image](../security.md#policy-development-for-hardware-and-services) to verify RP1 and accelerator enumeration together, firmware loading, device identity and loading and running one of the candidate HEFs. Inspect its actual tensor layout before reusing the [pose detector comparison](pose-detectors.md#alternative-pose-detectors). Record policy and restart behavior before considering an estimator change.
