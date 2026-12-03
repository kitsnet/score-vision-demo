# Running the tests

Run commands from the repository root.

## Verification strategy

| Verification | Environment | Requirement |
| --- | --- | --- |
| Unit tests and formatting | Hosted Linux | Mandatory for ordinary PRs |
| Linux LoLa and Lifecycle integration | Hosted Linux | Mandatory for ordinary PRs |
| Autonomous QNX image and runtime integration | Hosted x86_64 KVM | Mandatory for ordinary PRs |
| AArch64 deployment cross-build | Hosted Linux | On demand |
| Raspberry Pi 5 image generation | Hosted Linux | On demand once implemented |
| Raspberry Pi 5 runtime verification | Local physical hardware | Required for relevant release and hackathon submission milestones |
| Automated physical hardware testing | Dedicated hardware runner | Deferred until after the hackathon |

The x86_64 QEMU deployment remains the automated runtime reference for the common S-CORE integration. The Raspberry Pi deployment will demonstrate the physical use case. Local board testing covers that use case while the board image and hardware test procedures mature, without requiring hosted CI to reach or manage a developer’s board.

## Middleware-independent unit tests

The viewer's matcher test covers video frame validation, frame matching, freshness and epoch changes with synthetic frames and poses. It runs without middleware, Launch Manager, QEMU or model files.

The manifest test checks the actual build-time JSON outputs, service and application IDs, and the randomized mode used by independent test runs.

```sh
bazel test --lockfile_mode=error //apps/pose_viewer:matcher_test //deploy/lifecycle:manifest_test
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

If QNX returns an HTML page with HTTP 200, Bazel can report a checksum mismatch. Check your credentials and open the SDK download while signed in to myQNX to accept the Download Center Usage Policy if prompted. [Locked SDK checksum](../MODULE.bazel.lock)

ITF boots the guest and manages commands over SSH. The test packages the three applications into `/opt/score-vision/bin` in the communication module’s QNX image and runs QEMU in a loopback-only network namespace. A small patch exposes the upstream image rules to this repository and adjusts SSH for software emulation. Recheck those changes when updating the communication pin. [Image and test rules](../tests/qnx/BUILD.bazel) · [Local patch to the upstream image](../tests/qnx/communication_qemu_environment.patch)

The ITF QNX configuration launches QEMU with KVM as its sole accelerator. The test wrapper checks QMP's `query-kvm` response inside the same user and network namespaces as the guest launch. A KVM initialization error or a reported TCG fallback fails the test. If the diagnostic reports a permission error, check access to `/dev/kvm` and refresh the shell's KVM group membership. Retire a Bazel server started before the group change. On WSL or Linux with existing group membership, `sg kvm` can start the probe and Bazel in that group.

```sh
tests/qnx/isolated_network.sh --check-kvm
bazel shutdown
sg kvm -c 'bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --nocache_test_results //tests/qnx:restart'
```

For optional local software emulation, select `--config=itf-qnx-x86_64-tcg`. The SSH compatibility adjustments remain available. The managed deployment uses the accelerated timing with either accelerator and can experience false expiries under TCG. Hosted validation requires KVM.

### Autonomous boot

`//tests/qnx:deployment` runs autonomous crash recovery and authorization. `//tests/qnx:supervision` injects the five independent Alive faults. Each target boots a fresh guest from the same immutable-policy image. Supervision tests require Launch Manager's activation and expiry records for the configured roles, its termination record for the injected PID, and zero exit on shutdown. The estimator cases cover SIGSTOP and a stall before inference scoped to the estimator PID and epoch. The QNX observer checks the surviving LoLa subscriptions, frame epochs, replacement credentials and security types. Host monotonic timings measure observation delays, including SSH, file reads and polling. [Fault model and configuration](health-supervision.md)

The Linux managed CI check also runs the bounded stall scenario. From a built Linux bundle, run:

```sh
sudo python3 -m tests.lifecycle --bundle bazel-bin/deploy/lifecycle/vision_lifecycle.tar --supervision
```


```sh
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --local_test_jobs=1 \
  //tests/qnx:deployment //tests/qnx:supervision
```

