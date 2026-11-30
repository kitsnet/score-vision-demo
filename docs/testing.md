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

```sh
bazel test --lockfile_mode=error --config=itf-linux --test_output=errors //tests/linux:restart
```

Reuse the generated role manifests when restarting a process within one session. Each independent test draws a fresh pair of service IDs to reduce collisions with retained LoLa state. For orderly teardown, stop the viewer first, then the estimator, then the camera. This lets consumers release subscriptions before each provider stops offering its service.

## QNX 8 with LoLa in QEMU

Use an x86_64 Linux host with `qemu-system-x86_64`, `unshare`, `ip`, `ping`, and user and network namespaces enabled. Set up a QNX license at `/opt/score_qnx/license/licenses` and configure the credential helper for QNX SDP 8.0.4. [S-CORE toolchain setup](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.0.5/docs/qnx_integration.md)

```sh
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --test_output=errors \
  --credential_helper='*.qnx.com=/absolute/path/to/qnx_credential_helper.py' \
  //tests/qnx:restart
```

If you already downloaded `installation_qnx_804_260520.tar.xz` from QNX, use `--distdir=/directory/containing/the/archive` in place of the credential-helper flag. Bazel verifies the archive using the upstream checksum. [SDK package pin](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/v1.0.5/packages/version_matrix.bzl)

ITF boots the guest and manages commands over SSH. The test packages the three applications into the communication module’s QNX image and runs QEMU in a loopback-only network namespace. A small patch exposes the upstream image rules to this repository and adjusts SSH for software emulation. Recheck those changes when updating the communication pin. [Image and test rules](../tests/qnx/BUILD.bazel) · [Local patch to the upstream image](../tests/qnx/communication_qemu_environment.patch)

## Linux development build with CMake

A C++17 compiler, CMake and Python 3 are sufficient for the snapshot transport. CTest runs a matcher unit test and the three-process restart scenario.

```sh
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build -j
ctest --test-dir build --output-on-failure
```

To run these binaries by hand, create a fresh private directory with `mktemp -d`. Pass its path to each executable in `build/` as the first argument. Give the viewer a second argument for the output PPM. Use one publisher per service in that directory.

## Formatting

The project uses the S-CORE format targets for C++, Starlark and Python. The root `.clang-format` mirrors the pinned communication module’s style so editors and Bazel can both discover it.

```sh
bazel run //:format.fix
bazel test //:format.check
```
