# Linux and early integration runs

[Verification status](../status.md)

The Ubuntu 24.04 probes used genuine LoLa and Lifecycle 0.11.0. The dated tables retain the original Linux and QNX comparisons, including Lifecycle 0.10.1 and the retired file transport. For the current setup, use the [Linux quick start](../quickstart/linux.md).

## Host OpenSOVD client on Linux

On 30 December 2026 an unprivileged x86_64 run at `7e198f6` used the [loopback gateway](../quickstart/linux.md#watch-through-host-loopback), five standalone LoLa processes, synthetic frames and dummy inference. The Bazel-built host client reported live camera sequence 8 and pose source 6. After estimator SIGTERM it reported camera sequence 37 with no fresh pose. Relaunching the estimator restored both readings at camera sequence 42 and pose source 40. The JSON check confirmed the replacement estimator epoch. The camera epoch stayed fixed throughout.

The separate Unix socket test passed all four standalone SIGKILL and relaunch cycles. The final portable suite passed 25 of 25 checks uncached, including the host client, Pi observer, launcher dependencies and formatting.

## Linux recovery on 24 December 2026

With the application code at `96cf18c`, all 19 [portable checks](../testing.md#middleware-independent-unit-tests) passed with test caching disabled. The host applications and Logging client built with the locked dependencies.

The unprivileged [standalone restart test](../quickstart/linux.md) passed natively and in a separate ITF container. Video continued through estimator loss and overlays returned after relaunch. The [managed ITF scenarios](../testing.md#lifecycle-and-lola) passed separately with the HUD enabled, covering crash recovery, initialization failure and Alive Supervision. Both suites used synthetic frames, dummy inference and genuine LoLa shared memory.

## Portable regression checks

The [manifest refactor](https://github.com/kitsnet/score-vision-demo/pull/41) preserved all six managed manifests byte for byte against `e24059a` with fixed IDs, controlled random draws and simulated occupied Linux IDs. All three standalone manifests matched in both fixed and randomized modes. [Manifest tests](../../deploy/lifecycle/manifest_test.py) · [Service ID allocation](lola-isolation.md)

The [viewer tests](../../apps/pose_viewer/viewer_test.cpp) showed that exact mode redrew a frame on pose arrival, estimator replacement and expiry. Live mode waited for new video. Both modes cleared output once per camera outage and retained copies of input samples. At the [GoogleTest migration](https://github.com/kitsnet/score-vision-demo/pull/43), all seven C++ test binaries passed in default and optimized builds. With `NDEBUG` defined, deliberately incorrect HUD and recovery duration expectations failed as intended.

The [Hailo supervisor tests](../../deploy/qnx/rpi5/hailo_supervisor_test.cpp) used substitute processes on Linux. Worker replacement retained the driver with a full diagnostic pipe and again with no reader. The [rotation test](../../deploy/qnx/common/bounded_log_test.py) verified independent log rotation. The [concurrent UART and recovery check](../experiments/hailo-qnx.md#worker-recovery-during-a-long-uart-read) ran separately on the Pi.

## Explicit application errors

On 23 December 2026 the [portable suite](../testing.md#middleware-independent-unit-tests) passed all 18 checks during the [error handling change](https://github.com/kitsnet/score-vision-demo/pull/58). In a child process, an invalid clock ID reached the termination handler with no active exception. The viewer returned the setting name for invalid inputs. A failed PPM rename left the destination intact and removed the temporary file.

An unprivileged Linux check exercised 13 startup and usage errors across the four applications. Invalid NV12 dimensions, a missing recording, a zero Alive interval, bad viewer settings or output, unavailable Screen, malformed or out-of-range MoveNet settings, a missing TensorFlow Lite library or symbol, a short recovery delay and an unknown Run Target all returned 1 without a readiness record. Extra estimator arguments returned 2.

The [Chapter 2 sources](../tutorials/02-communication.md) built as temporary Bazel packages against the demo's module pins. With genuine LoLa shared memory, consumer PID 58377 logged one subscription and sequences 1 and 2 in epoch 2767333503363. After publisher SIGKILL and relaunch, the same consumer received sequences 1 and 2 in epoch 2767639519560.

An exploratory host build with `-fno-exceptions` on application sources failed in the pinned Baselibs `score/private/thread/pthread_attr.hpp`. The header is included through LoLa and throws `std::system_error`. The normal build retains compiler exception support. The [application policy](../architecture.md#handling-failures) covers project code and leaves the behavior of libraries and toolchains unchanged.

## State Manager recovery policy

On 17 December 2026 the [managed Docker test](../testing.md#lifecycle-and-lola) ran at `231e2c1` with the viewer HUD enabled over genuine LoLa. The test compared the displayed request count with the State Manager’s request log. Two estimator SIGKILLs produced unexpected-exit history. In a separate deployment, SIGSTOP and three loop stalls produced Alive Supervision history. The viewer reported recovery wait during raw video and retained the cause, duration and request count after FullVision returned. Surviving consumers kept their subscriptions. A fifth supervision fault and a separate initialization-failure deployment each left raw video advancing beyond the retry delay after four requests.

## Linux managed startup in PR #12

The hosted Linux job passed managed crash recovery and the intentional estimator initialization failure. Its supervision invocation failed during initial FullVision readiness. The job output retained restart and shutdown records. The original initialization diagnostics and service IDs were lost with the temporary deployment. [Failed job](https://github.com/kitsnet/score-vision-demo/actions/runs/47209205270/job/144621736231)

The same two commands passed on `main` at `374a691` and the prospective merge commit `b549194` in Ubuntu 24.04 containers over genuine LoLa. Supervision also passed independently from a fresh container on each revision. Successful shutdown could leave LoLa discovery directories, provider-owned usage markers and shared-memory objects after all managed processes exited.

An ordinary invocation left a Pose usage marker owned by UID 21002. Forcing the following supervision run to use its ID for Camera reproduced the hosted symptom. Camera, running as UID 21001, opened the marker during `OfferService` and got `EPERM` from `chmod`. The console reported `could not offer Vision/Camera` and the process exited before constructing its Alive client or reporting readiness. Staging the same retained-marker layout reproduced the failure on both baseline revisions. The hosted job's missing initialization records leave its exact error unverified.

With the Linux ID check, the managed command pair passed with the retained marker still present under its original UID and mode. The runs checked multicast DLTv1, the intentional estimator initialization failure, estimator suspension and loop stalls, bounded recovery and zero-exit shutdown. Running the failure with the updated diagnostics kept the first camera error in the console output and saved the complete log.

## Launch Manager fallback activation failure

A separate Ubuntu 24.04 probe removed the Camera service instance from its role manifest. Lifecycle 0.11.0 started Camera 37 times and activated fallback 36 times in five seconds, with zero Vision State Manager recovery requests. Launch Manager passed the strict SIGTERM shutdown checks. Camera is required by FullVision and RawVision. Failed fallback activation returns the upstream graph to its undefined state, where Launch Manager requests fallback again. The Vision State Manager budget applies to its own FullVision requests after successful fallback. Upstream is tracking the terminal behavior of a failed fallback activation. [Pinned Launch Manager](https://github.com/eclipse-score/lifecycle/blob/v0.11.0/score/launch_manager/src/daemon/src/process_group_manager/process_group_manager.cpp#L429-L448) · [Upstream Lifecycle PR #1139](https://github.com/eclipse-score/lifecycle/pull/1139)

## Bazel-only cleanup · 1 December 2026

The remaining tables describe the original integration milestones. For subsequent runs with Lifecycle 0.11.0, see [SDP 8.0.5 verification](qnx-x86_64.md#qnx-sdp-805-migration) and [Logging verification](logging.md#earlier-linux-and-qnx-runs).

The viewer matcher unit test now runs under Bazel without middleware. All multiprocess integration tests use typed `mw::com` over LoLa. The standalone restart test is available both as a Bazel target and as a direct Python command. [Test guide](../testing.md)

| Environment | Transport | Verification after cleanup |
| --- | --- | --- |
| Native Linux x86_64 under WSL2 | None | Matcher unit test and C++, Python and Starlark formatting checks passed. |
| Native Linux x86_64 under WSL2 | Typed mw::com over LoLa | Built all three vision apps, Launch Manager, the State Manager and the Linux bundle. Both standalone SIGKILL entry points passed. The README shell launch and estimator relaunch passed. MoveNet replay matched two-person poses and recovered through swaps in both directions. |
| Linux x86_64 Docker / ITF | Typed mw::com over LoLa | Standalone restart and managed lifecycle passed, including explicit Run Target transitions, bounded recovery after estimator initialization failure, and shutdown. |
| QNX 8 x86_64 QEMU / ITF with KVM | Typed mw::com over LoLa | Standalone restart, managed recovery, explicit Run Target transitions, bounded estimator initialization failure, and shutdown passed. MoveNet replay matched a two-person pose to the published video. |
| QNX 8 x86_64 QEMU / ITF with TCG | Typed mw::com over LoLa | Standalone restart, managed recovery, explicit Run Target transitions, bounded estimator initialization failure, and shutdown passed. |
| QNX 8 AArch64 | Typed mw::com over LoLa | Cross-built all three vision apps, the State Manager, Launch Manager, and the compiled deployment config with QNX SDP 8.0.4. Runtime verification was still open at this milestone. |

The Linux lifecycle bundle unpacked and prepared its manifests on the native host. Starting Launch Manager with the deployed credentials requires sudo, which requires a password on this host. The managed Linux launch ran in Docker.

## Managed lifecycle verification · 1 December 2026

This build pinned S-CORE Lifecycle 0.10.1, the release closest to the reference integration baseline that introduced this repository’s communication pin. It retained the communication commit, baselibs 0.2.19, Bazel C++ toolchains 1.0.5 and ITF 0.7.0. The local patches make console logging work with C++17 and give the QNX readiness handshake more time under emulation. [Current dependency pins](../../MODULE.bazel) · [Earlier reference baseline](https://github.com/eclipse-score/reference_integration/blob/379151e17062/known_good.json) · [Registry entry](https://github.com/eclipse-score/bazel_registry/tree/main/modules/score_lifecycle/0.10.1)

| Environment | Transport | Verification |
| --- | --- | --- |
| Native Linux x86_64 under WSL2 | Typed mw::com over LoLa | Lifecycle recovery, explicit Run Target transitions, bounded estimator initialization failure and graceful shutdown passed. Standalone LoLa SIGKILL tests passed. |
| Linux x86_64 Docker / ITF | Typed mw::com over LoLa | Lifecycle and standalone LoLa restart tests passed. |
| QNX 8 x86_64 QEMU / ITF | Typed mw::com over LoLa | KVM and TCG passed FullVision, repeated estimator recovery, explicit transitions, camera and viewer recovery, bounded estimator initialization failure, and clean shutdown. The standalone LoLa restart test passed under both accelerators. |
| QNX 8 AArch64 | Typed mw::com over LoLa | Cross-built Launch Manager, the State Manager, all three applications and the compiled deployment config with QNX SDP 8.0.4. Recompiled the final State Manager source with the AArch64 toolchain after adding its discovery retry. AArch64 runtime verification was still open at this milestone. |
| Linux x86_64 CMake (removed) | File snapshots | Development restart and matcher tests passed. |

Across estimator recovery, the camera and viewer retained their PIDs, the camera retained its epoch, and the viewer kept one Camera and one Pose subscription. The replacement estimator reported readiness with a new PID and produced poses with a new estimator epoch. The test matched recovered overlays against publisher records and checked pixels in the rendered PPM. Camera or viewer recovery preserved the other video process and relaunched the estimator when FullVision resumed. A native Linux check also killed the camera during an explicit RawVision activation. The viewer received a new camera epoch on its original subscription and the estimator stayed stopped.

| Estimator SIGKILL to observation | Detection | Replacement startup | Readiness | Matching overlay |
| --- | --- | --- | --- | --- |
| Native Linux | 51–53 ms | 3.06 s | 3.06 s | 3.21–3.29 s |
| Linux Docker / ITF | 51–52 ms | 3.04–3.07 s | 3.04–3.07 s | 3.17–3.19 s |
| QNX 8 QEMU / KVM | 85–122 ms | 15.05–15.12 s | 15.05–15.12 s | 15.12–15.18 s |
| QNX 8 QEMU / TCG | 530–637 ms | 2.45–2.47 s | 3.11–3.41 s | 4.30–4.73 s |

These are test-observed times from SIGKILL submission. The QNX measurements include SSH overhead. The recovery delay was 15 guest seconds in that QNX test image, and the guest clock advanced faster under TCG. The repository’s C++, Python and Starlark formatting checks passed. [Test guide](../testing.md#lifecycle-and-lola)

## Directory refactor verification · 1 December 2026

| Environment | Transport | Check rerun after the move |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | Built the three app packages with the checked-in lockfile. Passed the SIGKILL restart scenario and the README launch and estimator relaunch. |
| Linux x86_64 in Docker | Bazel, typed mw::com over LoLa | Passed the ITF restart scenario using the new runfiles paths. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | Cross-built all three apps and the guest image with SDP 8.0.4. The ITF restart scenario passed with KVM in 14.8 seconds and with TCG in 48.9 seconds. |
| Linux x86_64 host | CMake and file snapshots (removed) | Passed the development restart scenario and matcher unit test. |

MoveNet replay produced matching two-person overlays on native Linux and in the QNX KVM guest with LoLa. The same replay passed in the now-removed file snapshot build. On Linux, the same camera and viewer processes recovered through MoveNet-to-dummy and dummy-to-MoveNet estimator swaps. The standalone backend also cross-compiled for QNX AArch64. The S-CORE format checks passed for C++, Python, and Starlark. [Test guide](../testing.md)

## Earlier integration verification · 30 November 2026

| Environment | Transport | Check |
| --- | --- | --- |
| Linux x86_64 host | Bazel, typed mw::com over LoLa | Built all three applications with Bazel 8.8.2 and the checked-in module lockfile. Ran the three-process restart scenario with local IPC enabled. |
| Linux x86_64 in Docker | Bazel, typed mw::com over LoLa | Ran the same restart scenario inside ITF’s disposable container. |
| QNX 8 x86_64 in QEMU | Bazel, typed mw::com over LoLa | Cross-built the applications and guest image using SDP 8.0.4. Passed the same restart scenario under software emulation with `itf-qnx-x86_64` and a cached SDK. Bazel picked up the credential helper from the config. |
| Linux x86_64 host | CMake and file snapshots (removed) | Passed the development restart scenario and matcher unit test. |

The manual Linux launch also produced the image shown in the README. The S-CORE C++, Python and Starlark format checks passed. See the [test guide](../testing.md) for the commands and the observations each restart test checks.

### QNX restart-test timing

The 53.3-second Bazel test run took 5.8 host seconds from QEMU launch to starting the guest SSH daemon, then 6.1 seconds to finish the SSH and SFTP readiness checks. The scenario and its cleanup took 39.6 seconds.

A separate instrumented ITF run used the same Bazel-built image and restart scenario. Of 38.8 host seconds in the scenario, six remote process launches took 15.6 seconds, 11 SSH commands took 10.4 seconds, and 72 SFTP reads took 6.4 seconds. Both runs used TCG after QEMU received `Permission denied` for KVM. The measurements cover the dummy-estimator LoLa restart test.

After the account was added to the `kvm` group, the existing Bazel server still had its original group list. The same Bazel test passed in 15.0 seconds with KVM when launched in a fresh Bazel process under `sg kvm`.
