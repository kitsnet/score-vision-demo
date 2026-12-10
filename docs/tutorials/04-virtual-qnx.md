# 4. Boot the counter on virtual QNX

Cross-compile the same counter on a Linux host and package it in an image filesystem (IFS), a bootable QNX image containing the startup program, runtime utilities and application payload. It should activate an enforced security policy and start Launch Manager from boot, even with networking disabled. Start from the [pinned Communication QNX environment](https://github.com/eclipse-score/communication/tree/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/quality/integration_testing/environments/qnx8_qemu) and its guest build file. The [S-CORE SDK recipe](https://github.com/eclipse-score/qnx_sdp/tree/b134b60dac6c0e057a793d89c0b5b7c473e196bb) describes the licensed inputs.

## Select and stage the SDK and toolchains

### Prepare your account and license

1. Create a myQNX account, confirm access to the QNX SDP 8.0.5 packages and obtain a QNX SDP 8 license appropriate for your use. [Account and license setup](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md)
2. Set up authentication for package downloads. Prefer a `machine qnx.com` entry in your own `~/.netrc` with mode `0600` where supported. [Download credential sources](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md#credential-sources)
3. Activate the license on the Linux build host with QNX Software Center or its CLI. Make the activated file from `~/.qnx/license/licenses` readable to the toolchain at `/opt/score_qnx/license/licenses`, or set `license_path` on your `gcc.toolchain` declaration to a path available to Bazel build actions. Keep credentials and license files outside the archive and repository. [License activation](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md#activate-the-license-key) · [Bazel toolchain licensing](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0/docs/consumers/qnx_integration.md#configure-licensing)

### Configure the counter repository

1. Obtain a compatible SDK archive under your own entitlement or use the standalone Software Center recipe to reconstruct `qnx_sdp_805.tar.gz` from the pinned public patch set. The reconstruction needs neither the vision checkout nor its private GHCR package. [Standalone SDK recipe](../qnx-sdp.md#recreate-the-local-sdk-archive)
2. Add `platforms` 1.1.0, `score_bazel_platforms` 1.3.0, `score_bazel_cpp_toolchains` 1.1.0 and `score_rules_imagefs` 0.1.0 as development dependencies. Copy the `gcc.sdp`, x86_64 `gcc.toolchain`, `imagefs.toolchain` and their `use_repo` declarations into your own module. Keep the repository names and `strip_prefix = "qnx_sdp_805"` for this example. Set `sha256` to your reviewed archive digest. For local use, set `url` to a placeholder such as `https://example.invalid/qnx_sdp_805.tar.gz` and pass the directory containing the matching file as `--distdir`. If you use an approved private source, name the staged file after its URL basename, even when that basename is a digest. Bazel checks the local file by basename and digest before downloading. [Demo module](../../MODULE.bazel) · [Bring your own SDK](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0/docs/consumers/qnx_integration.md#use-your-own-sdp)
3. In your `.bazelrc`, copy the `_qnx` optimization, C++17 and Python bootstrap options and `--sandbox_writable_path=/var/tmp` from the demo. Have `build:_qnx` inherit your shared `counter` config. Keep `common:qnx-x86_64 --config=_qnx` and copy the x86_64 platform and toolchain labels. The compatibility constraint ends in `sdp_8.0.0` even though the archive and compiler toolchain setup select 8.0.5. Keep this build independent of the test-only runner and network wrapper. Adapt the Communication QEMU export patch to expose the init build file and guest configuration. Declare the patch in a Bazel package and add it to your existing Git override. [Demo Bazel configuration](../../.bazelrc) · [Communication QEMU export patch](../../tests/qnx/communication_qemu_environment.patch)

If Bazel in the counter repository must fetch an authenticated QNX download, copy the pinned upstream helper into `tools/qnx_credential_helper.py`, keep it executable and add these settings to your `.bazelrc`. Alternatively, register the helper with an absolute path in your local Bazel configuration. A build with all protected inputs staged locally can omit this helper. [Pinned helper](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0/tools/qnx_credential_helper.py) · [Download authentication](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.1.0/docs/consumers/qnx_authentication.md)

```text
common:_qnx --credential_helper_timeout=60s
common:_qnx --credential_helper=*.qnx.com=%workspace%/tools/qnx_credential_helper.py
```

## Assemble the IFS

Create `deploy/qnx/BUILD.bazel` with a `pkg_filegroup` called `autonomous_payload`. Assemble `pkg_files` groups for the same binaries used in Chapter 3 (mode 0755), the compiled QNX Lifecycle config and role manifests (mode 0444), and the executable startup script. Map them under `/opt/score-counter/bin` and `/opt/score-counter/etc`. Generate the QNX-specific config and manifests in Bazel actions. Use an allocated stable service ID for the image and derive credentials from the Chapter 3 inventory. Use a valid QNX binary directory and working directory, and set each component's `sandbox.security_policy` field to its declared security type. [Reference image rule and payload](../../deploy/qnx/BUILD.bazel) · [Build-time manifest generator](../../deploy/lifecycle/generate_deployment_manifests.py)

Create `deploy/qnx/x86_64/init.build` from the Communication `init_build` input. Retain the BSP boot definitions, runtime libraries and QNX6 RAM storage setup for LoLa discovery and writable logs. Insert a call to `/opt/score-counter/bin/startup.sh` after storage is writable. Use the [demo init adaptation](../../deploy/qnx/x86_64/adapt_init.py) and [startup script](../../deploy/qnx/common/startup.sh) to identify where that call belongs. Omit development networking initially. Create an `x86_64/counter.build` fragment for the writable runtime link, policy utilities and shell commands actually required by your script. A starting image target uses these local filenames:

```starlark
load("@score_rules_imagefs//rules/qnx:ifs.bzl", "qnx_ifs")

qnx_ifs(
    name = "image",
    srcs = [
        ":autonomous_payload",
        "@score_communication//quality/integration_testing/environments/qnx8_qemu:qnx_config",
    ],
    out = "counter_x86_64.ifs",
    build_file = "x86_64/init.build",
    extra_build_files = ["x86_64/counter.build"],
    target_compatible_with = ["@platforms//cpu:x86_64", "@platforms//os:qnx"],
    visibility = ["//tests/qnx:__pkg__"],
)
```

## Compile security policy and start in order

Create `deploy/qnx/security/types.txt` for platform types, the Launch Manager, each counter application and the development diagnostics domain. Keep policy grants in files under `processes/`. Reuse the pinned platform and LoLa requirements when the services and filesystem layout are the same. Generate application role mappings from your identity inventory. Review permissions for the counter's actual publisher, consumer and control channels, the directories and shared memory they use, and allowed credential transitions. Keep diagnostic operations outside application domains. The [reviewed policy and compiler action](../../deploy/qnx/security/) and [LoLa authorization notes](../security.md) show how these layers fit.

Use the SDK's host `secpolcompile` in a Bazel action, package `/proc/boot/secpol.bin`, and activate with `secpolpush` before using `on -T counter_launch_manager_t` to start Launch Manager. Fail startup if policy activation or the runtime storage check fails. Write the active policy ID, manager PID and logs to serial or bounded runtime files. Keep policy collection an explicit diagnostic image with selectively relaxed platform types. Review collected operations before granting them, then rerun the applicable lifecycle under the immutable policy. [Policy development workflow](../security.md#policy-development-for-hardware-and-services)

## Build and inspect boot

```sh
distdir=/absolute/path/to/qnx-distdir
bazel build --lockfile_mode=update --distdir="$distdir" --config=qnx-x86_64 //deploy/qnx:image
sha256sum bazel-bin/deploy/qnx/counter_x86_64.ifs
qemu-system-x86_64 -accel kvm -machine pc -cpu Cascadelake-Server-v5 \
  -smp 2,maxcpus=2,cores=2 -m 1G -nographic -serial mon:stdio \
  -nic none -kernel bazel-bin/deploy/qnx/counter_x86_64.ifs
```

On serial, look for storage and policy initialization, the Launch Manager PID, each role's readiness and advancing counter records. Confirm startup also works with the consumer waiting for a publisher. If there is a boot problem, inspect the packed files with the SDK's `dumpifs`, then find the earliest missing startup marker. For a toolchain failure, check the archive basename/digest, execution-host license and selected target CPU. For a policy failure, compare the actual type and credentials with the startup script and generated configuration. Check `/dev/kvm` access from the execution environment if QEMU fails. You may explicitly use `-accel tcg` for local boot debugging. Use KVM for hosted and timing-sensitive checks and record which accelerator ran.

> **Codex task:** Audit the built IFS before boot. Capture serial from reset and show that the immutable policy activates before Launch Manager and that the counter advances with networking off.

The autonomous vision IFS has demonstrated this path. The counter IFS is an adaptation that still needs a licensed build and boot. Continue with [automated validation](05-automated-validation.md).
