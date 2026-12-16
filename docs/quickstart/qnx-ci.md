# Reproduce hosted QNX validation for score-vision-demo

Use the [local virtual QNX walkthrough](virtual-qnx.md) to confirm the toolchain, SDK lock and KVM runtime before enabling hosted validation. This repository's x86_64 validation executes real QNX guests. The separately triggered AArch64 workflow cross-builds the payload and assembles eligible synthetic Pi images. Physical Pi acceptance takes place on the board.

## Prepare trusted inputs and permissions

1. Have the repository owner review the public CI trust model, confirm QNX license terms, and configure the licensed workflow opt-in, credentials and private package permissions. Keep license files and SDK contents out of Git and public artifacts. [Owner checklist](../publication.md) · [Credentials and trust](../../CONTRIBUTING.md#credentials-and-trust)
2. Seed the checksum-addressed SDK from trusted `main` using the pinned recipe. Check the digest against the lock. Candidate builds stage it read-only. Configure cache reuse independently and only for eligible jobs. [SDK seed](../ci-caching.md#seed-the-shared-qnx-sdp-805-archive) · [Cache controls](../ci-caching.md#cache-access-and-maintenance)
3. Configure the four required Linux checks and `qnx/validation` for `main`. Keep the job that writes status separate from licensed candidate execution. [Branch protection and rollout checks](../../CONTRIBUTING.md#owner-setup-for-branch-protection)

## Validate the candidate

Open an internal draft for lightweight policy checks. When you mark the PR ready, the automatic run validates GitHub's prospective merge commit. Check the tested SHA in the resolver log and look for `qnx/validation` on the verified PR **head**. [How CI verifies the candidate](../ci-trust-model.md#trusted-qnx-paths)

For a full validation candidate, check the KVM preflight, all five uncached QNX runtime results and both Logging build outputs. The two autonomous targets boot independently and the manually staged Lifecycle fixture remains separate. [Hosted workload and equivalent local Bazel command](../testing.md#github-actions-qnx-ci)

The trusted classifier can prove a restricted set of Markdown diffs eligible for lightweight validation. Check its exact path and file-mode rules before relying on it. New commits or a new base can change the candidate. Ready fork PRs require the documented maintainer review and dispatch from `main` for the reviewed head. [Pre-merge behavior](../../CONTRIBUTING.md#pre-merge-ci) · [Maintainer dispatch and retries](../../CONTRIBUTING.md#maintainer-validation-of-prs)

Use the [on-demand AArch64 workflow](../../CONTRIBUTING.md#optional-qnx-aarch64-build) when changing an architecture-sensitive input. Record the built SHA and whether IFS assembly ran. Reuse earlier results for unaffected behavior and boot the exact image needed for [physical release acceptance](../testing.md#raspberry-pi-5-release-verification).
