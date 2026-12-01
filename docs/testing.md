# Running the tests

Run commands from the repository root.

## Matcher unit test

The viewer's matcher test covers video frame validation, frame matching, freshness and epoch changes with synthetic frames and poses. It runs without middleware, Launch Manager, QEMU or model files.

```sh
bazel test --lockfile_mode=error //apps/pose_viewer:matcher_test
```

## Standalone LoLa recovery

The [restart scenario](../tests/restart.py) starts both consumers before the camera. It waits for a synchronized overlay and checks the PPM header, then exercises three interruptions.

| Process killed with SIGKILL | What the test observes |
| --- | --- |
| Estimator | The viewer continues with raw video. After relaunch, poses arrive with a new estimator epoch. |
| Camera | The viewer removes the stale image. After relaunch, both consumers receive the new camera epoch. |
| Viewer | The new viewer subscribes to both running services and produces an overlay. |

At each stage the scenario checks the surviving PIDs. It checks the initial and recovered overlay identities against both publishers’ logs.

## Lifecycle and LoLa

The lifecycle test starts Launch Manager and uses the deployed State Manager for all automatic recovery. It verifies acknowledged readiness, two estimator SIGKILLs, moving raw output during estimator loss, explicit RawVision and FullVision transitions, camera and viewer SIGKILLs, and shutdown. It checks the replacement PIDs and epochs against published events, checks for green overlay pixels in the PPM, and counts the surviving LoLa subscriptions. A second deployment omits the Pose service from the estimator manifest and verifies that the retry budget leaves the system rendering raw video.

On native Linux, build the bundle and run the test from the repository root with Python 3.12. The test extracts fresh deployments under the system temporary directory. Launch Manager applies the shared credentials defined in the deployment.

```sh
bazel build --lockfile_mode=error --config=host //deploy/lifecycle:bundle
sudo python3 -m tests.lifecycle --bundle bazel-bin/deploy/lifecycle/vision_lifecycle.tar
```

For ITF, use either a local Docker daemon or the QNX setup below. The QNX lifecycle test uses a separate guest image target and stages its own manifests for each run.

```sh
bazel test --lockfile_mode=error --config=itf-linux --test_output=all //tests/linux:lifecycle
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --local_test_jobs=1 \
  //tests/qnx:lifecycle //tests/qnx:lifecycle_init_failure
```

The timing output measures from the test’s SIGKILL submission to observation of the Launch Manager detection, replacement startup, readiness and the first matching overlay. It includes the log polling interval and, on QNX, the SSH transport. The test uses timeouts for completion and checks the rendered result rather than enforcing a latency target.

## Linux with LoLa

Run the standalone restart test on native Linux in an environment that permits local IPC and shared memory.

```sh
bazel test --lockfile_mode=error --config=host --test_output=errors //tests:native_restart
```

For interactive debugging, build the three binaries and use the Python command in the [quick start](../README.md#check-crash-recovery). The S-CORE Integration Test Framework (ITF) runs the same scenario in a disposable Docker container and requires access to a local Docker daemon.

Bazel places the executables at `bazel-bin/apps/<role>/<role>`, including builds requested through the root compatibility aliases. Pass `--bazel-bin bazel-bin` to the direct runner. ITF uploads the application runfiles into a single executable directory in the Docker container.

```sh
bazel test --lockfile_mode=error --config=itf-linux --test_output=errors //tests/linux:restart
```

Reuse the generated role manifests when restarting a process within one session. Each independent test draws a fresh pair of service IDs to reduce collisions with retained LoLa state. For orderly teardown, stop the viewer first, then the estimator, then the camera. This lets consumers release subscriptions before each provider stops offering its service.

## QNX 8 with LoLa in QEMU

Use an x86_64 Linux host with Python 3, `qemu-system-x86_64`, `unshare`, `ip`, `ping`, and user and network namespaces enabled.

1. Get a myQNX account with an assigned QNX 8 license. QNX Everywhere offers licenses for eligible personal non-commercial use. [QNX Everywhere](https://www.qnx.com/products/everywhere/)
2. Install QNX SDP 8 through QNX Software Center. Copy the license files from `~/.qnx/license/licenses/` into `/opt/score_qnx/license/licenses/` and make them readable by the build user. [S-CORE toolchain setup](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.0.5/docs/qnx_integration.md#licensing)
3. Add this entry to your `~/.netrc` with your own myQNX credentials and run `chmod 600 ~/.netrc`. The QNX Bazel config invokes the credential helper from S-CORE communication automatically. The helper also accepts `SCORE_QNX_USER` and `SCORE_QNX_PASSWORD`. [Credential helper](../third_party/qnx_credential_helper.py)

   ```netrc
   machine qnx.com
     login YOUR_MYQNX_EMAIL
     password YOUR_MYQNX_PASSWORD
   ```

```sh
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 //tests/qnx:restart
```

If you already downloaded `installation_qnx_804_260520.tar.xz` from QNX, add `--distdir=/directory/containing/the/archive` to use the local copy. Bazel verifies the archive using the upstream checksum. The compiler still needs the QNX license. [SDK package pin](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.0.5/packages/version_matrix.bzl)

If QNX returns an HTML page with HTTP 200, Bazel can report a checksum mismatch. Check your credentials and open the SDK download while signed in to myQNX to accept the Download Center Usage Policy if prompted. [Locked SDK checksum](../MODULE.bazel.lock#L1998)

ITF boots the guest and manages commands over SSH. The test packages the three applications into `/opt/score-vision/bin` in the communication module’s QNX image and runs QEMU in a loopback-only network namespace. A small patch exposes the upstream image rules to this repository and adjusts SSH for software emulation. Recheck those changes when updating the communication pin. [Image and test rules](../tests/qnx/BUILD.bazel) · [Local patch to the upstream image](../tests/qnx/communication_qemu_environment.patch)

The QNX ITF config displays the test output on a pass so you can see QEMU fallback in the warning summary. If you see `failed to initialize kvm: Permission denied` after being added to the `kvm` group, start a fresh login session and check that `id -nG` lists `kvm`. Run `bazel shutdown` from the repository root to retire any server started before the group change. Then rerun with `--nocache_test_results` to see the new runtime. [Bazel client and server](https://bazel.build/run/client-server) · [Verified timing](status.md#qnx-restart-test-timing)

To cross-build the lifecycle deployment payload for QNX 8 AArch64, use the same SDK setup with the AArch64 toolchain config.

```sh
bazel build --lockfile_mode=error --config=qnx-aarch64 //deploy/lifecycle:qnx_binaries //deploy/lifecycle:qnx_config
```

## Linux CI

The GitHub-hosted Ubuntu job runs the matcher, Python and Starlark checks, builds the lifecycle bundle, and runs standalone LoLa and managed lifecycle scenarios on the host. The managed step uses the runner's passwordless sudo to apply process credentials. The C++ format check runs through the full formatting target below, whose LLVM toolchain takes about 11 GiB of disk space after extraction. Docker and QNX ITF tests have separate targets with the environment requirements above. Linux CI needs no QNX SDK or license.

## Formatting

The repository-wide S-CORE format targets cover C++, Starlark and Python across all packages. The root `.clang-format` mirrors the pinned communication module’s style so editors and Bazel can both discover it.

```sh
bazel run --lockfile_mode=error //:format.fix
bazel test --lockfile_mode=error //:format.check
```
