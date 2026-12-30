# Running the tests

Run commands from the repository root.

## Verification strategy

| Verification | Environment | Requirement |
| --- | --- | --- |
| Unit tests and formatting | Hosted Linux | Mandatory for ordinary PRs |
| Linux LoLa and Lifecycle integration | Hosted Linux | Mandatory for ordinary PRs |
| Autonomous QNX image and runtime integration | Hosted x86_64 KVM | Mandatory for ordinary PRs |
| AArch64 deployment cross-build | Hosted Linux | On demand |
| Synthetic Raspberry Pi 5 IFS assembly | Hosted Linux | On demand with the licensed PCI 3.0 package |
| MoveNet and Hailo IFS assembly | Local Linux | On demand with the multimedia bundle and matching PCI package |
| Raspberry Pi 5 runtime verification | Local physical hardware | Required for relevant release milestones |
| Automated physical hardware testing | Dedicated hardware runner | Deferred pending [board access and lifecycle controls](#extending-the-test-harness-to-a-physical-target) |

The x86_64 QEMU deployment remains the automated runtime reference for the common S-CORE integration. The [physical Pi 5 deployment](verification/pi5.md#managed-raspberry-pi-5-multimedia-pipeline) has demonstrated IMX708 capture, LoLa transport and live HDMI output through QNX Screen with MoveNet and [Hailo](status.md#hailo-on-raspberry-pi-5). Keep board verification local until a dedicated runner can identify the booted image, collect diagnostics, inject authorized faults and restore the board to a known state.

## Middleware-independent unit tests

Run the [portable Linux suite](../BUILD.bazel) to reproduce the PR checks for unit tests, Pi shell dependencies and [formatting](#formatting). Cache maintenance builds the same suite without running it. LoLa and Lifecycle integration run separately.

The [State Manager policy test](../apps/vision_state_manager/recovery_policy_test.cpp) supplies activations, target reads, request outcomes and timestamps directly. It checks operator changes during the delay, retry timing, the process-wide request limit and the cause and duration retained across repeated fallbacks.

The [viewer test](../apps/pose_viewer/viewer_test.cpp) checks PPM and Screen defaults, overrides and invalid settings. It verifies that a missing output directory fails the startup check and that a failed rename preserves the destination and removes the temporary file. It supplies timestamps and reuses source buffers to check sample ownership, redraws, camera loss and recovery in both modes. Exact mode can redraw the same frame when a pose arrives or expires. Live mode waits for the next camera frame.

The [clock death test](../libs/application/frame_time_test.cpp) supplies an invalid clock ID in a child process. The test termination handler checks that no exception is active. This distinguishes the explicit call to `std::terminate()` from an exception escaping a `noexcept` function.

The viewer's matcher test covers video frame validation, frame matching, freshness and epoch changes with synthetic frames and poses. It runs without middleware, Launch Manager, QEMU or model files.

The live presentation test advances the camera independently of irregular pose arrivals. It checks reuse of an older skeleton, zero-person results, expiry by source capture time, incompatible or out-of-order results, camera loss, and camera and estimator restarts.

The [YOLO tests](../apps/pose_estimator/yolo_pose_test.cpp) check NV12 conversion, padding, quantized joints, suppression across grids and the person limit. [Hailo statistics tests](../apps/pose_estimator/hailo_stats_test.cpp) count empty results and include outages in elapsed time. The [supervisor tests](../deploy/qnx/rpi5/hailo_supervisor_test.cpp) run substitute child processes on Linux to check restart decisions, teardown and behavior with blocked or disconnected log readers. These checks require no accelerator.

The [parser test](../tests/parser_test.py) checks complete console lines, DIAG filtering, frame identities and DLT datagrams without starting any processes or opening sockets.

The manifest test checks the actual build-time JSON outputs, service and application IDs, and the randomized mode used on shared hosts.

The Pi shell dependency test compares every repository script in the review with its recorded SHA-256 digest, including both policy activators. After a script changes, review its commands, builtins and sourced files before updating [the review](../deploy/qnx/rpi5/shell-dependencies.json). The licensed image build also checks the packed bytes, generated files and SDK inputs.

The [Pi image audit test](../deploy/qnx/rpi5/audit/image_audit_test.py) uses small file inventories to check policy mismatches, collector isolation, link resolution and the Hailo variants. The [licensed build](../deploy/qnx/rpi5/README.md#image-variants-and-checks) runs the full checks against each packed image.

```sh
bazel test --lockfile_mode=error --test_output=errors //:linux_portable_tests
```

The portable C++ targets use GoogleTest. Give each case a descriptive PascalCase name and focus it on one behavior. Use a `Test` suffix for plain suites and `Fixture` for shared setup. Use `ASSERT_*` before dereferencing a result and `EXPECT_*` for independent observations. Both stay active under `NDEBUG`. See the [S-CORE Communication testing guidelines](https://github.com/eclipse-score/communication/blob/main/score/mw/com/test/testing_guidelines.md) for examples.

To run just the exact-mode redraw case in an optimized build, pass its GoogleTest name to the viewer target.

```sh
bazel test --lockfile_mode=error -c opt --copt=-DNDEBUG --test_output=all \
    --test_arg=--gtest_filter=PresentationFixture.ExactRedrawsOnPoseArrivalReplacementAndExpiry \
    //apps/pose_viewer:viewer_test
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
bazel build --lockfile_mode=error --config=host --define=vision_logging=diagnostic //deploy/lifecycle:bundle
sudo python3 -m tests.lifecycle --bundle bazel-bin/deploy/lifecycle/vision_lifecycle.tar
```

Use `--recovery` or `--initialization-failure` to select one deployment. Without a selector the native command still runs both. Pass `--log-dir` to collect complete Launch Manager and application console logs for each scenario. On failure, the console excerpt includes the start of the log, application errors and the shutdown records. Linux CI uploads the complete logs as `linux-lifecycle-logs` when the managed job fails.

For ITF, use either a local Docker daemon or the QNX setup below. The Linux target runs three pytest cases in fresh containers. Leave `--keep-target` off. With `--nozip_undeclared_test_outputs`, the complete logs are under `bazel-testlogs/tests/linux/lifecycle/test.outputs/`. The QNX lifecycle test uses a separate guest image target and stages its own manifests for each run.

```sh
bazel test --lockfile_mode=error --config=itf-linux --define=vision_viewer_hud=1 --test_output=all //tests/linux:lifecycle
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --local_test_jobs=1 \
  //tests/qnx:lifecycle //tests/qnx:lifecycle_init_failure
```

The timing output measures from the test’s SIGKILL submission to observation of the Launch Manager detection, replacement startup, readiness and the first matching overlay. It includes the log polling interval and, on QNX, the SSH transport. The test uses timeouts for completion and checks the rendered result rather than enforcing a latency target.

## Linux with LoLa

Run the standalone restart test on native Linux in an environment that permits local IPC and shared memory.

```sh
bazel test --lockfile_mode=error --config=host --test_output=errors //tests:native_restart
```

For interactive debugging, build the three binaries and use the Python command in the [quick start](quickstart/linux.md#check-crash-recovery). The S-CORE Integration Test Framework (ITF) runs the same scenario in a disposable Docker container and requires access to a local Docker daemon.

Bazel places the executables at `bazel-bin/apps/<role>/<role>`, including builds requested through the root compatibility aliases. Pass `--bazel-bin bazel-bin` to the direct runner. ITF uploads the application runfiles into a single executable directory in the Docker container.

```sh
bazel test --lockfile_mode=error --config=itf-linux --test_output=errors //tests/linux:restart
```

Reuse the generated role manifests when restarting a process within one session. Native Linux runs draw a fresh pair of service IDs to reduce collisions with retained LoLa state. Standalone ITF tests use Camera 50001 and Pose 50002 in a fresh Docker container or QNX guest. Managed Docker tests also use Control 50003 and Status 50006. Discard the target before repeating a scenario. For orderly teardown, stop the viewer first, then the estimator, then the camera. This lets consumers release subscriptions before each provider stops offering its service. See [LoLa state between integration tests](verification/lola-isolation.md) for target lifetimes and fixed-ID reuse.

## QNX 8 with LoLa in QEMU

Use an x86_64 Linux host with Python 3, `qemu-system-x86_64`, `unshare`, `ip`, `ping`, and user and network namespaces enabled.

Follow the SDK prerequisites to set up your myQNX account and download access, activate and stage your compiler license, and independently reconstruct or obtain the locked QNX SDP 8.0.5 archive. Pass the staged archive directory as `--distdir`. [Clean-host SDK setup](qnx-sdp.md#prerequisites-on-a-clean-linux-host)

```sh
bazel test --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=itf-qnx-x86_64 //tests/qnx:restart
```

ITF boots the guest and manages commands over SSH. The test packages the three applications into `/opt/score-vision/bin` in the communication module’s QNX image and runs QEMU in a loopback-only network namespace. A small patch exposes the upstream image rules to this repository and adjusts SSH for software emulation. Recheck those changes when updating the communication pin. [Image and test rules](../tests/qnx/BUILD.bazel) · [Local patch to the upstream image](../tests/qnx/communication_qemu_environment.patch)

The ITF QNX configuration launches QEMU with KVM as its sole accelerator. The test wrapper checks QMP's `query-kvm` response inside the same user and network namespaces as the guest launch. A KVM initialization error or a reported TCG fallback fails the test. If the diagnostic reports a permission error, check access to `/dev/kvm` and refresh the shell's KVM group membership. Retire a Bazel server started before the group change. On WSL or Linux with existing group membership, `sg kvm` can start the probe and Bazel in that group.

```sh
tests/qnx/isolated_network.sh --check-kvm
bazel shutdown
sg kvm -c 'bazel test --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=itf-qnx-x86_64 --nocache_test_results //tests/qnx:restart'
```

For optional local software emulation, select `--config=itf-qnx-x86_64-tcg`. The SSH compatibility adjustments remain available. The managed deployment uses the accelerated timing with either accelerator and can experience false expiries under TCG. Hosted validation requires KVM.

### Autonomous boot

`//tests/qnx:deployment` runs autonomous crash recovery and authorization. `//tests/qnx:supervision` injects the five independent Alive faults. Each target boots a fresh guest from the same immutable-policy image. Supervision tests require Launch Manager's activation and expiry records for the configured roles, its termination record for the injected PID, and zero exit on shutdown. The estimator cases cover SIGSTOP and a stall before inference scoped to the estimator PID and epoch. The QNX observer checks the surviving LoLa subscriptions, frame epochs, replacement credentials and security types. Host monotonic timings measure observation delays, including SSH, file reads and polling. [Fault model and configuration](health-supervision.md)

The Linux managed CI check also runs the bounded stall scenario. To repeat it from a built Linux bundle, run the following command.

```sh
sudo python3 -m tests.lifecycle --bundle bazel-bin/deploy/lifecycle/vision_lifecycle.tar --supervision
```

Run the two autonomous QNX scenarios in separate guests with the [staged SDK](qnx-sdp.md#stage-and-publish).

```sh
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --local_test_jobs=1 \
  --distdir="$distdir" --nocache_test_results \
  //tests/qnx:deployment //tests/qnx:supervision
```

Both targets boot `//deploy/qnx:image`, the same enforced IFS as the direct launcher. Its Bazel rule packages Launch Manager, the four managed applications, generated role manifests, compiled Lifecycle configuration and immutable policy, plus startup and bounded logging support. ITF requires the kernel’s immutable policy ID and checks that policy activation and Launch Manager startup precede SSH. It confirms the four acknowledged components are children of the booted manager and checks FullVision against the actual Camera and Pose records and rendered PPM. The deployment target exercises SIGKILL recovery, verified types after each restart and diagnostic Run Target requests. Both targets require a zero Launch Manager exit status after SIGTERM. [Direct boot and guest paths](deployment.md)

ITF stages the authorization probe after boot. The probe checks its own Unix credentials and security type before each operation. It tests denial of namespace registration, connection to a live development channel, and transition to the development type. Attachment and connection have controls using the same Unix identity with the development type. The test repeats the secpol checks after recovery. It also checks the existing Unix write and signal restrictions, LoLa proxy authorization and Lifecycle Control. [Authorization model](security.md)

The observer checks matching log records before reading the PPM prefix and combines Unix credential and security-type inspection in one SSH command per PID. It retains full log snapshots for failure diagnostics. The bounded initialization-failure and Linux persistent-stall tests poll beyond the recovery delay read from the generated Launch Manager configuration, adding one second for evaluation and scheduling. They verify the attempt count and surviving processes while waiting for advancing raw output.

The QNX standalone test starts individual processes in the upstream-based image. The manual lifecycle tests stage randomized manifests and explicitly start Launch Manager with their legacy QNX fixture. Linux and the manually staged QNX deployment verify application-reported and OS credentials with the same distinct Unix identities.

## SOVD build verification

The portable suite includes `//apps/sovd_client:client_test` for the [host client](../apps/sovd_client/main.py). To check the HTTP path end to end, [boot the HTTP image](quickstart/virtual-qnx.md#watch-vision-from-the-host) and watch a FullVision → RawVision → FullVision transition from the host. Check that the camera stream continues, the pose expires and a replacement estimator reports fresh samples. The following automated scenarios exercise the private socket path separately.

The [shared standalone test](../tests/sovd.py) starts the gateway first, discovers the app over a private Unix socket, reads its schema and checks that PUT returns 405. After the diagnostics publisher and three vision processes start, it compares identifiers with genuine LoLa publisher records. It kills and relaunches the estimator, camera, diagnostics publisher and gateway separately. The gateway must expire cached samples during publisher loss and retain its PipelineStatus subscription through recovery. The replacement gateway uses a fresh socket directory. The viewer must continue after both diagnostic processes exit. Both platforms use synthetic frames and dummy inference.

Run the [Linux test](../tests/sovd_test.py) as an unprivileged user on x86_64 with local IPC and shared memory available. [Manual walkthrough](quickstart/linux.md#read-vision-diagnostics-over-a-local-socket)

```sh
bazel test --lockfile_mode=error --config=sovd-linux --nocache_test_results --test_output=errors //tests:sovd_test
```

For the [QNX test](../tests/qnx/test_sovd.py), complete the [SDK and KVM setup](#qnx-8-with-lola-in-qemu). The optional target boots its own standalone image in the same isolated network namespace as the restart test. ITF starts the five processes over SSH. The SDK's curl runs inside the guest and sends requests through the Unix socket. The gateway opens no TCP port.

```sh
bazel test --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=sovd-qnx-x86_64 \
  --nocache_test_results --test_output=errors //tests/qnx:sovd
```

For the [autonomous image](deployment.md#local-opensovd-on-qnx-x86_64), use the same SDK and KVM setup. ITF observes the booted processes and uses a test probe for denied operations. The test compares SOVD reads with the publishers' DIAG records before and after Launch Manager replaces a killed estimator and then a killed camera. It verifies both diagnostic PIDs and their subscriptions, checks [denied access to raw data and development channels](security.md#tested-access-under-immutable-qnx-policy), kills the diagnostics publisher and waits for both readings to expire. It stops the gateway with SIGTERM and requires further rendered overlays from the surviving processes.

```sh
bazel test --lockfile_mode=error --distdir=/path/to/qnx-distdir --config=sovd-qnx-x86_64 \
  --nocache_test_results --test_output=errors //tests/qnx:managed_sovd
```

For AArch64, build the [Pi 5 SOVD image](../deploy/qnx/rpi5/README.md#local-opensovd-image) on demand with `--config=sovd-qnx-aarch64`. The attended board trial checks live IMX708 and MoveNet samples through the [local socket](quickstart/pi5-lifecycle.md#check-local-opensovd) or [direct HTTP](quickstart/pi5-lifecycle.md#check-direct-http-from-the-host). Both modes use UART for independent verification.

Both QNX SOVD configurations select Ferrocene for the target and Linux build tools. Tests enable diagnostic console logging for per-frame comparisons. Cargo build scripts run in their crate directories. The `experimental_symlink_execroot` setting makes the SDK available there at the working-directory-relative path that the QNX compiler expects. The five required QNX checks keep their existing images and toolchains.

Each HTTP request opens a fresh connection. This catches a failure in Mio 1.2.0 on QNX where only the first connection completed. The [listener patch](../third_party/diagnostics/mio_unix_accept.patch) routes Unix socket accepts through Mio’s existing I/O wrapper. When `accept` returns `WouldBlock`, the wrapper restores the poll selector’s interest in incoming connections. [Core crate patch registration](../third_party/diagnostics/core_mio.patch)

The [publisher snapshot tests](../apps/vision_diagnostics/snapshot_test.cpp) and [gateway expiry tests](../apps/sovd_gateway/reading_test.cpp) run in the portable suite without middleware. A [Bazel patch](../third_party/diagnostics/core_libraries.patch) exposes the server libraries and schema dependencies from the existing Diagnostics module.

Separately, build the S-CORE OpenSOVD gateway and example client. The upstream tests exercise client requests, gateway authentication and application registration, including reads through the C++ diagnostic bridge.

```sh
bazel build --lockfile_mode=error --config=sovd-linux //tests/diagnostics
bazel test --lockfile_mode=error --config=sovd-linux --sandbox_default_allow_network=false \
  @score_diagnostics//score/examples/sovd-client:client_test \
  @score_diagnostics//score/opensovd-core:read_did_bridge_test \
  @score_diagnostics//score/opensovd-core:gateway_auth_test \
  @score_diagnostics//score/opensovd-core:application_registration_test_binary
```

The [build check](../tests/diagnostics/BUILD.bazel) consumes the public packaging targets. Diagnostics pins the OpenSOVD sources and crate lockfiles. As required by its [consumer instructions](https://github.com/eclipse-score/diagnostics/blob/v0.6.1/README.md#-toolchain-architecture), the root applies [two rules_rust patches](../third_party/rules_rust/) so Bazel can use those lockfiles and resolve their patch labels. A [module patch](../tests/diagnostics/test_dependencies.patch) makes GoogleTest and the shell rules visible to the upstream tests when Diagnostics is a dependency. All SOVD configurations use `score_toolchains_rust` 0.10.1.

The upstream tests use temporary loopback and Unix sockets inside the Bazel sandbox. Deployment needs a separate review of the data to expose, authentication and network access. The [upstream gateway](https://github.com/eclipse-score/diagnostics/tree/v0.6.1/score/opensovd-core#authentication) defaults to placeholder authentication.

## Logging build verification

Diagnostics, Baselibs, Communication and Logging follow the [reference integration baseline](https://github.com/eclipse-score/reference_integration/blob/ed9d11c207c064bb0b86f38083fbf2c4f0483010/known_good.json). The demo keeps Lifecycle 0.11.0 and ITF 0.7.0 with the existing recovery and QEMU patches. The project uses Bazel 8.8.2 and C++17 with QNX SDP 8.0.5 and GCC 12.2.0. [Module pins](../MODULE.bazel)

| Bazel module | Previous pin | Selected pin |
| --- | --- | --- |
| `score_baselibs` | 0.2.21 | 0.3.0 |
| `score_communication` | `5fb9ce19b40dd745232ebbf379f766f0b9d4ed20` | 0.8.0 |
| `score_diagnostics` | — | 0.6.1 |
| `score_logging` | 0.2.9 | 0.2.11 |

The root also aligns `score_tooling` to 3.3.0, `rules_cc` to 0.2.26, and `rules_python` to 1.9.0 with the resolved dependency graph. The reference integration’s test, coverage and toolchain overrides serve its own target set. Lifecycle 0.11.0 removes description fields from the compiled FlatBuffer and still accepts the existing JSON. The supervision and recovery timing values remain the same. The enforced QNX policy follows Lifecycle’s switch to held `posix_spawn` with UID, GID and security-type subranges derived from the same managed identities. [Authorization design](security.md#what-secpol-controls) This project carries its local Alive connection error patch forward to the new Lifecycle client implementation and retains the C++17 console patch. Lifecycle 0.11.0’s unexpected-termination warning includes the actual PID, and the local `unexpected_termination_status.patch` adds the wait status to that same record. The test parser uses the new termination and supervision messages and still verifies SIGKILL and graceful Off. Remove the patch when upstream provides the PID and signal status at the test’s console log level. The Communication patch still exposes the QNX test image inputs and adjusts guest SSH for emulation. The ITF patch still makes KVM and TCG explicit.

Build both executables on Linux with the first command. You can also build `//tests/logging:client` or `//tests/logging:datarouter` individually. Select `qnx-x86_64` or `qnx-aarch64` in place of `host` with the licensed QNX SDK. The second command runs the Linux client with its default console configuration.

```sh
bazel build --lockfile_mode=error --config=host --config=logging //tests/logging
bazel run --lockfile_mode=error --config=host --config=logging //tests/logging:client
```

The client uses `LogInfo` from `@score_baselibs//score/mw/log`, which provides the console backend, and explicitly links `@score_logging//score/mw/log/backend:remote`. The latter uses `alwayslink` to preserve its static registration. The client and DataRouter both use the current `@score_communication//score/message_passing` library. The Logging client uses `IClientConnection`, and DataRouter uses `IServer` with the same service protocol. The C++ builds require no Rust compiler or Ferrocene registration. The upstream module graph includes Rust rules for other targets, including the separate Lifecycle Health Monitor. Rust documents both QNX 8 architectures as Tier 3 with `no_std` support and full standard-library support in progress. Ferrocene’s published QNX 8 CI setup uses SDP 8.0.5 with a QNX Build Server license. [Rust QNX targets](https://doc.rust-lang.org/stable/rustc/platform-support/nto-qnx.html) · [Ferrocene’s QNX CI setup](https://public-docs.ferrocene.dev/main/qualification/internal-procedures/partners/qnx.html#qnx-sdp-8-0-5)

| Setting in `--config=logging` | Value | Effect |
| --- | --- | --- |
| `KRemote_Logging` | True | Compiles and links the remote registrant and implementation. |
| `shm_dma_enabled` | False | Selects the DLTv1 remote backend. |
| `KFile_Logging` | False | Excludes the DLT file registrant, including through DataRouter's upstream aggregate dependency. |
| `enable_nonverbose_dlt`, `enable_dynamic_configuration`, `file_transfer` | False | Builds the verbose configuration without these optional features. |
| `dlt_output_enable` | True | Forces DataRouter output on at startup and when applying output-enable settings. |
| `use_local_vlan` | True | Selects Logging's local VLAN adapter, as in reference integration. QNX 8 skips per-socket VLAN priority and still uses the UDP sender. |
| `enable_thin_network_sender` | False (upstream default) | The selected release defines this flag without a DataRouter consumer. |

The Linux Lifecycle integration uses `remote-diagnostic` to verify decoded verbose DLTv1 records during the existing crash-recovery scenario, including a replacement estimator's READY. The receiver joins the same route-selected interface inside the Linux test environment. Hosted QNX validation selects the same profile. The autonomous deployment test stages a bounded multicast receiver in the guest on `vtnet0`. ITF decodes the captured datagrams on the host. Console diagnostics remain the basis of the functional and supervision assertions. The console backend writes each complete record together through a small patch to Baselibs 0.3.0. Stock Baselibs sends the header and payload separately and can interleave them with another writer on the shared Launch Manager console. [Upstream build flags](https://github.com/eclipse-score/logging/blob/v0.2.11/score/datarouter/build_configuration_flags/BUILD) · [UDP output and VLAN adapter](https://github.com/eclipse-score/logging/tree/v0.2.11/score/datarouter/network)

## QNX AArch64 build on demand

The manual **QNX AArch64 Build** workflow builds the deployment payload using the pinned SDK on hosted Linux. It covers the managed vision binaries, Launch Manager, Vision State Manager, both compiled Lifecycle configurations, the security policy, its activation helper, the two Logging verification executables and the TensorFlow Lite C runtime. It also builds the synthetic Raspberry Pi 5 firmware and U-Boot IFS targets when the licensed BCM2712 PCI archive can be staged. The job reports an explicit skip if the package is unavailable and hashes both images when assembly succeeds. [Raspberry Pi 5 image build](../deploy/qnx/rpi5/README.md#bsp-and-sdk)

```sh
bazel build --lockfile_mode=error --config=qnx-aarch64 --config=logging --define=vision_logging=remote-diagnostic \
  //deploy/lifecycle:qnx_binaries //deploy/lifecycle:qnx_config \
  //deploy/lifecycle:qnx_autonomous_config //deploy/lifecycle:qnx_logging_config \
  //deploy/qnx/security:policy //deploy/qnx/security:policy_exec \
  --distdir="$distdir" //tests/logging @tflite_cpu//:libtensorflowlite_c.so
```

The [hosted command](../.github/ci/build.sh) does not assemble the live camera images. Use the [MoveNet build](quickstart/raspberry-pi-5.md#stage-and-build) or [Hailo build](quickstart/hailo.md#prepare-and-build) with local licensed inputs.

Use the Actions result and its recorded checkout SHA when reporting hosted verification. For a PR that adds targets to this workflow, the trusted workflow on main covers its existing target list. Run the updated full command locally before merge and dispatch the workflow again from main after merge. [Dispatch instructions](../CONTRIBUTING.md#optional-qnx-aarch64-build) · [Policy diagnostics and maintenance](../deploy/qnx/security/README.md)

## Linux CI

The Linux workflow exposes **Matcher and formatting**, **Build all applications**, **Standalone LoLa restart**, and **Lifecycle managed recovery**. One runner builds the four applications and both Logging verification executables, then runs the standalone SIGKILL and managed Lifecycle scenarios using the same Bazel output base. ITF runs standalone restart as UID and GID 22000 with no supplementary groups. Each managed case starts its own container with a privileged Launch Manager and checks application credentials. The standalone check reports its own result. The managed check requires all three cases and their logs, including crash recovery with decoded multicast DLTv1, bounded initialization failure and Alive Supervision. Both Bazel test invocations disable result caching.

The [portable suite](#middleware-independent-unit-tests) and formatting checks run in one Bazel invocation on a separate runner. The Linux jobs validate GitHub's prospective merge commit on internal and fork PRs using a read-only contents token. Drafts run the CI policy tests, which also run for proven documentation-only changes. Full validation remains available through manual dispatch. [PR events and dispatch](../CONTRIBUTING.md#pre-merge-ci)

## GitHub Actions QNX CI

Ready internal PRs automatically trigger QNX validation from the base branch. Ready fork PRs receive an awaiting-maintainer status. A maintainer can dispatch from `main` with the PR number and reviewed head SHA, including for drafts, or leave both fields blank for a regression of the selected `main` commit. A newer automatic validation build can cancel the superseded build for the same PR. SDK publication and cache maintenance keep their non-canceling queues. [Dispatch and retry instructions](../CONTRIBUTING.md#maintainer-validation-of-prs)

The QNX job checks out GitHub's pinned prospective merge commit with a read-only contents token. Status jobs run without a checkout and publish `qnx/validation` on the verified PR head. Cancellation before reporting can leave the gate pending or missing. [Candidate verification](ci-trust-model.md#trusted-qnx-paths)

Automatic validation has passed for same-repository PRs on the public repository. End-to-end validation of a reviewed external contribution remains open. [Rollout evidence](verification/ci.md#public-release-ci-rollout)

The build job uses the `ci` environment. The pinned `setup-qnx-sdp` action decodes `SCORE_QNX_LICENSE` into `/opt/score_qnx/license/licenses` and provides myQNX credentials for the authenticated Download Center fallback for the Pi PCI archive. The client license requires no floating license server. The QNX runner can read the credentials and SDK, which is why the maintainer must trust the complete reviewed revision. [Credential and trust model](../CONTRIBUTING.md#credentials-and-trust)

CI stages the verified locked SDK archive from private GHCR in a temporary Bazel distribution directory. A maintainer seeds a new Software Center archive by checksum. Internal validation can restore eligible Bazel caches. Approved external validation uses only the ephemeral runner. [Provisioning, maintenance and verification](ci-caching.md)

The QNX workflow sets the ephemeral runner's KVM device permissions through udev. Before QNX SDK authentication and compilation, `//tests/qnx:kvm_preflight` verifies that QEMU initializes KVM inside Bazel's Linux sandbox and the nested user and network namespaces. The integration launches check again. The five mandatory x86_64 tests run serially with `--nocache_test_results`. Each guest has two vCPUs, 1 GiB of RAM and its own loopback namespace. After the tests, the job logs the size in bytes and SHA-256 of the existing autonomous IFS in the test invocation’s output directory. Licensed SDK and image files stay on the runner. AArch64 compilation runs through its separate manual workflow. Historical TCG shutdown aborts remain tracked. [TCG shutdown observations](verification/qnx-x86_64.md#autonomous-qnx-8-x86_64-deployment--1-december-2026)

To reproduce the hosted x86_64 workload, set `distdir` to the [staged SDK directory](qnx-sdp.md#stage-and-publish). Run the five tests and Logging build check with remote diagnostics and uncached tests. Repeat the command to sample independent boots. Bazel reports durations per target. Measure the warm invocation wall time separately, or collect a local `--profile=/tmp/qnx-test.profile.gz` to distinguish build actions and test execution.

```sh
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --config=logging \
  --define=vision_logging=remote-diagnostic --distdir="$distdir" \
  --local_test_jobs=1 --nocache_test_results \
  //tests/qnx:restart //tests/qnx:lifecycle //tests/qnx:lifecycle_init_failure \
  //tests/qnx:deployment //tests/qnx:supervision //tests/logging
```

Run `actionlint` from the repository root after changing workflow YAML.

### Updating the QNX SDP version

Make an SDP change as a dedicated dependency/toolchain pull request. Consult the [`score_bazel_cpp_toolchains` QNX integration guide](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/main/docs/consumers/qnx_integration.md) and its [QNX authentication guide](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/main/docs/consumers/qnx_authentication.md) for newer package provisioning. Select the QNX host packages and archive names in the toolchain version matrix for both x86_64 and AArch64, update the SDP version in both toolchain extension declarations in `MODULE.bazel`, and resolve and check in `MODULE.bazel.lock` so its archive checksums match. Confirm that the selected S-CORE communication, lifecycle, ITF, platform, and image tooling modules still support the new SDP. Reassess the QNX-specific patches and emulator workarounds in `tests/qnx/` and `deploy/lifecycle/patches/`. Rerun all five x86_64 KVM integration targets and the complete AArch64 payload cross-build before updating the verification status.

## Raspberry Pi 5 release verification

Boot the exact release image on a physical Raspberry Pi 5. Use the [board checklist](../deploy/qnx/rpi5/README.md#initial-physical-board-verification) for the synthetic baseline, including a boot with Ethernet unplugged and separate crash and supervision scenarios over LoLa. Image assembly checks compilation, linking, configuration generation and filesystem construction. Record runtime results for the board separately from the x86_64 QEMU regression.

For live images, check capture, visible tracking, an empty scene and continued video through managed estimator recovery. Use the [MoveNet acceptance procedure](../deploy/qnx/rpi5/README.md#managed-pipeline-acceptance) or [Hailo checks](quickstart/hailo.md#boot-and-verify-inference) for the selected image. On Hailo, exercise [worker and driver recovery](experiments/hailo-qnx.md#automatic-service-recovery) separately under immutable policy. The [QNX channel experiment](experiments/hailo-qnx.md#qnx-reply-timeout-experiment) isolates timeout semantics without hardware.

Record the exact repository commit, SDK and BSP versions, image SHA-256, hardware configuration, executed scenarios, observed results and known limitations. Ordinary PRs use the hosted requirements in the [verification matrix](#verification-strategy).

### Extending the test harness to a physical target

Follow the [Pi 5 Lifecycle operator guide](quickstart/pi5-lifecycle.md) for the read-only startup checks and separate opt-in trials for a camera, estimator or viewer crash, suspension of any managed application, or an estimator loop stall. All use the same [one-shot deployment](../deploy/qnx/rpi5/tryboot/README.md) with its workload checks and board-specific shutdown. Run `bazel test --lockfile_mode=error //tests/qnx:pi5_test` to exercise UART response formats and failure paths without hardware.

The [workstation observer](../tests/qnx/pi5.py) adapts bounded UART reads to [LifecycleScenario](../tests/lifecycle.py) and shares [credential checks](../tests/qnx/guest_target.py) with the QNX guest. The [recovery checks](../tests/qnx/pi5_recovery.py) compare log line numbers across bounded samples. All recovery trials require advancing raw frames during fallback. An estimator fault preserves the camera epoch. A camera fault requires a new camera epoch, an expected stop of the original estimator and new PIDs for both producers. The headless camera trial also checks that the Sensor PID stays the same and that the replacement opens the IMX708 with the original capture mode and NV12 layout before the recovery request.

A viewer fault replaces both consumers. The observer expects two new viewer subscriptions and one new estimator subscription. It checks the original camera PID and epoch, the estimator's expected stop, advancing raw video and recovery with a new estimator epoch. Headless MoveNet requires the original Screen server and a second `SCREEN_READY` after the viewer exits. The observer checks two advancing `SCREEN_POST_NS` samples before injection, two in fallback and two after FullVision returns. Each sampled post must match a published frame and a viewer record. The Screen worker can discard a pose that expired after rendering.

SIGKILL requires a direct exit with no supervision failure. SIGSTOP and the loop stall require four empty Alive windows and forced termination of the selected PID. The virtual guest's `observed_lifecycle` cleanup can kill survivors and is never used on the board.

- During camera suspension the viewer must report one `CAMERA_OFFLINE` after the baseline sample and before expiry. The last viewer record from the old camera epoch must precede that clear. The next video must come from the replacement after the original camera exits.
- During viewer suspension the observer searches from the first failed window for `RAW`, `OVERLAY`, `SCREEN_POST_NS` or an unexpected exit. The first match must be the known viewer exit line. An empty response fails the check. The last two poses before expiry must match advancing frames from the original camera. Both frames and both poses must fall between the first failed window and expiry.
- During State Manager suspension, viewer samples and matching camera and pose publications must advance between the first failed window and expiry. Live video and poses can refer to different frames. A bounded snapshot places the replacement State Manager's start and readiness between the old PID's exit and the fallback notification. The replacement must log `RECOVERY_REQUEST FullVision 1` before the new estimator starts.
- With a suspended or stalled estimator, raw video must keep advancing between the first missed window and expiry. The loop-stall check matches one estimator diagnostic to the original PID and camera epoch. It retrieves the final pose from the original estimator epoch and checks that it precedes the blocked frame in both log order and frame sequence.

The [recovery budget test](../tests/qnx/pi5_budget.py) sends SIGKILL to five successive estimator instances. Each of the first four exits must extend the same Lifecycle history with fallback, the next numbered request, a fresh estimator start, FullVision and Alive OK. The observer compares each outcome's log line with the pose sampled before injection, so a previous FullVision callback cannot satisfy a later wait. It matches fallback and recovered samples to their producers and checks all PIDs, credentials and subscriptions before continuing.

On the fifth exit, the only new transitions should be fallback and `RECOVERY_EXHAUSTED`. The observer samples two raw frames, waits the [configured recovery delay](../deploy/lifecycle/launch_manager_config.json) plus one second, then samples two more pairs half a second apart. All six frames must advance and match camera publications after exhaustion. The final process tree must contain the three survivors and no estimator. The observer checks for a fifth request, a sixth estimator start and inference after exhaustion, including in an empty scene where the viewer can already be showing raw video.

The [authorization adapter](../tests/qnx/pi5_authorization.py) reuses the [guest cases](../tests/qnx/authorization.py) over UART. Only `--authorization` selects the authorization probe IFS. The adapter writes the probe logging configuration and isolated manifests to QNX6 RAM and reads them back. It separates command echo from the probe's output and exit status. Expected denials need the self-reported credentials and type, status 3 and the operation-specific evidence. A failed launch, missing service or timeout fails the trial. A short-lived channel server and isolated providers run under a timeout. The observer checks each server PID, type and executable before SIGTERM and requires exit zero.

The observer compares policy, managed identities, subscriptions and overlay progress across the probes. With `--kill-estimator` it verifies the recovery before repeating the secpol, consumer and Control cases. The probe checks the camera's rejection at Control proxy connection. This does not test a successful operator-requested Run Target change.

Keep explicit operator authorization for deployment, shutdown and each fault scenario. Keep the operator guide in sync with supported commands and pass criteria, and record actual runs in the [hardware log](verification/pi5-bring-up.md#physical-lifecycle-observer).

## Formatting

The repository-wide Bazel format targets cover C++, Starlark and Python across all packages. The root `.clang-format` mirrors the pinned communication module’s style so editors and Bazel can both discover it. Linux x86_64 uses a checksum-pinned standalone clang-format 22.1.8 wheel (1.84 MB). Other hosts continue to use the existing LLVM 22.1.7 toolchain. Ruff, Buildifier, and the repository-wide file selection and formatter flags are shared across both paths. [Formatter package](https://pypi.org/project/clang-format/22.1.8/)

```sh
bazel run --lockfile_mode=error //:format.fix
bazel test --lockfile_mode=error //:format.check
```
