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
| Open, reopen, or push to a same-repository PR against `main` | Automatic | Automatic |
| Open, reopen, or push to a fork PR against `main` | Automatic, subject to GitHub's fork workflow approval policy | Pending maintainer validation |
| Merge into `main` | — | — |
| Manual regression | Available on a selected branch | Available on `main`, with both inputs blank |

PR validation tests GitHub's prospective merge commit. `qnx/validation` is a commit status on that SHA. Pending means validation is running, waiting for a maintainer, or stopped before publishing a result. Failure links to a QNX run that failed. Success means the QNX x86_64 build and all five KVM runtime integration tests passed for that candidate. A skipped QNX job or a manual regression run cannot satisfy the gate.

A new PR head or a new revision of `main` changes the merge candidate. Update the PR branch with current `main` when GitHub reports it is behind, then let Linux and internal QNX CI run for the new head. For a fork, review the new head before dispatching QNX again. If a candidate is missing because the PR has conflicts, resolve them first. If you retarget an existing PR to `main`, reopen it or push an update to trigger CI.

## Maintainer validation of fork PRs

1. Review the exact PR head you intend to run. Copy its full SHA from the PR's **Commits** tab or get it with `gh pr view 42 --json headRefOid --jq .headRefOid`. Confirm that the SHA belongs to the revision you reviewed before dispatching.
2. In GitHub, open **Actions → QNX CI → Run workflow**, select **main**, enter the PR number and reviewed SHA, and select **Run workflow**. The workflow verifies the current PR head and main revision through GitHub's API, then checks out the pinned merge candidate in the QNX job.
3. Follow the run linked from `qnx/validation`. If the reviewed SHA is stale, review the new revision. For a transient failure on the same candidate, dispatch again with the same inputs. For internal QNX failures, choose **Re-run all jobs** so the new attempt publishes its own pending status. Linux jobs can be retried with **Re-run failed jobs** while their original candidate is current.

```bash
gh workflow run qnx.yml --ref main \
    -f pr_number=42 \
    -f commit_sha="$REVIEWED_SHA"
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

Write access to the repository is part of the CI trust boundary. Internal Linux workflow definitions come from the PR merge commit. Internal QNX validation uses the base-branch workflow and executes the pinned candidate only in the build job. Restrict write access to people trusted with the QNX credentials and status gate. Keep fork PR workflows read-only and keep secret forwarding to fork PR workflows disabled in the repository and organization Actions settings.

To run Linux CI for fork PRs while the repository is private, enable **Run workflows from fork pull requests** in **Settings → Actions → General** where supported. Leave **Send write tokens to workflows from pull requests** and **Send secrets and variables to workflows from pull requests** disabled. For public forks, GitHub may require an initial Actions approval depending on the repository policy. [GitHub fork workflow settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository#enabling-workflows-for-forks-of-private-repositories)

Dispatching a fork PR for QNX means the maintainer trusts the exact revision to run with licensed resources and download credentials. Review the full change. Bazel repository and build rules, test scripts, compiler wrappers, and dependencies can all run commands or read the execution environment. Reviewing workflow YAML alone is insufficient. Environment approval controls when a job receives secrets and provides no runtime isolation.

Keep the compiler license and myQNX download credentials in the `ci` Actions environment. For the manually dispatched Software Center seed, also configure all three values in the main-restricted `sdk-publish` environment. [Seed setup](docs/ci-caching.md#seed-the-shared-qnx-sdp-805-archive)

| Secret | Value |
| --- | --- |
| `SCORE_QNX_LICENSE` | Base64-encoded QNX client license file contents |
| `SCORE_QNX_USER` | myQNX SDK download account |
| `SCORE_QNX_PASSWORD` | myQNX SDK download password |

The mandatory x86_64 build and test job and the manual AArch64 build job use that environment. The pinned setup action provisions the license and authentication immediately before the licensed Bazel work. Both jobs use the same credential helper for the pinned SDK download. The shared resolver uses a read-only token and runs without a checkout. The AArch64 workflow is dispatched from main, so its workflow definition and resolver come from the maintainer-controlled dispatch commit. Keep license files and credentials out of the registry, logs, artifacts and caches. The private GHCR package holds checksum-addressed SDK archives. Only trusted main maintenance publishes Bazel snapshots. [SDK provisioning and cache policy](docs/ci-caching.md)

For a public repository, consider selected deployment refs `main` and `refs/pull/*/merge` for `ci` where supported. The latter is needed for automatic internal PR runs and also matches fork merge refs, so GitHub's fork secret restriction remains essential. Required environment reviewers can add a checkpoint, but they would also hold internal QNX runs for approval. Keep reviewers optional while internal validation must run automatically, and keep the maintainer review before a manual fork dispatch. [GitHub environment rules](https://docs.github.com/en/actions/reference/workflows-and-actions/deployments-and-environments#deployment-branches-and-tags)

## Owner setup for branch protection

In **Settings → Branches**, add a protection rule for `main` when the repository plan supports enforcement. A ruleset with the equivalent requirements is also suitable.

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

For the first rollout, the maintainer should review and verify the introductory PR with its available checks before squash merging it. GitHub requires the workflow on the default branch for manual dispatch and the trusted fork announcement. After rollout, exercise a disposable fork PR against `main` without merging it. Confirm Linux runs, QNX waits, a stale SHA fails, and a reviewed dispatch posts `qnx/validation` on the same SHA as `refs/pull/<number>/merge`. Once the contexts have recent successful runs, enable the required checks and verify that the merge box blocks pending or stale candidates and accepts a current candidate with all five checks green. [GitHub workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)