Both targets boot `//deploy/qnx:image`, the same enforced IFS as the direct launcher. Its Bazel rule packages Launch Manager, the four managed applications, generated role manifests, compiled Lifecycle configuration and immutable policy, plus startup and bounded logging support. ITF requires the kernel’s immutable policy ID and checks that policy activation and Launch Manager startup precede SSH. It confirms the four acknowledged components are children of the booted manager and checks FullVision against the actual Camera and Pose records and rendered PPM. The deployment target exercises SIGKILL recovery, verified types after each restart and diagnostic Run Target requests. Both targets require a zero Launch Manager exit status after SIGTERM. [Direct boot and guest paths](deployment.md)

ITF stages the authorization probe after boot. The probe checks its own Unix credentials and security type before each operation. It tests denial of namespace registration, connection to a live development channel, and transition to the development type. Attachment and connection have controls using the same Unix identity with the development type. The test repeats the secpol checks after recovery. It also checks the existing Unix write and signal restrictions, LoLa proxy authorization and Lifecycle Control. [Authorization model](security.md)

The observer checks matching log records before reading the PPM prefix and combines Unix credential and security-type inspection in one SSH command per PID. It retains full log snapshots for failure diagnostics. The bounded initialization-failure and Linux persistent-stall tests poll beyond the recovery delay read from the generated Launch Manager configuration, adding one second for evaluation and scheduling. They verify the attempt count and surviving processes while waiting for advancing raw output.

The QNX standalone test starts individual processes in the upstream-based image. The manual lifecycle tests stage randomized manifests and explicitly start Launch Manager with their legacy QNX fixture. Linux and the manually staged QNX deployment verify application-reported and OS credentials with the same distinct Unix identities.

## Logging build verification

