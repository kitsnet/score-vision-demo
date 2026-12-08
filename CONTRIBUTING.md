# Contributing

1. Start from the latest `main` and make one logical change on a dedicated branch.
2. Keep the change scoped to that task and preserve unrelated work.
3. Run the relevant Bazel tests and formatting checks locally. Record the commands and actual results in the pull request.
4. Open a pull request against `main` using the checklist in the pull request template.
5. Wait for the four Linux checks and `qnx/validation` to pass for the current merge candidate. The maintainer reviews the PR before merging.

## Pre-merge CI

| Event | Linux CI | QNX x86_64 validation |
| --- | --- | --- |
| Push to a branch without an open PR | — | — |
| Open, reopen, or update a draft PR against `main` | CI policy unit tests | Deferred |
| Open, reopen, mark ready, or update a ready same-repository PR | Automatic | Automatic |
| Open, reopen, mark ready, or update a ready fork PR | After maintainer approval of the reviewed revision | Pending maintainer review and dispatch |
| Merge into `main` | — | — |
| Manual regression | Available on a selected branch with both PR inputs blank | Available on `main`, with both PR inputs blank |

PR validation pins GitHub's prospective merge commit. `qnx/validation` is a commit status on that SHA. Pending means validation is running, waiting for a maintainer, or stopped before publishing a result. Success records either the QNX x86_64 build and all five KVM runtime tests or the trusted documentation-only decision. A manual regression on `main` reports its own result in Actions.

Ready PRs qualify for documentation-only validation when the complete candidate diff changes only regular, non-executable `README.md`, `CONTRIBUTING.md`, or Markdown pages directly under `docs/` with letters, digits, hyphens, and underscores in their names. Both sides of a rename count. CI still runs its lightweight policy tests, and a fork still needs maintainer review and QNX dispatch. An ambiguous diff or any change to source, policy, build inputs, or workflows requires the full checks.

A new PR head or a new revision of `main` changes the merge candidate. Update the PR branch with current `main` when GitHub reports it is behind, then let Linux and internal QNX CI run for the new head. For a fork, review the new head before dispatching QNX again. If a candidate is missing because the PR has conflicts, resolve them first. If you retarget an existing PR to `main`, reopen it or push an update to trigger CI.

## Maintainer validation of PRs

1. Review the exact PR head you intend to run. Copy its full SHA from the PR's **Commits** tab or get it with `gh pr view 42 --json headRefOid --jq .headRefOid`. Confirm that the SHA belongs to the revision you reviewed before dispatching.
2. Select **main** when dispatching **Linux CI** or **QNX CI** with a PR number and reviewed SHA. Both validate the current merge candidate, including for a draft. The Linux dispatch runs the full suite and publishes results in Actions. The ready PR still receives its native required Linux checks. For QNX on a ready documentation-only PR, select **Run QNX build and KVM tests even for documentation-only changes** to request the full suite.
3. Follow the run linked from `qnx/validation`. If the reviewed SHA is stale, review the new revision. For a transient failure on the same candidate, dispatch again with the same inputs, or choose **Re-run all jobs** so the QNX attempt owns its pending status. Linux jobs can be retried with **Re-run failed jobs** while their original candidate is current.

```bash
gh workflow run linux.yml --ref main \
    -f pr_number=42 \
    -f commit_sha="$REVIEWED_SHA"

gh workflow run qnx.yml --ref main \
    -f pr_number=42 \
    -f commit_sha="$REVIEWED_SHA" \
    -f force_full=true
```

For an ordinary QNX regression, select `main` and leave both fields blank, or run `gh workflow run qnx.yml --ref main`.

## Optional QNX AArch64 Build

Maintainers should run this check before merging changes to architecture-sensitive code, QNX toolchains, dependencies, BSP integration or AArch64-specific functionality. Ordinary PRs require the Linux checks and `qnx/validation`.

Open **Actions → QNX AArch64 Build → Run workflow** and select **main**. Leave both inputs blank to build the main commit selected at dispatch. To build a PR candidate, review its full change as for a QNX fork dispatch and give the PR number and exact reviewed head SHA. Both internal and fork PRs are supported. The shared resolver pins the synthetic merge commit after verifying its parents against the current main base and the reviewed head.

