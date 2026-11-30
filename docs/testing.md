# Running the tests

Run commands from the repository root. The [restart scenario](../tests/restart.py) starts both consumers before the camera. It waits for a synchronized overlay and checks the PPM header, then exercises three interruptions.

| Process killed with SIGKILL | What the test observes |
| --- | --- |
| Estimator | The viewer continues with raw video. After relaunch, poses arrive with a new estimator epoch. |
| Camera | The viewer removes the stale image. After relaunch, both consumers receive the new camera epoch. |
| Viewer | The new viewer subscribes to both running services and produces an overlay. |

At each stage the scenario checks the surviving PIDs. It checks the initial and recovered overlay identities against both publishers’ logs.

## Linux with LoLa

For a direct run, build the three binaries and use the restart command in the [quick start](../README.md#check-crash-recovery). Keep the binaries in the same Linux IPC environment. For repeated crash tests, the S-CORE Integration Test Framework (ITF) can run the same scenario in a disposable Docker container. This target requires a local Docker daemon.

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

## Linux development build with CMake

A C++17 compiler, CMake and Python 3 are sufficient for the snapshot transport. CTest runs a matcher unit test and the three-process restart scenario.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
ctest --test-dir build --output-on-failure
```

To run these binaries by hand, create a fresh private directory with `mktemp -d`. Pass its path to each executable in `build/` as the first argument. Give the viewer a second argument for the output PPM. Use one publisher per service in that directory.

## Formatting

The repository-wide S-CORE format targets cover C++, Starlark and Python across all packages. The root `.clang-format` mirrors the pinned communication module’s style so editors and Bazel can both discover it.

```sh
bazel run //:format.fix
bazel test //:format.check
```