The S-CORE pins follow the core modules in the 29 November reference baseline. Logging 0.2.9 is the registry release of the same Logging commit. The project keeps Bazel 8.8.2, C++17 and QNX SDP 8.0.4. [Reference baseline](https://github.com/eclipse-score/reference_integration/blob/0e030f9f0857744d539d9d08907354a851b13b68/known_good.json) · [Module pins](../MODULE.bazel)

| Bazel module | Previous pin | Selected pin |
| --- | --- | --- |
| `score_baselibs` | 0.2.19 | 0.2.21 (`dfbcb205b5846c63fc451c73576934118c26a9f5`) |
| `score_communication` | `2b964fd93436b59839c017822fefbc9138083298` | `5fb9ce19b40dd745232ebbf379f766f0b9d4ed20` |
| `score_lifecycle` | 0.10.1 | 0.11.0 (`62d5ea4f93194d30d1e865e849ace4a6e110459b`) |
| `score_logging` | 0.2.6 (transitive) | 0.2.9 (`a0a162e630eaca176d607529b1159400983ffea5`) |

The root also aligns `score_tooling` to 3.1.0, `rules_cc` to 0.2.26, and `rules_python` to 1.9.0 with the resolved dependency graph. The reference integration’s test, coverage and toolchain overrides serve its own target set. Lifecycle 0.11.0 removes description fields from the compiled FlatBuffer and still accepts the existing JSON. The supervision and recovery timing values remain the same. The enforced QNX policy follows Lifecycle’s switch to held `posix_spawn` with UID, GID and security-type subranges derived from the same managed identities. [Authorization design](security.md#what-secpol-controls) This project carries its local Alive connection error patch forward to the new Lifecycle client implementation and retains the C++17 console patch. Lifecycle 0.11.0’s unexpected-termination warning includes the actual PID, and the local `unexpected_termination_status.patch` adds the wait status to that same record. The test parser uses the new termination and supervision messages and still verifies SIGKILL and graceful Off. Remove the patch when upstream provides the PID and signal status at the test’s console log level. The Communication patch still exposes the QNX test image inputs and adjusts guest SSH for emulation. The ITF patch still makes KVM and TCG explicit.

Build both executables on Linux with the first command. You can also build `//tests/logging:client` or `//tests/logging:datarouter` individually. Select `qnx-x86_64` or `qnx-aarch64` in place of `host` with the licensed QNX SDK. The second command runs the Linux client with its default console configuration.

```sh
bazel build --lockfile_mode=error --config=host --config=logging //tests/logging
bazel run --lockfile_mode=error --config=host --config=logging //tests/logging:client
```

The client uses `LogInfo` from `@score_baselibs//score/mw/log`, which provides the console backend, and explicitly links `@score_logging//score/mw/log/backend:remote`. The latter uses `alwayslink` to preserve its static registration. The client and DataRouter both use the current `@score_communication//score/message_passing` library. The Logging client uses `IClientConnection`, and DataRouter uses `IServer` with the same service protocol. The C++ builds require no Rust compiler or Ferrocene registration. The upstream module graph includes Rust rules for other targets, including the separate Lifecycle Health Monitor. Rust documents both QNX 8 architectures as Tier 3 with `no_std` support and full standard-library support in progress. Ferrocene’s published QNX 8 CI setup uses SDP 8.0.5 with a QNX Build Server license. This build adds no Rust target crates, toolchain registration, crate lockfile, or CI provisioning. [Rust QNX targets](https://doc.rust-lang.org/stable/rustc/platform-support/nto-qnx.html) · [Ferrocene’s QNX CI setup](https://public-docs.ferrocene.dev/main/qualification/internal-procedures/partners/qnx.html#qnx-sdp-8-0-5)

| Setting in `--config=logging` | Value | Effect |
| --- | --- | --- |
| `KRemote_Logging` | True | Compiles and links the remote registrant and implementation. |
| `shm_dma_enabled` | False | Selects the DLTv1 remote backend. |
| `KFile_Logging` | False | Excludes the DLT file registrant, including through DataRouter's upstream aggregate dependency. |
| `enable_nonverbose_dlt`, `enable_dynamic_configuration`, `file_transfer` | False | Builds the verbose configuration without these optional features. |
| `dlt_output_enable` | True | Forces DataRouter output on at startup and when applying output-enable settings. |
| `use_local_vlan` | True | Selects Logging's local VLAN adapter, as in reference integration. QNX 8 skips per-socket VLAN priority and still uses the UDP sender. |
| `enable_thin_network_sender` | False (upstream default) | The selected release defines this flag without a DataRouter consumer. |

The Linux Lifecycle integration uses `remote-diagnostic` to verify decoded verbose DLTv1 records during the existing crash-recovery scenario, including a replacement estimator's READY. The receiver joins the same route-selected interface inside the Linux test environment. Hosted QNX validation selects the same profile. The autonomous deployment test stages a bounded multicast receiver in the guest on `vtnet0`. ITF decodes the captured datagrams on the host. Console diagnostics remain the basis of the functional and supervision assertions. The console backend writes each complete record together through a small patch to Baselibs 0.2.21. Stock Baselibs sends the header and payload separately and can interleave them with another writer on the shared Launch Manager console. [Upstream build flags](https://github.com/eclipse-score/logging/blob/v0.2.9/score/datarouter/build_configuration_flags/BUILD) · [UDP output and VLAN adapter](https://github.com/eclipse-score/logging/tree/v0.2.9/score/datarouter/network)

## QNX AArch64 build on demand

The manual **QNX AArch64 Build** workflow builds the supported deployment payload using the pinned SDK on hosted Linux. It covers the managed vision binaries, Launch Manager, Vision State Manager, both compiled Lifecycle configurations, the security policy, its activation helper, and the two Logging verification executables. Run the same command locally with the [QNX SDK setup](#qnx-8-with-lola-in-qemu). The cross-build requires a licensed SDK and Linux build host.

```sh
bazel build --lockfile_mode=error --config=qnx-aarch64 --config=logging --define=vision_logging=remote \
  //deploy/lifecycle:qnx_binaries //deploy/lifecycle:qnx_config \
  //deploy/lifecycle:qnx_autonomous_config //deploy/lifecycle:qnx_logging_config \
  //deploy/qnx/security:policy //deploy/qnx/security:policy_exec \
  //tests/logging
```

Use the Actions result and its recorded checkout SHA when reporting hosted verification. For a PR that adds targets to this workflow, the trusted workflow on main covers its existing target list. Run the updated full command locally before merge and dispatch the workflow again from main after merge. [Dispatch instructions](../CONTRIBUTING.md#optional-qnx-aarch64-build) · [Policy diagnostics and maintenance](../deploy/qnx/security/README.md)

## Linux CI

The Linux workflow exposes four stable checks: **Matcher and formatting**, **Build all applications**, **Standalone LoLa restart**, and **Lifecycle managed recovery**. They run the matcher and manifest tests, C++, Python and Starlark formatting checks, all four application builds, both Logging verification executables, decoded multicast DLTv1, the standalone provider SIGKILL/restart scenario, and Launch Manager recovery including bounded initialization failure. The managed step uses the runner's passwordless sudo to apply process credentials. The C++ format check runs through the full formatting target below, whose LLVM toolchain takes about 11 GiB of disk space after extraction.

The four jobs run on GitHub's prospective merge commit for internal and fork PRs targeting `main`, subject to GitHub's fork workflow approval policy. They use a read-only contents token and no QNX credentials. A manual regression can build a selected branch. A merge to `main` does not trigger a new run.

## GitHub Actions QNX CI

The licensed QNX x86_64 build and runtime job runs automatically on internal PRs against `main`. On a fork PR, a base-branch `pull_request_target` run only resolves the candidate and posts an awaiting-maintainer status. A maintainer can dispatch from `main` with the PR number and reviewed head SHA, or leave both blank for a regression of the selected `main` commit. [Dispatch and retry instructions](../CONTRIBUTING.md#maintainer-validation-of-fork-prs)

The resolver checks the PR's state, target and head through the GitHub API. It matches GitHub's reported merge SHA to `refs/pull/<number>/merge` and verifies that the merge commit's parents are current `main` and the selected head. The QNX job checks out that SHA with a read-only contents token. A separate reporting job uses the QNX job conclusion and checks the current PR head, base and merge ref again before updating `qnx/validation` on the tested SHA. The status jobs run without a checkout and serialize updates to the same SHA. Each attempt owns its pending status through its Actions run URL. Cancellation before reporting leaves the gate pending or missing. Any new candidate needs its own success.

The build job uses the `ci` environment. The pinned `setup-qnx-sdp` action decodes `SCORE_QNX_LICENSE` into `/opt/score_qnx/license/licenses` and provides `SCORE_QNX_USER` and `SCORE_QNX_PASSWORD` for the pinned SDK download immediately before the Bazel steps. Bazel uses `third_party/qnx_credential_helper.py`. The client license requires no floating license server. The QNX runner can read the credentials and SDK, which is why the maintainer must trust the complete reviewed revision. [Credential and trust model](../CONTRIBUTING.md#credentials-and-trust)

The existing toolchain declarations in `MODULE.bazel` remain the only SDP version selection. Bazel's version matrix and `MODULE.bazel.lock` remain authoritative for archive checksums. The workflow supplies a temporary `--distdir` to Bazel so a future trusted setup step can stage an authenticated private SDK archive there; the archive itself is not cached or uploaded. No SDK or license material is stored in Actions caches or artifacts.

Newer `score_bazel_cpp_toolchains` development versions have added QNX 8.0.5/8.0.6 package options distributed as private GitHub release assets, which require a separate GitHub package-read credential; their current integration guide also documents `score_qnx_sdp` for building a project-supplied SDP package. This PR keeps the existing 1.0.5 module and 8.0.4 QNX.com download path. Reevaluate the newer provisioning options during a dedicated toolchain upgrade, without storing the SDK in this repository or adding a private package repository.

The QNX workflow sets the ephemeral runner's KVM device permissions through udev. Before QNX SDK authentication and compilation, `//tests/qnx:kvm_preflight` verifies that QEMU initializes KVM inside Bazel's Linux sandbox and the nested user and network namespaces. The integration launches check again. The five mandatory x86_64 tests run serially with `--nocache_test_results`. Each guest has two vCPUs, 1 GiB of RAM and its own loopback namespace. After the tests, the job logs the size in bytes and SHA-256 of the existing autonomous IFS in the test invocation’s output directory. Licensed SDK and image files stay on the runner. AArch64 compilation runs through its separate manual workflow. Historical TCG shutdown aborts remain tracked. [Verification history](status.md)

To reproduce the hosted x86_64 test workload with existing build outputs, run the five tests and Logging build check in one invocation with uncached tests. Repeat the command to sample independent boots. Bazel reports durations per target. Measure the warm invocation wall time separately, or collect a local `--profile=/tmp/qnx-test.profile.gz` to distinguish build actions and test execution.

```sh
bazel test --lockfile_mode=error --config=itf-qnx-x86_64 --config=logging \
  --local_test_jobs=1 --nocache_test_results \
  //tests/qnx:restart //tests/qnx:lifecycle //tests/qnx:lifecycle_init_failure \
  //tests/qnx:deployment //tests/qnx:supervision //tests/logging
```

Run `actionlint` from the repository root after changing workflow YAML.

### Updating the QNX SDP version

Make an SDP change as a dedicated dependency/toolchain pull request. Consult the [`score_bazel_cpp_toolchains` QNX integration guide](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/main/docs/consumers/qnx_integration.md) and its [QNX authentication guide](https://github.com/eclipse-score/bazel_cpp_toolchains/blob/main/docs/consumers/qnx_authentication.md) for newer package provisioning. Select the QNX host packages and archive names in the toolchain version matrix for both x86_64 and AArch64, update the SDP version in both toolchain extension declarations in `MODULE.bazel`, and resolve and check in `MODULE.bazel.lock` so its archive checksums match. Confirm that the selected S-CORE communication, lifecycle, ITF, platform, and image tooling modules still support the new SDP. Reassess the QNX-specific patches and emulator workarounds in `tests/qnx/` and `deploy/lifecycle/patches/`. Rerun all five x86_64 KVM integration targets and the complete AArch64 payload cross-build before updating the verification status.

## Raspberry Pi 5 release verification

Once the Raspberry Pi deployment exists, verify the exact release or hackathon submission image built by Bazel and boot it on a physical Raspberry Pi 5. Confirm the application identities and security types, active security policy enforcement, physical camera acquisition, inference and rendering, LoLa communication, Lifecycle recovery, Alive Supervision and graceful shutdown. Refine the hardware checklist during board implementation. The current AArch64 cross-build checks compilation, linking and generation of the deployment configuration and policy. The x86_64 reference run verifies runtime behavior for the QEMU deployment. Raspberry Pi BSP and device behavior require results from the board.

Record the exact repository commit, SDK and BSP versions, image SHA-256, hardware configuration, executed scenarios, observed results and known limitations. Ordinary PRs use the hosted requirements in the [verification matrix](#verification-strategy).

### Extending the test harness to a physical target

- Reuse the QNX operations in `GuestTarget` behind a workstation connection to an already booted board. Its command and file methods currently use ITF SSH and SFTP, and its async process startup depends on the ITF target. A board transport needs equivalent command, output, file and process operations. Capture `pidin` process and security-type data, Lifecycle logs, and application output such as the rendered image.
- Attach the autonomous observer to an existing deployment after checking the target identity, running image, current boot and live Launch Manager PID. Reuse `BootProcess` when the board image exposes equivalent PID and exit status files. The QEMU fixture proves policy activation and manager-before-SSH ordering from serial output. The board test will need its own boot diagnostics for those assertions.
- Keep target setup and teardown separate from the shared `LifecycleScenario` assertions for readiness, data progress, subscriptions and recovery. Reuse the authorization checks by building and staging the probe for AArch64 in an observer domain supported by the board policy. Scope checks to the current session because the logs may already contain earlier faults.
- Require explicit operator authorization for SIGKILL, SIGSTOP, loop stalls, Run Target changes and shutdown on the physical target. The current `observed_lifecycle` context always calls cleanup and can kill surviving managed processes. A board session needs separate diagnostic collection and authorized teardown, an expected final state, and an operator-controlled reboot procedure. Exercise strict graceful shutdown on the dedicated release test run.

Implement the board adapter alongside the Raspberry Pi deployment so it can be verified on a real target. [QNX target adapter](../tests/qnx/guest_target.py) · [Autonomous observer](../tests/qnx/test_deployment.py) · [Authorization probes](../tests/qnx/authorization.py) · [Shared Lifecycle scenario](../tests/lifecycle.py)

## Formatting

The repository-wide S-CORE format targets cover C++, Starlark and Python across all packages. The root `.clang-format` mirrors the pinned communication module’s style so editors and Bazel can both discover it.

```sh
bazel run --lockfile_mode=error //:format.fix
bazel test --lockfile_mode=error //:format.check
```
