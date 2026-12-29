# Boot and test score-vision-demo in QEMU

Use the Linux pipeline from the [Linux quick start](linux.md) as a reference. Here the same roles start autonomously inside a QNX 8 x86_64 guest, with an immutable security policy and generated manifests already in the image filesystem (IFS).

## Prepare a clean Linux host

Use an x86_64 Linux host with Bazelisk available as `bazel`, Python 3 and `qemu-system-x86_64`. The default boot uses KVM. The automated tests also need Linux namespace and networking tools. [QNX test prerequisites](../testing.md#qnx-8-with-lola-in-qemu)

1. Obtain your own myQNX account, entitlement to the QNX SDP 8.0.5 packages and a license for your use. For authenticated downloads, prefer a `qnx.com` entry in `~/.netrc` with mode `0600`. The demo's QNX Bazel configuration already registers the helper for protected QNX downloads. [Account and download setup](../qnx-sdp.md#prerequisites-on-a-clean-linux-host)
2. Activate the license through QNX Software Center. Make the resulting compiler license available to Bazel at `/opt/score_qnx/license/licenses`. [Activation and toolchain license](../qnx-sdp.md#prerequisites-on-a-clean-linux-host)
3. Reconstruct the pinned SDK from the QNX packages or obtain an entitled copy matching the locked digest. Stage it in a local Bazel distribution directory. You can complete this setup without access to the demo's private GHCR package. [SDK reconstruction](../qnx-sdp.md#recreate-the-local-sdk-archive) · [Archive staging](../qnx-sdp.md#stage-and-publish)

## Build and boot on serial

Run from the repository root and substitute the directory containing the staged archive.

```sh
bazel build --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=qnx-x86_64 //deploy/qnx:image
./deploy/qnx/run_qemu.sh bazel-bin/deploy/qnx/vision_deployment_x86_64.ifs
```

The launcher uses KVM and opens serial with networking disabled. Watch for immutable policy activation, Launch Manager startup, role readiness and FullVision with synthetic frames. Use the [guest inspection commands](../deployment.md#inspect-and-control-the-guest) to read the Lifecycle log, retrieve a PPM image, switch Run Targets and shut down. Use the guide's isolated development SSH mode when you need host-side file access.

For an unaccelerated local boot, pass `--tcg` after the IFS path. Use this for boot and serial inspection. For timing and supervision acceptance, use KVM. If KVM fails, check `/dev/kvm` access and refresh the shell and Bazel server after a group change. [KVM preflight and local TCG configuration](../testing.md#qnx-8-with-lola-in-qemu)

## Attach an automated observer

With the test prerequisites installed, run the two autonomous scenarios from the repository root.

```sh
bazel test --lockfile_mode=error --distdir=/path/to/qnx-distdir \
  --config=itf-qnx-x86_64 --local_test_jobs=1 --nocache_test_results \
  //tests/qnx:deployment //tests/qnx:supervision
```

ITF (the S-CORE Integration Test Framework) boots a fresh guest for each target, observes readiness and injects faults from outside the application. The deployment case covers process exits and authorization. The supervision case verifies native Alive expiry, manager-initiated termination and recovery. Triage failures against the serial startup records first, then compare the running identities, LoLa observations and Lifecycle events. [Autonomous test assertions](../testing.md#autonomous-boot)

The optional [OpenSOVD tests](../testing.md#sovd-build-verification) read Camera and Pose metadata through a Unix socket during provider restarts. Choose the standalone guest for direct process launches or the autonomous guest to check service permissions and Lifecycle recovery.

Continue with [physical Raspberry Pi 5 integration](raspberry-pi-5.md) or [hosted QNX validation](qnx-ci.md).
