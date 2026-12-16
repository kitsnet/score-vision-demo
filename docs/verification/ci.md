# CI rollout and provisioning history

[Verification status](../status.md)

The public rollout supersedes the private-repository restrictions at the end of this record. For current checks and dispatch instructions, use the [contribution guide](../../CONTRIBUTING.md#pre-merge-ci).

## Public-release CI rollout

The repository is public as a source-only distribution. The earlier manual regression on public `main` passed the QNX x86_64 build and all five KVM runtime targets. It staged the locked SDK from private GHCR, verified KVM inside the Bazel sandbox and removed the runner-local compiler license. [Public manual run](https://github.com/kitsnet/score-vision-demo/actions/runs/48396794004)

The protected rollout subsequently verified automatic QNX validation for a same-repository PR. Complete production acceptance of the external-contribution path remains outstanding. [QNX status publication](#qnx-status-publication) · [Owner checklist](../publication.md)

In the earlier private rollout, the post-merge run after PR #24 staged the SDK but failed at compiler license staging because the reusable workflow received empty license and download credentials. PR #25 restored forwarding on the trusted reusable workflow calls and added an early credential check. Its 56 local CI policy tests passed. The original release preparation ran 54 policy tests and checked 972 combinations of repository, visibility, configuration, event and cache-maintenance guards. The nine public marker experiment runs are recorded separately. [Private rollout run](https://github.com/kitsnet/score-vision-demo/actions/runs/48370016796) · [PR #25](https://github.com/kitsnet/score-vision-demo/pull/25) · [CI trust decision and experiment](../ci-trust-model.md)

## QNX status publication

An earlier production run for PR #26 validated `849826f4`. GitHub regenerated the merge commit with the same parents and tree, leaving the required status attached to the earlier SHA. The isolated GitHub marker experiments reproduced regeneration and verified strict protection with a head status, native checks, base updates and a reviewed fork head. [Earlier QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/48527648991) · [Marker evidence](../ci-trust-model.md#required-check-marker-experiments)

[PR #27](https://github.com/kitsnet/score-vision-demo/pull/27) moved `qnx/validation` to the verified PR head. A [one-time metadata-only publisher](https://github.com/kitsnet/score-vision-demo/actions/runs/48565423453) reported the rollout PR’s own validation result while strict branch protection and all five required checks stayed in force. The temporary publisher branch was retired after merge. The `Hackathon-2026` tag preserves the [procedure](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/docs/qnx-status-rollout.md), [publisher template](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/docs/ci/qnx-status-bootstrap.yml) and [publisher tests](https://github.com/kitsnet/score-vision-demo/blob/Hackathon-2026/.github/ci/test_qnx_status_bootstrap.py).

PR #26 then passed the four Linux checks in run `48569765710` and automatic QNX validation in run `48569765721`. The QNX run published a successful `qnx/validation` status on the verified PR head `3ca5b640`. PR #26 merged with all five checks required. [Linux run](https://github.com/kitsnet/score-vision-demo/actions/runs/48569765710) · [Automatic QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/48569765721) · [PR #26](https://github.com/kitsnet/score-vision-demo/pull/26)

## CI runner time and validation

The December 4 hosted PR #14 baseline used 30m 37s of aggregate runner time and took 18m 29s elapsed. The updated Linux build and standalone test reused one Bazel output base locally. The standalone invocation took 5.9 s after the application and Logging build and exercised genuine LoLa shared memory. The managed bundle build reused 701 actions. Managed crash recovery, bounded initialization failure and Alive Supervision passed using genuine LoLa in an Ubuntu 24.04 container. The managed crash run also decoded multicast DLTv1 from all four roles. The matcher, manifest, and all three formatting checks passed locally with the standalone clang-format 22.1.8 package. The 47 CI policy tests passed, including large and mixed candidate diffs, renames, file modes, and symlinks.

At the time of this comparison, the updated workflow triggers, required contexts and runner-minute savings still needed hosted verification from `main`. [Hosted baseline and refresh decisions](../ci-caching.md#runner-time-and-cache-refresh-decisions) · [Rollout checks](../../CONTRIBUTING.md#owner-setup-for-branch-protection)

## Private QNX provisioning and Bazel caching

These early cache tests used SDP 8.0.4. The [SDP 8.0.5 migration](qnx-x86_64.md#qnx-sdp-805-migration) records the replacement SDK digest.

The CI provisioning utility deduplicated the then-pinned lockfile's QNX entries and verified and staged the existing 923,703,816-byte SDK archive from a local Bazel repository cache. The unit tests cover metadata, archive validation, fallback, publisher rechecks and maintenance decisions. The introductory hosted candidate passed all four Linux checks and the five uncached QNX x86_64 KVM integration targets over genuine LoLa. That run used Bazel's authentication fallback, which exposed the QNX Download Center redirect to `support7.qnx.com`. The updated provisioner accepts that QNX origin for the same archive path. The local QNX AArch64 cross-build passed, including the Logging client and DataRouter. [Hosted Linux baseline](https://github.com/kitsnet/score-vision-demo/actions/runs/47078728455) · [Hosted QNX baseline](https://github.com/kitsnet/score-vision-demo/actions/runs/47078728422)

The first hosted x86_64 maintenance run verified the SDK download, then hit an ORAS copy failure and a Bazel build configuration error. The pinned ORAS 1.3.4 reproduced `unknown flag: --registry-config`. The SDK checksum at that revision contains `403`, which the old diagnostic parser could also mistake for an HTTP status on a missing tag. With `--to-registry-config`, a synthetic archive passed digest-only upload to a TLS Distribution registry with authentication enabled. The checksum tag stayed absent until the publisher set it, and fetching the blob by digest restored the original bytes. An anonymous upload was rejected. [First maintenance run](https://github.com/kitsnet/score-vision-demo/actions/runs/47098202265)

The local `bash .github/ci/build.sh qnx-x86_64` maintenance invocation passed with Bazel 8.8.2, a fresh output base and disk cache, and the locked QNX SDP 8.0.4 archive. It built the five QNX integration targets and the Logging client and DataRouter. A build with the runtime configuration in a separate output base reused all 1,333 cached subprocess actions. The three IFS images, Logging client and DataRouter were byte-identical across the two output bases. That cache probe filtered out QEMU execution.

After local KVM access was restored, the uncached preflight passed. The x86_64 runtime command passed standalone restart, managed lifecycle recovery, autonomous deployment and autonomous supervision over genuine LoLa. The initialization-failure test reached bounded recovery but failed its single-readiness assertion because Launch Manager stopped and relaunched Camera during startup. The failure reproduced on a focused rerun and on the `main` baseline at `d08fdea` with a byte-identical lifecycle IFS.

Initial GHCR publication using the repository token, a cross-architecture GHCR read and fresh-runner cache performance measurements required the trusted workflows on `main`. [Hosted cache measurements](../ci-caching.md#runner-time-and-cache-refresh-decisions)

## Pull request and CI workflow

| GitHub-hosted workflow | Transport | Verification before the trigger change |
| --- | --- | --- |
| Linux x86_64 | Typed `mw::com` over LoLa for integration | Matcher and formatting, all application builds, standalone LoLa restart, and managed lifecycle recovery passed. [Linux run](https://github.com/kitsnet/score-vision-demo/actions/runs/46685351804) |
| Licensed QNX 8 x86_64 QEMU / ITF with KVM | Typed `mw::com` over LoLa | Runner license and SDK provisioning, standalone LoLa restart, normal lifecycle recovery and bounded initialization failure passed. The same run cross-built the AArch64 lifecycle binaries and compiled configuration. [QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/46706742789) |

An intermittent Launch Manager shutdown abort was previously observed under TCG. The existing assertion that Launch Manager exits successfully on shutdown remains in the test. The trigger change kept the QNX SDP, S-CORE modules and lockfile pins in place.

The original pre-merge QNX workflow wrote `qnx/validation` to the tested synthetic merge SHA. Linux and internal QNX validation ran before merge, and fork PRs used a maintainer-dispatched QNX run from `main`. Both workflows still allow manual regression runs. [Test configuration](../testing.md#github-actions-qnx-ci) · [Owner setup and rollout](../../CONTRIBUTING.md#owner-setup-for-branch-protection)

On the first internal PR run after the trigger change, Actions resolved the prospective merge SHA and published `qnx/validation` as pending there. The SDK download connection timed out before the build and tests. The reporting job published failure on the same merge SHA. [QNX PR run, first attempt](https://github.com/kitsnet/score-vision-demo/actions/runs/46719299559/attempts/1)

GitHub returned HTTP 403 for the `main` branch-protection endpoint on the private plan at the time. Private fork PR workflows, secret forwarding and write tokens were disabled. Fork execution and merge enforcement still needed hosted verification at that stage. See the [subsequent public rollout](#public-release-ci-rollout).
