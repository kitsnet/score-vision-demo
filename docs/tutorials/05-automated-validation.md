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

Configure the hosted credential environments after completing the local setup in Chapter 4. The demo uses main-restricted environments, with `ci` for validation secrets and `sdk-publish` for publisher secrets. Follow the existing instructions for the myQNX credentials, activated compiler license secret and separate private registry access. [Local QNX setup](04-virtual-qnx.md#prepare-your-account-and-license) · [CI credentials and trust](../../CONTRIBUTING.md#credentials-and-trust) · [GitHub environment and package setup](../ci-caching.md#github-setup)

1. Create `.github/workflows/linux.yml` for direct Linux tests on pull requests. Give it read-only access and no licensed credentials. Require the relevant Linux results on the proposed merge with the base branch.
2. Use a resolver controlled by `main` to reject stale revisions and pin GitHub's prospective merge commit. Pass its full SHA to the build job. Follow the [candidate verification procedure](../ci-trust-model.md#trusted-qnx-paths) before testing and again before reporting.
3. Create a protected licensed workflow and split jobs by permission. Trusted provisioning reads candidate lock metadata as data and stages only checksum-verified SDK archives from an approved private registry. Reserve package writes for trusted main publication. The build job uses a short-lived, read-only registry token to pull the SDK. It separately stages the activated compiler license file temporarily on the runner before checking out the pinned SHA. The candidate runs with access to the staged SDK and compiler license. The job runs the KVM preflight and both tests, then removes the license file even after a failure. Keep shared caches off until you have classified their contents for the intended access. [CI architecture](../ci-caching.md) · [Reference QNX workflow](../../.github/workflows/qnx.yml) · [Reference build workflow](../../.github/workflows/qnx-build.yml)
4. Use a separate job with no candidate checkout or licensed credentials to publish `qnx/validation` on the verified PR head. Require that status and the four Linux checks in branch protection for `main`. Start with a manual full regression on reviewed `main`. Exercise automatic internal PR validation separately before relying on it. For forks, keep licensed execution behind maintainer review of the exact head and dispatch from trusted `main`. Candidate code includes build rules, test harnesses and dependencies. Keep secrets and write tokens out of unreviewed fork workflows. Verify that a superseding change cannot reuse a stale result. [Reference owner setup](../../CONTRIBUTING.md#owner-setup-for-branch-protection) · [GitHub event trust](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target)

> **Codex task:** Show the exact checked-out SHA, the preflight from the test sandbox and both uncached test results. Keep licensed inputs and status privileges in separate jobs. Ask before enabling hosted licensed execution.

### Review public pull requests before granting execution

Set GitHub Actions to **Require approval for all external contributors**. Before approving any native external `pull_request` workflow, including Linux and draft checks, review the entire candidate at the current revision. Include workflow definitions, local actions, build scripts, dependency changes and other executable inputs. Review each new revision before approving its workflows.

The public marker experiments used harmless data. Approved external PR runs in the base repository could restore an eligible base-repository cache and read a private GitHub Container Registry (GHCR) package. An amended PR waited for approval even after a maintainer added a label. The fork's own runs stayed within the fork's repository access, both before and after approval of the base-repository run. [Marker experiment results](../ci-trust-model.md#public-experiment)

Review private package visibility, repository Actions grants and inherited access in the package settings. Inspect and classify retained cache contents for access by approved external runs. Decide separately whether the applicable license allows hosted execution and whether the reviewed candidate should run with the licensed SDK and compiler license. [CI trust decision](../ci-trust-model.md) · [Publication checklist](../publication.md)

Automatic trusted `pull_request_target` runs follow their own event policy and use the base branch's workflow. On an external PR the trusted workflow can resolve metadata and post a pending status before any native workflow approval. Licensed execution needs a separate maintainer decision. Dispatch from trusted `main` with the exact reviewed head SHA and validate the resulting prospective merge. A new head requires fresh review. [Trusted QNX paths](../ci-trust-model.md#trusted-qnx-paths)

The demo passed a [manual regression on public main](https://github.com/kitsnet/score-vision-demo/actions/runs/48396794004) and [automatic validation for a same-repository PR](../verification/ci.md#qnx-status-publication). The counter's ITF tests and hosted validations still need execution. Continue with [physical deployment](06-physical-deployment.md).
