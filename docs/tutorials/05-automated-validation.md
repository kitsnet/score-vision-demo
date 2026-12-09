# 5. Validate an autonomous image and its merge candidate

Use the S-CORE Integration Test Framework (ITF) to bring up the QNX guest, observe its existing processes, and inject faults from outside those processes. Once the scenarios run locally, carry the same targets into CI with a trust boundary around licensed inputs and permission to write repository status. [ITF 0.7.0](https://github.com/eclipse-score/itf/tree/v0.7.0) · [Pinned Communication guest environment](https://github.com/eclipse-score/communication/tree/5fb9ce19b40dd745232ebbf379f766f0b9d4ed20/quality/integration_testing/environments/qnx8_qemu)

## Make the scenarios deterministic

In `tests/linux/`, use a fresh per-run manifest set and subprocesses or an ITF Docker fixture for the standalone counter. Start the consumer before the publisher, record the starting PIDs, check several advancing readings, replace the publisher, then wait for the new epoch on the original consumer. Add timeouts and teardown for both processes. For managed Linux, unpack a fresh bundle, verify IDs and readiness and run both fault scenarios. [Linux ITF rules](../../tests/linux/BUILD.bazel) · [Standalone restart implementation](../../tests/restart.py)

In `tests/qnx/`, write `test_counter.py` with two ITF tests using the same autonomous IFS from Chapter 4. Adapt the [guest connection fixture and command helpers](../../tests/qnx/guest_target.py) and the [autonomous test setup](../../tests/qnx/test_deployment.py). Pass the IFS and guest configuration through runfiles. Capture serial from early boot. Use a test-only guest access path for process inspection and faults. For example, the pinned ITF SSH setup uses an isolated host-side test network. Package and authorize the corresponding test endpoint separately if Chapter 4 omitted it. The guest still starts the workload and enforces policy before the observer connects. Give the observer the permissions needed for the planned operations, with no external network exposure.

- `test_crash` waits for policy activation, manager startup and stable counter output. Inspect real process credentials and types. Check that the intended LoLa endpoints work and that a separate, controlled test identity lacks access where expected. Send SIGKILL to the publisher. Wait for fallback, a replacement publisher and a new epoch on the original consumer.
- `test_supervision` starts with another fresh boot. Send SIGSTOP to the verified publisher PID. Require the Lifecycle Alive expiry and manager termination records before accepting fallback and recovery. Confirm that the consumer remains healthy during the outage. Keep this target independent of the crash case.
- A separate optional development fixture can stage randomly allocated manifests and start Launch Manager manually. Use it to debug configuration and initialization failures. Keep the two autonomous tests on the packaged image.

Use explicit deadlines and poll for the desired evidence instead of sleeping for a guest to be ready. Emit the serial tail, relevant process IDs, active policy and manager records on failure. [Vision test assertions](../testing.md#autonomous-boot)

## Connect ITF to Bazel

Add `score_itf` 0.7.0 and `rules_shell` 0.6.1 as development dependencies. Copy and declare the [accelerator selection patch](../../tests/qnx/itf_qemu_acceleration.patch) through a root `single_version_override`. Adapt the [network namespace wrapper and KVM preflight](../../tests/qnx/isolated_network.sh) and declare `sh_binary` and `sh_test` targets for them. The preflight must check QEMU acceleration inside the same Bazel execution context as the runtime jobs.

This is the core of `tests/qnx/BUILD.bazel`. Add your Python helper files or their library targets to `srcs` or `deps` as appropriate.

```starlark
load("@score_itf//:defs.bzl", "py_itf_test")

_IMAGE = "//deploy/qnx:image"
_GUEST = "@score_communication//quality/integration_testing/environments/qnx8_qemu:qemu_config"

[
    py_itf_test(
        name = scenario,
        size = "enormous",
        timeout = "long",
        srcs = ["test_counter.py"],
        args = [
            "-s",
            "--qemu-config=$(location " + _GUEST + ")",
            "--qemu-kernel=$(location " + _IMAGE + ")",
            "-k",
            "test_" + scenario,
        ],
        data = [_IMAGE, _GUEST],
        plugins = ["@score_itf//score/itf/plugins:qemu_plugin"],
        tags = ["block-network", "integration-test", "manual"],
        target_compatible_with = ["@platforms//cpu:x86_64", "@platforms//os:qnx"],
    )
    for scenario in ["crash", "supervision"]
]
```

In `.bazelrc`, add an ITF configuration that inherits `qnx-x86_64`, selects KVM and runs under the isolated network wrapper. Enable full test output while developing. The reference `kvm_preflight` can run under the host configuration with its own wrapper as the test entry point.

```text
test:itf-qnx-x86_64 --config=qnx-x86_64
test:itf-qnx-x86_64 --run_under=//tests/qnx:isolated_network
test:itf-qnx-x86_64 --test_env=SCORE_ITF_QEMU_ACCEL=kvm
test:itf-qnx-x86_64 --test_output=all
```

```sh
bazel test --config=host --nocache_test_results //tests/qnx:kvm_preflight
bazel test --lockfile_mode=error --distdir="$distdir" --config=itf-qnx-x86_64 \
  --local_test_jobs=1 --nocache_test_results //tests/qnx:crash //tests/qnx:supervision
```

Resolve and check in the updated lockfile before using the locked command. If the guest fails to boot, inspect the serial tail first. If it boots and ITF cannot connect, check the guest config, isolate the network namespace issue and inspect the test-only access marker. If recovery times out, identify which expected record or epoch transition failed.

## Run the same tests with a trusted CI entry point

1. Create `.github/workflows/linux.yml` for direct Linux tests on pull requests. Give it read-only access and no licensed credentials. Require the relevant Linux results on the proposed merge with the base branch.
2. Create a main-controlled resolver (for example `.github/ci/resolve_candidate.py` or an inline trusted job). For a reviewed PR, read its current head and the prospective merge ref through the API. Verify both parents and reject an obsolete requested head. Pass the full merge SHA to downstream jobs. Keep the status job free of candidate checkout and licensed credentials. Accept results only for the current candidate.
3. Create a protected licensed workflow and split jobs by permission. Trusted provisioning reads candidate lock metadata as data and stages only checksum-verified SDK archives from an approved private registry. Reserve package writes for trusted main publication. The build job gets read-only package access and the short-lived license material approved for that candidate. It checks out the pinned SHA, runs the KVM preflight and both tests, and removes the license even after a failure. Keep shared caches off until you have classified their contents for the intended access. [CI architecture](../ci-caching.md) · [Reference QNX workflow](../../.github/workflows/qnx.yml) · [Reference build workflow](../../.github/workflows/qnx-build.yml)
4. Configure branch protection and required status on the current merge SHA. Start with a manual full regression on reviewed `main`. Exercise automatic internal PR validation separately before relying on it. For forks, keep licensed execution behind maintainer review of the exact head and dispatch from trusted `main`. Candidate code includes build rules, test harnesses and dependencies. Keep secrets and write tokens out of unreviewed fork workflows. Verify that a superseding change cannot reuse a stale result. [Reference owner setup](../../CONTRIBUTING.md#owner-setup-for-branch-protection) · [GitHub event trust](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)

> **Codex task:** Show the exact checked-out SHA, the preflight from the test sandbox and both uncached test results. Keep licensed inputs and status privileges in separate jobs. Ask before enabling hosted licensed execution.

The demo passed a [manual regression on public main](https://github.com/kitsnet/score-vision-demo/actions/runs/48396794004). The counter's ITF tests and hosted validations still need execution. Continue with [physical deployment](06-physical-deployment.md).
