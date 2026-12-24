# 6. Deploy your application to Raspberry Pi 5

Move the autonomous counter to an AArch64 board image. Keep the application synthetic for the first boot so a failure can be traced to the toolchain, board initialization, policy or Lifecycle without adding a peripheral driver. Use a 64-bit Pi 5 firmware boot, a debug UART, and separate known-good recovery media. [Pinned QNX board support package](https://github.com/qnx/bsp_raspberrypi-bcm2712-rpi5/tree/573dda1a1ca387551e5413eeb84db5a4721e5ce3) · [QNX BSP hardware setup](https://www.qnx.com/developers/docs/BSP8.0/com.qnx.doc.bsp_raspberrypi.bcm2712.rpi5_8.0/topic/bsp_hw.html)

## Add the AArch64 build and board inputs

1. Add the AArch64 `gcc.toolchain` and `imagefs.toolchain` declarations and `use_repo` entries from the [demo module](../../MODULE.bazel), using the same multiarch SDK archive as Chapter 4. Add the `qnx-aarch64` platform and compiler/ImageFS selectors from the [demo Bazel configuration](../../.bazelrc). Cross-build just the application first.
2. Create `deploy/qnx/rpi5/dependencies.bzl`. Adapt the `rpi5` extension from the [board dependencies](../../deploy/qnx/rpi5/dependencies.bzl) for the public QNX BSP revision and the pinned MSI-X change. Stage the entitled BCM2712 PCI module `3.0.0.03044T202509231229L` in your private distdir under its QNX package filename. Verify its digest before adding the lock. Declare `use_extension` and `use_repo` for the BSP, patch and PCI inputs. Use board support package sources and license notices rather than committing generated board binaries.
3. Create `deploy/qnx/rpi5/{BUILD.bazel,boot.build,system.build}` from the synthetic [Pi image package](../../deploy/qnx/rpi5/). Reuse the relevant `build_bsp.sh`, `ifs.bzl`, startup, serial and storage portions. Build the `startup-bcm2712-rpi5` ELF and give it to the firmware boot build file as a declared input. Retain the board startup, UART, random service, QNX6 RAM storage, and the platform services that your image needs. Adapt their startup paths, script dependencies and policy process types to the counter. Keep optional network and multimedia services out of the first test or gated independently of Lifecycle.
4. Adapt the [`rpi5_image` macro](../../deploy/qnx/rpi5/ifs.bzl) and its private rule. Follow the [synthetic image declaration](../../deploy/qnx/rpi5/BUILD.bazel) for `name = "image"`, `out = "ifs-rpi5.bin"`, `srcs`, `extra_build_files` and the compiled `policy` input. Include your Chapter 4 `//deploy/qnx:autonomous_payload`. The macro supplies `:firmware.build` and `:startup-bcm2712-rpi5`. Omit the optional U-Boot pair for the first build.
5. Point the board scripts at `/opt/score-counter/bin/startup.sh`. Update the board policy and boot logs for the services you kept. Generate the same role manifests and Launch Manager configuration at build time. Adapt the [packed-image audit](../../deploy/qnx/rpi5/audit/verify_image.py) and script inventory to check your counter paths, credentials and policy. The demo's estimator checks are specific to vision. [Image variants and checks](../../deploy/qnx/rpi5/README.md#image-variants-and-checks)

```sh
bazel build --lockfile_mode=update --config=qnx-aarch64 --distdir="$distdir" \
  //apps/publisher //apps/consumer //apps/state_manager
bazel build --lockfile_mode=update --config=qnx-aarch64 --distdir="$distdir" \
  //deploy/qnx/rpi5:image
sha256sum bazel-bin/deploy/qnx/rpi5/ifs-rpi5.bin
```

Use the SDK's `dumpifs` to check the bootstrap, CPU, expected tools and scripts, application executable paths, manifest and policy. Audit commands called from the boot script, including error paths. A missing shell utility can leave the shell available while the application never starts. Record the lockfile, IFS digest and build revision before moving to the board.

## Prepare and boot test media

Keep the known-good card offline. On a freshly prepared FAT test boot partition, install the pinned Pi 5 model and D0 device trees, overlay map and D0 overlay. First stage them on the host. Review other boot settings for your board, especially cooling requirements. [Reference firmware selection](../../deploy/qnx/rpi5/README.md#firmware-boot-files)

```sh
staging=$(mktemp -d)
mkdir "$staging/overlays"
firmware=https://raw.githubusercontent.com/raspberrypi/firmware/676efed1194de38975889a34276091da1f5aadd3/boot
for file in bcm2712-rpi-5-b.dtb bcm2712d0-rpi-5-b.dtb bcm2712-d-rpi-5-b.dtb \
  overlays/overlay_map.dtb overlays/bcm2712d0.dtbo COPYING.linux; do
  curl -fL "$firmware/$file" -o "$staging/$file" || exit 1
done
printf '%s\n' arm_64bit=1 enable_uart=1 kernel=ifs-rpi5.bin > "$staging/config.txt"
cp bazel-bin/deploy/qnx/rpi5/ifs-rpi5.bin "$staging/"
```

Copy the contents of the staging directory to the test boot partition's root. Verify that the IFS on the card has the same SHA-256 as the build output.

After safely unmounting, insert the test card with power off. Connect the Pi 5 dedicated debug UART to a 3.3 V serial adapter at 115200 baud, 8N1 with no flow control. Capture serial from power-on with Ethernet unplugged. Expect a QNX boot banner and successful storage and policy initialization followed by the same Launch Manager and counter records as in QEMU. Use `pidin ar` and the counter's runtime log to check that the right packaged applications were started. Perform orderly shutdown and repeat one boot. For a release acceptance, capture separate crash and supervision results on the exact image.

If there is no serial output, check firmware revision, config, device tree, UART routing and the serial connection before changing application code. If the BSP starts but Lifecycle does not, check the first failed platform marker and the packed commands. Compare the recorded image hash with the file on the card. Agent-observed serial and maintainer-observed physical behavior should both be recorded where relevant.

> **Codex task:** Cross-build and audit the packed image. Use only the approved serial and fault operations on the designated target. Record boot and process evidence, and hand off power, media and physical observation to the maintainer.

The demo's [synthetic board bring-up](../verification/pi5-bring-up.md#raspberry-pi-5-ifs-assembly-and-board-bring-up) demonstrates this platform path. Cross-building the counter alone would give build evidence. Its autonomous boot still requires physical execution. Continue with [platform extensions](07-extending-the-platform.md).
