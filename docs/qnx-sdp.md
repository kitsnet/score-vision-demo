# QNX SDP 8.0.5

The project uses the released S-CORE C++ toolchain v1.1.0 for x86_64 and AArch64. The release points to the same commit as v1.1.0-rc3. It uses GCC 12.2.0 and keeps the existing `sdp_8.0.0` platform constraint. Its default 8.0.5 and 8.0.6 archive URLs point to the restricted S-CORE SDK package repository. This project uses its own licensed Software Center installation and supplies that archive through the upstream `gcc.sdp` extension. [Toolchain release](https://github.com/eclipse-score/bazel_cpp_toolchains/releases/tag/v1.1.0) · [Version matrix](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0-rc3/packages/version_matrix.bzl) · [S-CORE SDK access](https://github.com/orgs/eclipse-score/discussions/2508)

The signed-in Download Center folder for the previous 8.0.4 archive listed installers through 8.0.4. QNX publishes the 8.0.5 update as a complete patch set in Software Center. The public S-CORE recipe installs that patch set and pins the QEMU virt, virtio block and `libqnxnoexcept` add-ons. The project's myQNX entitlement installed these inputs in a fresh destination with Software Center 2.0.4. A second installation from the cached QNX packages yielded the same archive SHA-256. [Download Center folder](https://www.qnx.com/download/group.html?programid=79851) · [QNX release notes](https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.5_prod_release_notes/8.0.5_rn.html) · [Pinned S-CORE recipe](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/patchsets/8.0.5/patchset_1.plist)

Both compilers and both ImageFS 0.1.0 toolchains import `@qnx_sdp_8_0_5_pkg`. The archive contains the public recipe's root `BUILD.bazel`, which provides `ar_*`, `gcov_*`, `strip_*` and include-directory targets for each CPU. ImageFS uses the same descriptor's `mkifs`, `host_dir`, `host_all` and target groups. The move to shared repository and suffixed tool labels follows Reference Integration. The tested guest and SSH configurations belong to the existing Communication and ITF pins. [Reference Integration migration](https://github.com/eclipse-score/reference_integration/pull/514) · [AArch64 QEMU image follow-up](https://github.com/eclipse-score/reference_integration/pull/527)

## Prerequisites on a clean Linux host

1. **Obtain an account, package access and a license.** Create a myQNX account and confirm that it can access the pinned QNX SDP 8.0.5 packages. Obtain a QNX SDP 8 license appropriate for your use. QNX Everywhere is an option for eligible non-commercial use. [Account and license setup](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md)
2. **Set up download authentication.** Prefer a `machine qnx.com` entry in your own `~/.netrc` with file mode `0600`. The S-CORE SDK installer wrapper and QNX Bazel credential helper can read it. The demo's QNX configurations already register the helper for authenticated `*.qnx.com` downloads, such as the Pi 5 PCI package. Other repositories must register a helper if Bazel fetches protected QNX downloads there. [Credential sources](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md#credential-sources) · [Bazel download authentication](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0/docs/consumers/qnx_authentication.md) · [Demo Bazel configuration](../.bazelrc)
3. **Activate the license on the build host.** Install QNX Software Center on the build host, then use it or its CLI to activate your license key and confirm activation. The activated license file is normally `~/.qnx/license/licenses`. [Activation steps](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md#activate-the-license-key)
4. **Make the activated file available to Bazel.** Copy it to `/opt/score_qnx/license/licenses` for the demo's pinned S-CORE C/C++ toolchain and make it readable by the build user. A separate repository can set `license_path` on its `gcc.toolchain` declaration to use a different file visible to build actions. Keep activated licenses and account credentials outside the SDK archive and Git. [Toolchain license configuration](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0/docs/consumers/qnx_integration.md#configure-licensing)
5. **Supply the locked SDK archive.** Obtain a copy with the locked checksum through a source your entitlement permits, or reconstruct it from QNX packages with the recipe below. Stage it in a local Bazel distribution directory. This path works without access to the demo's private GHCR package. [Reconstruction](#recreate-the-local-sdk-archive) · [Local staging](#stage-and-publish)

## SDK and image inputs

| Area | Comparison with the 8.0.4 inputs |
| --- | --- |
| Host tools | GCC is still 12.2.0. The installed compiler build is `12.2.0.00500T202604231841L`. The `qcc` executable and licensing library match the previous bytes. The SDK supplies updated `mkifs`, `dumpifs` and `secpolcompile`. |
| Kernel and storage | The instrumented SMP kernel and C/C++ runtime libraries changed. The new QNX6 driver, formatter and filesystem notification binaries use the prior paths. The RAM block driver matches the previous bytes. |
| Random and crypto | The `random` executable and OpenSSL qcrypto provider match the previous bytes. The qcrypto core library changed. The image uses the BSP-derived configuration and the existing start order. |
| Raspberry Pi networking | PCI server, `io-sock` and the Cadence Ethernet driver come from the new SDP. The official CTI uses the same BSP release and BCM2712 PCI package as this project. The BSP supplies the existing RP1, GPIO and serial components. The DHCP hook runner and `if_up` match the previous bytes. |
| Shell and SSH | The SDK updates Toybox to package build `0.8.11.00051T202603161435L`. Its command table still covers the 23 image links and omits `df`. The `ksh` and native `df` match the previous bytes. OpenSSH remains 9.9p2, with rebuilt binaries and the same `sshd-session` and SFTP paths. |
| Security and tracing | The updated host tools compile the immutable policy. The SSH preauthentication type can adopt the existing 15:6 account through scoped credential abilities. The guest SDK updates policy tools, the instrumented kernel, `tracelogger` and `traceprinter`. Physical-board trace capture requires a board run. |

The compared AArch64 QNX6, random, PCI, Ethernet, Toybox, SSH, policy and trace binaries retained their direct shared library dependencies. [QNX 8.0.5 release notes](https://www.qnx.com/developers/docs/relnotes8.0/com.qnx.doc.release_notes/topic/8.0.5_prod_release_notes/8.0.5_rn.html) · [Pi 5 CTI package pins](https://gitlab.com/qnx/custom-target-image-builds/repo/-/blob/68c32f6909a14ea79b2593bf0ec016f13641362e/targets/rpi5/qsc_install_packages.list)

## Recreate the local SDK archive

Use your own entitlement. The public release contains source and build instructions. Private hosted installation, archive storage, and licensed cache contents need permission under the applicable terms. Keep assembled IFS images, activated licenses and proprietary inputs out of the public distribution. [Publication checklist](publication.md) · [QNX distribution terms](https://www.qnx.com/legal/licensing/oem-distribution/)

After activating your license, use QNX Software Center 2.0.4, Git, GNU tar 1.35 and gzip 1.12 to reproduce the pinned archive on an x86_64 Linux host. Substitute the absolute path to your installed CLI in the `qsc` assignment. This recipe invokes the vendor CLI directly, so it prompts for myQNX credentials and passes them as arguments. Run it on a trusted host and keep its session output private. When installing through the upstream S-CORE Bazel wrapper, use the protected `~/.netrc` setup above. [Software Center guide](https://www.qnx.com/download/download/77229/QNX_Software_Center_2.0_License_Manager_and_Users_Guide_20240911.pdf) · [Pinned S-CORE SDK user guide](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/user-guide.md)

```bash
set -euo pipefail
umask 022
sdk_work=$(mktemp -d)
qsc="$HOME/qnx/qnxsoftwarecenter/qnxsoftwarecenter_clt"
git clone https://github.com/eclipse-score/qnx_sdp.git "$sdk_work/recipe"
git -C "$sdk_work/recipe" checkout --detach b134b60dac6c0e057a793d89c0b5b7c473e196bb
read -r -p 'myQNX username ' myqnx_user
read -r -s -p 'myQNX password ' myqnx_password
printf '\n'
"$qsc" -myqnx.user "$myqnx_user" -myqnx.password "$myqnx_password" \
  -mirrorBaseline qnx800 -destination "$sdk_work/qnx_sdp_805" \
  -importAndInstall "$sdk_work/recipe/patchsets/8.0.5/patchset_1.plist"
unset myqnx_user myqnx_password
install -m 0644 "$sdk_work/recipe/templates/sdp/BUILD.template" "$sdk_work/qnx_sdp_805/BUILD.bazel"
mkdir "$sdk_work/qnx-distdir"
LC_ALL=C tar --sort=name --format=gnu --mtime=@0 --owner=0 --group=0 --numeric-owner \
  -C "$sdk_work" -cf - qnx_sdp_805/BUILD.bazel qnx_sdp_805/host qnx_sdp_805/target |
  gzip -n -1 > "$sdk_work/qnx-distdir/qnx_sdp_805.tar.gz"
sha256sum "$sdk_work/qnx-distdir/qnx_sdp_805.tar.gz"
```

Compare the resulting checksum with the one in `MODULE.bazel`. If the bytes differ, compare the Software Center installation package list and archive contents. The demo's locked build requires the exact pinned digest. The archive has a `qnx_sdp_805/` prefix and contains the host tools, target sysroots and upstream Bazel descriptor. Compiler licenses and Software Center account state are outside the archive. [SDK declaration](../MODULE.bazel)

Software Center can also record a local installation's package selection with `"$qsc" -destination "$sdk_work/qnx_sdp_805" -exportPatchSetText "$sdk_work/installed.plist"`. Import a reviewed export into a separate directory with `-importAndInstall`. The current pin uses the public S-CORE patch set above. [Software Center guide](https://www.qnx.com/download/download/77229/QNX_Software_Center_2.0_License_Manager_and_Users_Guide_20240911.pdf)

## Stage and publish

For a local build, put your `qnx_sdp_805.tar.gz` in a private directory. Run the provisioner from the demo repository root with that directory as `--distdir`. It verifies the archive against the lockfile and stages it under the blob's `sha256:<digest>` basename for Bazel. Use the same distdir in the build. Maintainers with private `ghcr.io/kitsnet/qnx-sdp` access can also stage from the registry using `GHCR_USERNAME` and `GHCR_TOKEN`. Those credentials are separate from myQNX authentication. [Private package and CI setup](ci-caching.md#private-sdk-storage)

```bash
distdir=/absolute/path/to/qnx-distdir
python3 .github/ci/qnx_sdk.py stage MODULE.bazel.lock --architecture x86_64 --distdir "$distdir"
```

Continue with the [local QNX build and boot](quickstart/virtual-qnx.md#build-and-boot-on-serial).

For standard Pi 5 images, run stage with `--architecture aarch64` to stage the SDK and the BCM2712 PCI 3.0 package together. That package retains its authenticated QNX Download Center fallback. The [Hailo builds](quickstart/hailo.md#prepare-and-build) use a separate experimental PCI 3.2 package from the Software Center cache and the same [multimedia bundle](#stage-the-raspberry-pi-multimedia-bundle).

## Trusted GHCR seed

The manual seed on `main` reproduced the 1,429,296,124-byte archive, verified the locked SHA-256 and published it to private GHCR using the repository token. QNX CI stages the digest with its read-only package token. The maintainer setup covers the main-restricted `sdk-publish` environment, the activated license, the pinned generation inputs and the runner storage checks. [Seed workflow and maintainer setup](ci-caching.md#seed-the-shared-qnx-sdp-805-archive) · [Successful seed run](https://github.com/kitsnet/score-vision-demo/actions/runs/47409459433)

## Raspberry Pi camera and graphics catalog

The following package versions were visible under the project's myQNX account in Software Center after mirroring `qnx800` and selecting the 8.0.5 installation. Use **Available** in Software Center with the 8.0.5 installation selected and enable **Experimental Packages** for Raspberry Pi Sensor Framework. The CLI can show the same entitlement with `-destination "$sdk_work/qnx_sdp_805" -listAccessible` and fetch a selected release with `-downloadPackage ID/VERSION`. Download-only verification succeeded for Sensor Framework base, Pi 5 hardware support, IMX708 and the three Screen board packages. [QNX CTI package instructions](https://www.qnx.com/developers/docs/qnxeverywhere/com.qnx.doc.target_images/topic/cti/customization.html) · [Pi 5 CTI package list](https://gitlab.com/qnx/custom-target-image-builds/repo/-/blob/68c32f6909a14ea79b2593bf0ec016f13641362e/targets/rpi5/qsc_install_packages.list)

| Software Center package ID | Version |
| --- | --- |
| `com.qnx.qnx800.target.sf.base` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.sf.camapi` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.sf.camera.ipc_server` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.sf.hw.rpi5` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.sf.platform.broadcom.rpi5` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.sf.camera.imx708` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.sf.rpi_isp_tuning_example` | `0.3.0.00207T202507171524L` |
| `com.qnx.qnx800.target.screen.base` | `4.3.0.00572T202605261514L` |
| `com.qnx.qnx800.target.screen.board.rpi` | `1.0.0.00135T202511211618L` |
| `com.qnx.qnx800.target.screen.board.rpi.mesa` | `25.1.1.00046T202510100921L` |
| `com.qnx.qnx800.target.screen.board.rpi.server` | `1.0.0.00083T202511201325L` |
| `com.qnx.qnx800.target.screen.board.common_drm` | `1.0.0.00135T202511211618L` |
| `com.qnx.qnx800.target.screen.board.common_mesa` | `25.1.1.00046T202510100921L` |
| `com.qnx.qnx800.target.screen.board.libdrm.v2` | `2.0.1.00018T202510031245L` |

QNX also publishes the CTI runtime APKs in its 8.0.5 AArch64 `qnx-extra` feed. The feed lists `qnx-rpi-camera-ipa`, `qnx-sf-base`, `qnx-sf-camapi`, `qnx-sf-hw-rpi5` and `qnx-sf-camera-imx708` at `8.0.5-r0`, and `qnx-screen-rpi` at `8.0.5-r1`. Fetch the camera IPA from this feed or use the official CTI build to stage its pinned APK. The camera codelab uses the accessible Raspberry Pi 5 Quick Start Target Image package `com.qnx.qnx800.quickstart.rpi5/0.5.0.00050T202609021847L` for its 8.0.5 reference. [Camera IPA APK](https://repo.oss.qnx.com/8.0.5/qnx-extra/aarch64/qnx-rpi-camera-ipa-8.0.5-r0.apk) · [QNX 8.0.5 AArch64 APK feed](https://repo.oss.qnx.com/8.0.5/qnx-extra/aarch64/) · [QNX Raspberry Pi 5 camera codelab](https://qnx.github.io/codelabs/configure-multiple-camera-sources-on-RPI5/index.html)

## Stage the Raspberry Pi multimedia bundle

The [multimedia package inventory](../deploy/qnx/rpi5/multimedia/packages.json) records every input archive's exact version, SHA-256, source and selected files. Screen uses the Software Center base, DRM, Mesa and board driver versions pinned by CTI. The camera probe builds with the entitled Sensor Framework headers and uses the CTI 8.0.5 runtime libraries, IMX708 tuning data and camera IPA. The CTI Pi 5 platform APK links the IPA and libyaml. Use the pinned `yaml=0.2.5-r0` from CTI's 8.0.3 fallback feed with the same 8.0.5 SDK. [CTI package selection](https://gitlab.com/qnx/custom-target-image-builds/repo/-/blob/68c32f6909a14ea79b2593bf0ec016f13641362e/apk/world.preinstall_aarch64)

Download the inventory's `software_center` entries using the existing myQNX entitlement, with the 8.0.5 installation selected. For the CLI, use `qnxsoftwarecenter_clt -destination "$sdk_work/qnx_sdp_805" -downloadPackage ID/VERSION` in the same authenticated session used for the SDK. Print the exact selection from the repository root.

```sh
python3 - <<'PY'
import json
from pathlib import Path

inventory = json.loads(Path("deploy/qnx/rpi5/multimedia/packages.json").read_text())
for package in inventory["packages"]:
    if "software_center" in package:
        print(package["software_center"])
PY
python3 deploy/qnx/rpi5/multimedia/stage.py --distdir "$distdir"
```

The packer uses the Software Center cache by default, downloads the pinned CTI APKs from their recorded URLs, verifies each SHA-256 and copies only the inventory's selected members. Use `--archives /path/to/archives` to supply already downloaded inputs. The result is a Pi-only tarball and a digest-named distdir entry. Bazel verifies the same bundle digest from its lockfile. The existing private GHCR provisioning still supplies the common SDK and PCI inputs. Use local distribution directories for the multimedia bundle until redistribution to the private package has been confirmed under the add-on licenses. The registry URL reserves the checksum-addressed location for that case. No multimedia binaries are required in Git or in the common SDK archive. [Pi 5 build and serial commands](../deploy/qnx/rpi5/README.md#multimedia-image-and-probes)
