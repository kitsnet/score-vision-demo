# LoLa state between integration tests

A fresh, private target can reuse fixed service IDs without a script to delete LoLa files. A process exit alone gives no such guarantee. Stop participants and check orderly shutdown even when the target will be discarded. Leave LoLa state intact during fault recovery so surviving consumers exercise their original subscriptions.

## Where isolation applies

The [communication integration rule](https://github.com/eclipse-score/communication/blob/a00048c60e6a536c6bcef24795142bc363901318/quality/integration_testing/integration_testing.bzl#L55-L162) builds a Linux OCI image or a QNX IFS and selects the corresponding ITF plugin. Its [QNX unit-test wrappers](https://github.com/eclipse-score/communication/blob/a00048c60e6a536c6bcef24795142bc363901318/quality/unit_testing/unit_testing.bzl#L18) use a separate runner. Our [Linux](../../tests/linux/BUILD.bazel) and [QNX](../../tests/qnx/BUILD.bazel) integration tests already use the same ITF 0.7.0 plugins as communication. We upload Linux binaries into a pinned Python image and reuse communication's QNX environment for standalone and manually staged tests.

| Environment | Decision |
| --- | --- |
| [Linux CI](../../.github/workflows/linux.yml) | Keep application, middleware and Logging builds and portable tests on the runner. Run genuine LoLa integration scenarios in ITF Docker. |
| Direct Linux shell | Preserve unprivileged startup and randomized IDs for development. Concurrent sessions and interrupted runs can share state. Random selection reduces collision risk without reserving IDs. |
| Linux Docker | Each of the four cases gets a fresh container. Each uses the fixed deployment IDs for its services. Keep randomized IDs for shared targets. |
| QNX QEMU | Standalone restart uses fixed IDs in one fresh guest per test invocation. Retain the distinct randomized, manually staged Lifecycle tests and the existing fixed autonomous manifests. Keep crash and supervision in separate autonomous boots. |

The Docker wrappers opt into fixed IDs with `--isolated-target`. Managed preparation rejects retained markers or shared-memory objects for those IDs. Each standalone wrapper creates a new deployment directory and fails if it already exists. Never sweep shared discovery directories or shared memory. If teardown is interrupted, discard the owned target before retrying. Avoid sharing the host's LoLa paths or IPC namespace with test containers.

## Linux CI migration

The [Docker restart test](../../tests/linux/test_restart.py) runs the same [standalone scenario](../../tests/restart.py) as `//tests:native_restart` under UID and GID 22000 with supplementary groups cleared. The [Docker Lifecycle test](../../tests/linux/test_lifecycle.py) runs the [managed scenarios](../../tests/lifecycle.py) as separate pytest cases. Each requires a new deployment directory. Reusing the container with `--keep-target` fails before a second deployment starts.

The managed harness downloads each complete Launch Manager log before fixture teardown, including on assertion failure. CI requires all three logs and retains the `linux-lifecycle-logs` failure artifact. The crash case observes multicast DLTv1 and the recovery tests check the HUD. Docker coverage does not verify a developer host's permissions or behavior with stale state.

An optional diagnostic aid is ITF's [on-target DLT receiver](https://github.com/eclipse-score/itf/blob/v0.7.0/score/itf/plugins/dlt/__init__.py). A temporary Docker probe at `f851606` ran it alongside the existing multicast assertions. It captured 683 records in a standard `.dlt` file, including replacement estimator readiness. The CI migration can proceed independently of trace collection.

## Evidence from 17 December 2026

Temporary probes against `87cbb37` used genuine LoLa, synthetic video and dummy inference. They selected Camera 50001, Pose 50002, Control 50003 and Status 50006 where applicable, keeping application IDs and manifests stable across process restarts. Linux credential and overlap probes used disposable containers to avoid contaminating a developer host. They did not run on a hosted runner.

### Docker and Linux processes

- A second pytest function in `//tests/linux:restart` saw another container, no `/tmp/mw_com_lola` and empty `/dev/shm`. With [`--keep-target`](https://github.com/eclipse-score/itf/blob/v0.7.0/score/itf/plugins/core.py), it saw the first container and both discovery trees. [Fixture teardown](https://github.com/eclipse-score/itf/blob/v0.7.0/score/itf/plugins/docker.py#L399-L469) removed all three containers across the two invocations. A separate fresh restart passed while a container with a killed Camera and retained objects was still running.
- Two consecutive standalone restart scenarios as UID 22000 passed in one container. After orderly shutdown only discovery directories remained under the two IDs. Managed crash recovery, intentional initialization failure and separate Alive faults also passed sequentially with the same IDs and role UIDs. The subscription checks passed. Initialization failure and supervision each passed in a fresh container too.
- After managed crash recovery, Camera, Pose and Status retained usage markers under `/tmp/mw_com_lola/partial_restart` and `lola-ctl` and `lola-data` objects in `/dev/shm` owned by UIDs 21001, 21002 and 21004 respectively. Control left root-owned discovery directories. After supervision exhausted the budget, Pose also left an existence marker and discovery entry.
- A concurrent second Camera exited with a marker lock failure. After SIGKILL of a publishing Camera under UID 22000, a managed Camera under UID 21001 failed to change permissions on its existence marker and never reached readiness. The same credential transition after orderly standalone shutdown passed. Forcing a killed Camera onto the Control ID allowed the root Launch Manager to start and complete recovery and initialization-failure tests. This covers one stale owner, not a live competing provider.
- **Same-UID reuse after interruption also failed.** Start Camera alone, wait for a published frame, kill it and run the standalone restart scenario in the same container with the same IDs. The first overlay used the killed Camera's epoch `9363918086142890029` and sequence 1. A second sample 250 ms later showed epoch `15024513928733181203`. The estimator restart assertion timed out because it required the original overlay's Camera epoch. Overlays continued. This failure also occurred without a competing provider. A future test should check the first overlay against the current producer's frame log.

### QNX guest lifetime

The [QEMU target](https://github.com/eclipse-score/itf/blob/v0.7.0/score/itf/plugins/qemu/__init__.py#L131) lasts for a pytest session. Two uncached Bazel runs of `//tests/qnx:restart` with `--config=itf-qnx-x86_64 --runs_per_test=2 --local_test_jobs=1` launched separate QEMU processes with `-machine pc -accel kvm`. Each boot started without LoLa discovery or partial-restart directories. Two complete fixed-ID restart scenarios passed per guest. After each, root-owned service directories remained in `/tmp_discovery/mw_com_lola/service_discovery`, the partial-restart directory was empty and `/dev/shmem` contained only `pci` and `slogger2`. This establishes clean boot isolation and orderly reuse. Interrupted reuse inside a live QNX guest was not tested.
