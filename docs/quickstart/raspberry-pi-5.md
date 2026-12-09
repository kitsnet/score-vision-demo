# Reproduce the Raspberry Pi 5 vision demo

Move the managed QNX application onto a Raspberry Pi 5, then replace the virtual inputs and outputs with an IMX708 Camera Module 3, QNX Screen on HDMI, and a Bazel-built TensorFlow Lite C runtime. The roles retain their typed Camera and Pose interfaces and Lifecycle configuration patterns.

The recorded results and acceptance steps are available today. Physical demo video and photographs are pending. [Recorded physical results](../status.md#demonstration-status-hud)

## Stage and build

Use your own licensed QNX SDP 8.0.5 and stage the pinned SDK and BCM2712 PCI package in the same distribution directory. Start with the synthetic image to isolate boot and runtime storage from camera and display setup. [BSP, package and boot variants](../../deploy/qnx/rpi5/README.md#bsp-and-sdk)

```sh
distdir=/path/to/qnx-distdir
bazel build --lockfile_mode=error --distdir="$distdir" \
  --config=qnx-aarch64 --define=vision_logging=remote-diagnostic //deploy/qnx/rpi5:image
```

Stage the separate multimedia bundle, then build the live firmware image with the optional recovery HUD. The pinned QNX AArch64 toolchain builds TensorFlow Lite, and Bazel packages its C library and the pinned model into the IFS. [Multimedia package staging](../qnx-sdp.md#stage-the-raspberry-pi-multimedia-bundle) · [Runtime and model inputs](../../third_party/tflite/README.md)

```sh
python3 deploy/qnx/rpi5/multimedia/stage.py --distdir "$distdir"
bazel build --lockfile_mode=error --distdir="$distdir" \
  --config=qnx-aarch64 --define=vision_logging=remote-diagnostic \
  --define=vision_viewer_hud=1 //deploy/qnx/rpi5:multimedia_image
sha256sum bazel-bin/deploy/qnx/rpi5/ifs-rpi5-multimedia.bin
```

Add `--define=vision_estimator=dummy` when you need to isolate camera and display behavior from inference. The board guide also covers assembling the U-Boot variant. [Multimedia build options](../../deploy/qnx/rpi5/README.md#managed-multimedia-image)

## Boot and check the physical pipeline

1. Prepare the firmware and DTB files on SD. Install the selected IFS using the filename in `config.txt`. Keep known-good boot media available. [Firmware file layout](../../deploy/qnx/rpi5/README.md#firmware-boot-files) · [Installing the multimedia IFS](../../deploy/qnx/rpi5/README.md#boot-the-multimedia-image)
2. With the board unpowered, connect the camera, HDMI0 display and debug UART. Boot with Ethernet unplugged. Capture serial from reset and record the commit, IFS hash and active immutable policy ID.
3. Check role readiness, the camera's negotiated NV12 mode, MoveNet initialization and Screen dimensions. Observe movement, multiple people and an empty scene on HDMI. Compare visual behavior with the diagnostic records.
4. Use the [managed acceptance procedure](../../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance) to test separate crash and Alive Supervision scenarios, camera replacement and orderly shutdown. Use the [presentation measurement procedure](../../deploy/qnx/rpi5/README.md#measure-live-presentation) to record capture-to-Screen-post and displayed pose age as separate quantities.

For another peripheral, follow the same progression used here. Confirm a standalone vendor probe under the intended identities, wire the backend into its application role, and verify the assembled image under the reviewed immutable policy. Bring a new library up behind the existing application boundary, with a known fixture and the previous backend available for comparison. [Hardware diagnostic targets](../../deploy/qnx/rpi5/README.md#standalone-hardware-diagnostics) · [Policy collection and review](../security.md#policy-development-for-hardware-and-services)
