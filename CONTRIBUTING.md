# Contributing

1. Start from the latest `main` and make one logical change on a dedicated branch.
2. Keep the change scoped to that task and preserve unrelated work.
3. Run the relevant Bazel tests and formatting checks locally. Record the commands and actual results in the pull request.
4. Open a pull request against `main` using the checklist in the pull request template.
5. Wait for required CI checks and maintainer approval. Do not merge without maintainer approval or bypass failing checks.

## QNX verification

Licensed QNX CI runs on pushes to `main` and when a maintainer manually dispatches the QNX workflow on a trusted branch. For a reviewed contribution from an external fork, a maintainer should inspect the exact commit, bring the reviewed changes onto a maintainer-controlled branch, then manually run **QNX CI** against that branch. The workflow never runs QNX code from an external `pull_request` event.

The repository's GitHub Actions environment named `ci` must contain these environment secrets:

- `SCORE_QNX_LICENSE`: Base64-encoded contents of the QNX client license file.
- `SCORE_QNX_USER`: myQNX account username used to download the SDK.
- `SCORE_QNX_PASSWORD`: myQNX account password used to download the SDK.

The license action writes the decoded license file for the job and removes it at job completion. The Bazel toolchain downloads the pinned SDP directly from QNX using `third_party/qnx_credential_helper.py`. No floating license server is used.

The QNX workflow always provides a runner-local Bazel `--distdir`. If a maintainer later arranges an authenticated way to put the matching SDK archive in that directory before the Bazel steps, Bazel can use it without changing the build commands. Do not put that archive in a GitHub Actions cache or public artifact.

## Branch protection recommendation

When branch protection is configured, require the Linux CI checks **Matcher and formatting**, **Build all applications**, **Standalone LoLa restart**, and **Lifecycle managed recovery** on `main`; prevent force pushes; and allow squash merging. Do not require QNX CI for fork pull requests because it is intentionally not triggered for them. The project currently has one human maintainer, so independent human review is not required.
