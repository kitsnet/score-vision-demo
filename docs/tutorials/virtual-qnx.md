# Run and debug S-CORE on virtual QNX

Use the Linux pipeline from the [first tutorial](first-score-application.md) as a reference. Here the same roles start autonomously inside a QNX 8 x86_64 guest, with an immutable security policy and generated manifests already in the image filesystem (IFS).

## Build and boot on serial

Use an x86_64 Linux host with QEMU and a licensed QNX SDP 8.0.5 installation. Set up the license and stage the locked SDK archive in a local Bazel distribution directory using the [QNX test prerequisites](../testing.md#qnx-8-with-lola-in-qemu) and [SDK provisioning guide](../qnx-sdp.md). Run from the repository root and substitute your distribution directory.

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

Continue with [physical Raspberry Pi 5 integration](raspberry-pi-5.md) or [hosted QNX validation](qnx-ci.md).