```bash
gh workflow run qnx-aarch64.yml --ref main
gh workflow run qnx-aarch64.yml --ref main -f pr_number=42 -f commit_sha="$REVIEWED_SHA"
```

The **Record the build commit** step prints the exact checked-out SHA. Use that SHA when recording the Actions result. For a PR whose head or base changes, dispatch a fresh run for the new candidate. The workflow reports its build result in Actions independently of `qnx/validation`. A successful payload cross-build can report an IFS skip if the licensed BCM2712 PCI package is unavailable. Before rollout, use the local [payload build](docs/testing.md#qnx-aarch64-build-on-demand) and [Pi 5 image build](deploy/qnx/rpi5/README.md#bsp-and-sdk). [GitHub workflow dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)

## Credentials and trust

Keep repository write access with maintainers trusted to run code with licensed resources. Select **Require approval for all external contributors** for public forks. Before approving a workflow run, review the entire candidate including workflows, local actions, tests, build scripts, Bazel extensions, dependency changes and other executable inputs. Approval may give even a Linux workflow access to eligible base caches and private GHCR packages. Review new revisions before approving their runs. Explicit QNX dispatch from `main` remains a separate decision for an external PR. [CI trust model and evidence](docs/ci-trust-model.md)

The native Linux PR workflow comes from the merge candidate. Keep ordinary tokens read-only and fork write-token or secret forwarding disabled. The Linux applications have unprivileged identities. The managed integration test harness uses sudo on disposable GitHub-hosted runners to verify the credential transitions and recovery. [GitHub Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)

Licensed jobs require the approved repository and its matching `QNX_LICENSED_CI` visibility mode. Keep `SCORE_QNX_LICENSE`, `SCORE_QNX_USER` and `SCORE_QNX_PASSWORD` in the main-restricted `ci` environment for validation and `sdk-publish` for trusted publishing and seeding. The license secret contains the base64-encoded activated QNX client license. Publisher, status and candidate build jobs have distinct permissions. The build downloads and stages the verified SDK with trusted code before checking out the candidate. The compiler license and SDK remain available during candidate execution. [SDK provisioning and cache policy](docs/ci-caching.md) · [Owner publication checklist](docs/publication.md)

## Owner setup for branch protection

In **Settings → Branches**, add a protection rule for `main` when the repository plan supports enforcement. This project’s private GitHub Free plan did not expose enforcement. Apply and verify protection as soon as the repository is public, before allowing merges. A ruleset with the equivalent requirements is also suitable.

- Enable **Require a pull request before merging** with zero required approving reviews while the project has one human maintainer.
- Enable **Require status checks to pass before merging** and **Require branches to be up to date before merging**. Select **Matcher and formatting**, **Build all applications**, **Standalone LoLa restart**, **Lifecycle managed recovery**, and **qnx/validation**. Select GitHub Actions as the expected source where GitHub offers it. Use the commit status `qnx/validation` as the QNX gate and leave the AArch64 workflow optional.
- Keep force pushes and branch deletions disallowed. Enable **Do not allow bypassing the above settings** or keep the ruleset bypass list empty.
- Under **Settings → General → Pull Requests**, enable **Allow squash merging**.

GitHub can evaluate statuses on the prospective merge commit and falls back to the head when the merge commit has no status. This project publishes `qnx/validation` only on the tested merge SHA, so a head or base update needs a fresh result. The native Linux checks are listed on the PR head by the API, even though the jobs test the merge candidate. The head-only view from `gh pr checks` may omit the QNX status. To inspect that status directly, run the following from the repository. [GitHub required status semantics](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/troubleshooting-required-status-checks)

```bash
merge_sha=$(gh api 'repos/{owner}/{repo}/git/ref/pull/42/merge' --jq '.object.sha')
gh api "repos/{owner}/{repo}/commits/$merge_sha/status" \
    --jq '.statuses[] | select(.context == "qnx/validation")'
```

The trusted QNX workflow and the documentation classifier take effect from `main`. On rollout, exercise draft pushes, manual dispatch, ready-for-review, a superseding push, a documentation-only candidate, and a mixed candidate. Use a disposable fork PR to verify that QNX waits, rejects a stale head SHA, and posts a reviewed result only for `refs/pull/<number>/merge`. Confirm the merge box blocks a pending or stale candidate and accepts a current candidate with all five required checks satisfied. [GitHub workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
