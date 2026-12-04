# QNX SDK provisioning and Bazel caches

## Private SDK storage

Both QNX workflows and cache maintenance derive SDK URLs, filenames and SHA-256 digests from the candidate's `MODULE.bazel.lock`. Both architectures use the same SDP 8.0.5 Software Center archive as one OCI layer at `ghcr.io/kitsnet/qnx-sdp:sha256-<checksum>`. The package retains older revisions, including the official 8.0.4 Download Center archive. License files, credentials, extracted installations and built images stay out of the package. [Archive recipe](qnx-sdp.md#recreate-the-local-sdk-archive)

The normal publisher receives only the candidate lockfile through the GitHub API. It runs the workflow revision's provisioning code from `main` and validates the expected repository rule. Official archives use HTTPS Download Center paths and may redirect to the same archive path on `support7.qnx.com`. The shared Software Center SDK uses the blob URL in this project's private GHCR package with the locked digest and `tar.gz` format. Jobs that might publish the same checksum share a concurrency group, queue without canceling a running publisher and check the tag inside that group. Jobs for different checksums may publish concurrently. A valid existing artifact is reused. If GHCR denies the lookup after login, the publisher can initialize the package by copying from a local OCI layout to an immutable manifest digest. ORAS uses `--to-registry-config` for that copy. The publisher sets the checksum tag only after resolving it again and confirming it is absent. It leaves an inconsistent registry manifest for the maintainer to investigate.

The AArch64 workflow also stages the locked BCM2712 PCI hardware package for Raspberry Pi 5 through this path. The provisioner allows its Download Center request to redirect to the same package filename under product 83421 on `fusion.qnx.com`. The job requires an entitled account or a verified private GHCR copy of the original archive. The trusted publisher can publish that archive after the provisioning change reaches `main`. [Raspberry Pi 5 inputs](../deploy/qnx/rpi5/README.md#bsp-and-sdk)

A QNX build checks its repository cache and distdir for a verified archive first. It checks the registry manifest and fetches the expected OCI blob by digest, verifies the archive bytes and stages them under the filename from the lockfile. For official archives, a registry miss or failure falls back to a bounded myQNX download. Bazel's credential helper remains available if that staging fails. For the shared SDK, staging requires a verified local copy or private GHCR layer and fails before Bazel if both are unavailable. All CI builds enforce `--lockfile_mode=error`. [QNX SDK storage guidance](https://qnx.software/en/blog/2026/setting-up-qnx-build-pipelines-in-open-source-repositories)

## GitHub setup

- Keep `ghcr.io/kitsnet/qnx-sdp` private. If GHCR already has this package, grant this repository Actions access in package settings. Verify the repository link and visibility after the first publish. The workflow links its source repository through the OCI annotation.
- The normal publisher defaults to the existing `ci` environment and uses its myQNX download credentials. The optional `QNX_SDK_PUBLISH_ENV` repository variable selects a separate environment for that publisher. It requires the two myQNX secrets. Environment review rules would also apply to automatic publications through the selected environment.
- Retain the three existing `ci` environment secrets and license provisioning. QNX build jobs use `contents: read` and `packages: read`. The publisher jobs receive `packages: write`. Cache maintenance build jobs also use `actions: write` to remove verified superseded snapshots. Status jobs have separate permissions. [CI credentials](../CONTRIBUTING.md#credentials-and-trust)
- On the private repository the workflow uses `GITHUB_TOKEN` for GHCR by default. To switch to separately scoped credential(s), set the repository variable `QNX_GHCR_USE_REPOSITORY_TOKEN=false`, and set the environment variable `QNX_GHCR_USERNAME` and secret `QNX_GHCR_TOKEN` separately in `ci` and `sdk-publish` after enabling the separate publisher environment. Use a reader credential in `ci` and a publisher credential in `sdk-publish`. The credential must support OCI registry login and the designated package. The default private-repository path requires no PAT. [GHCR authentication and package access](https://docs.github.com/en/packages/working-with-a-github-packages-registry/working-with-the-container-registry)

## Seed the shared QNX SDP 8.0.5 archive

The seed workflow uses the trusted `main` revision and has no dispatch inputs. It checks the prepared tag under the existing per-digest concurrency group before installing Software Center. It uses the repository `GITHUB_TOKEN` for registry operations and passes the myQNX credentials and activated license only to the generation step. [Seed workflow](../.github/workflows/qnx-sdk-seed.yml)

1. In **Settings → Environments → New environment**, create `sdk-publish`. Under **Deployment branches and tags**, select **Selected branches and tags**, then **Add deployment branch or tag rule**. Select **Branch** and enter `main`. Add only that rule. [GitHub environment setup](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)
2. Under **Environment secrets** in `sdk-publish`, add `SCORE_QNX_USER` and `SCORE_QNX_PASSWORD` for the entitled myQNX account and `SCORE_QNX_LICENSE` with the base64-encoded contents of its activated QNX client license file. Use the same values as `ci` if that entitlement covers the 8.0.5 patch set, hosted runner installation and private GHCR storage. Add the values from the original secure source, since GitHub only lists existing secret names. The CLI equivalent for the license is `base64 -w0 < "$HOME/.qnx/license/licenses" | gh secret set SCORE_QNX_LICENSE --env sdk-publish --repo kitsnet/score-vision-demo`. Keep `ci` and the existing publisher variables as configured. [QNX license setup](https://github.com/eclipse-score/qnx_sdp/blob/b134b60dac6c0e057a793d89c0b5b7c473e196bb/docs/license-and-credentials.md)
3. Open the existing `qnx-sdp` container package, then **Package settings → Manage Actions access**. Add `kitsnet/score-vision-demo` if missing. Give that repository the **Write** role if its current role is **Read**. Existing **Write** or **Admin** access is sufficient. Keep the package private. The workflow supplies job-level token scopes, so repository-wide workflow permission defaults can stay as configured. [GitHub package Actions access](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility#github-actions-access-for-packages-scoped-to-personal-accounts)
4. Open **Actions → Seed private QNX SDP 8.0.5 → Run workflow**, select `main`, and run it. The CLI equivalent is `gh workflow run qnx-sdk-seed.yml --ref main --repo kitsnet/score-vision-demo`. Check that the run verifies the registry manifest for the pinned SDK. [GitHub manual dispatch](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#workflow_dispatch)

The publisher pins QNX Software Center 2.0.4 from Download Center item 79441 and authenticates that download with the existing myQNX helper. It uses the S-CORE recipe at `b134b60dac6c0e057a793d89c0b5b7c473e196bb`, including the `com.qnx.qnx800.patchset805/8.0.5.00390T202606231321L` patch set, its pinned QEMU virt, virtio block and `libqnxnoexcept` packages, and its Bazel descriptor. It packs `qnx_sdp_805/BUILD.bazel`, `host` and `target` with GNU tar 1.35 and gzip 1.12, then checks SHA-256 `a5cbeb787306436900f94b04110cbcf25575a0d96a8e5cba7a17b47dd8a494fe` before any upload. [Pinned recipe](https://github.com/eclipse-score/qnx_sdp/tree/b134b60dac6c0e057a793d89c0b5b7c473e196bb) · [Generation and publication code](../.github/ci/seed_qnx_sdk.py)

The runner requires 8 GiB free before installation and 3 GiB free before packing, including room for a possible local OCI layout. The job allows 50 minutes for installation, packing and upload. The archive is 1,429,296,124 bytes. Software Center output is discarded and the temporary license, installation and archive stay on the runner. A checksum mismatch stops publication. The hosted seed reproduced the expected digest and published it using the repository token. [Successful seed run](https://github.com/kitsnet/score-vision-demo/actions/runs/47409459433) · [GitHub hosted runner specifications](https://docs.github.com/en/actions/reference/runners/github-hosted-runners#standard-github-hosted-runners-for-private-repositories)

## Cache access and maintenance

| Run | Persistent Bazel cache access |
| --- | --- |
| Internal PR | Restore from the dedicated family. |
| Approved external QNX validation or external Linux PR | Cache mode `none`. Bazel still has an ephemeral repository cache. |
| Main regression or optional AArch64 main build | Restore only. |
| Main cache maintenance | Restore as requested and publish after successful compilation. |

Only maintenance publishes shared snapshots. Ordinary `pull_request` snapshots would be scoped to that merge ref. Internal QNX validation runs from a base-branch workflow with an explicit read-only cache limit. The workflows use GitHub's repository IDs and the resolver's verified PR metadata to identify external PRs. Bazelisk has a separate cache enabled during maintenance.

Linux x86_64, QNX x86_64 and QNX AArch64 each have a repository cache and action disk cache. Separate repository snapshots avoid merging competing dependency downloads. Snapshot keys include the runner OS generation, host architecture, build configuration, Bazel version and a schema revision. A new run and attempt generate a unique key within that family. The caches contain only the dedicated Bazel download and disk cache paths. Output bases, extracted external repositories and Bazel server state stay on the runner. Known QNX SDK archives are removed from the QNX repository cache before publication because GHCR already stores them. If SDK metadata is unsupported, the QNX repository snapshot is skipped.

The starting budget is about 2 GB of disk cache and at most 650 MB of repository cache per configuration. Bazel 8.8.2 collects old disk entries after five seconds of idle time, using a 14-day age limit and a 1950 MiB size target. Maintenance gives the asynchronous collector a 15-second idle window, stops Bazel, trims completed repository downloads, and skips publishing snapshots still over their limits. Actions stores compressed snapshots. The budget leaves room within GitHub's default 10 GB for a replacement and ordinary Bazelisk use, subject to other repository caches and GitHub's eviction policy. No storage setting is changed.

Dispatch **Maintain Bazel caches** from `main` for the family that needs refreshing. The default is `linux-x86_64`. Select `all` explicitly when all three families justify the cost. The dispatch offers these operations.

| Operation | Restore repository | Restore disk |
| --- | --- | --- |
| `update` | Yes | Yes |
| `recreate-disk` | Yes | No |
| `recreate-all` | No | No |

Maintenance compiles the corresponding validation targets. The workflows serialize maintenance, and the `all` run publishes one configuration at a time to leave space for the preceding snapshots. Cleanup is limited to the matching cache family on `refs/heads/main` and happens only after the new upload appears in the cache API. A failed compile, failed cache upload or oversized snapshot leaves cleanup disabled for that snapshot. Registry artifacts remain available through all maintenance operations. The QNX runtime regression remains a separate check.

To run the x86_64 maintenance build locally, set `RUNNER_TEMP` to a directory containing the staged SDK in `qnx-distdir`.

```bash
RUNNER_TEMP=/path/to/sdk-work bash .github/ci/build.sh qnx-x86_64
```

The maintenance command uses `bazel build --config=qnx-x86_64`. Runtime validation uses `bazel test --config=itf-qnx-x86_64`, which inherits the same platform and toolchains. Both CI paths use the same targets, Logging settings and `vision_logging=remote-diagnostic` so the runtime build can reuse the compiled outputs from the disk cache.

## Before changing repository visibility

1. Set the repository variable `QNX_PERSISTENT_CACHE=false`. The workflows also disable QNX persistence when the repository is public.
2. While the repository is still private, list and delete all QNX-containing cache entries across every ref, including snapshots from older workflows or alternate prefixes. Inspect the entries before deleting them. For the current cache namespace use `gh cache list --repo kitsnet/score-vision-demo --key vision-bazel-v1-ubuntu24-X64-qnx- --limit 100`, then `gh cache delete <cache-id> --repo kitsnet/score-vision-demo` for each entry. Repeat until the list is empty.
3. Migrate to separately scoped GHCR credentials and remove the public repository's Actions access to the private package. Review package visibility and repository permission inheritance. Keep fork secret and write-token forwarding disabled, and verify licensed jobs still require trusted inputs and environment gating. [GHCR access controls](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility)
4. Verify a fresh untrusted workflow cannot read QNX packages or QNX-containing caches before proceeding. Our external jobs' cache mode only applies to those jobs. A public fork can propose arbitrary workflows that can read accessible base-branch caches. [GitHub cache access restrictions](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#restrictions-for-accessing-a-cache)

## Runner time and cache refresh decisions

Aggregate time sums each started job's duration, including setup and teardown. Elapsed time spans workflow start through completion, including the waits between jobs. Use aggregate time when evaluating savings, and round each job up separately for a billing estimate. [GitHub runner billing](https://docs.github.com/en/billing/reference/actions-runner-pricing)

| Hosted run on December 3–4, 2026 | Aggregate runner time | Elapsed |
| --- | ---: | ---: |
| PR #14 Linux | 12m 21s | 6m 05s |
| PR #14 QNX including the redundant resolver run | 18m 16s | 18m 29s |
| PR #14 complete validation | **30m 37s** | **18m 29s** |
| PR #15 complete validation with an 8.0.4 cache | 24m 19s | 11m 14s |
| Superseded Linux candidate, canceled | 18m 12s | 4m 37s |
| Maintain all three cache families | 39m 26s | 39m 26s |

PR #14's aggregate corresponds to an estimated 39 rounded job-minutes. The Linux app, standalone, and managed jobs consumed 89 s, 97 s, and 194 s of runner time respectively. They restored the same cache family. PR #15's formatting invocation took 243.6 s with a 0.40 s critical path. The Linux snapshot omitted the 1.9 GB LLVM archive, so each fresh format runner downloaded and extracted it before executing the three checks. Linux validation now uses the 1.84 MB standalone formatter package, shares a Bazel output base between app and integration steps, and retains the two required integration contexts through short result jobs. QNX runs alongside Linux. A Linux-only speedup can cut aggregate time even when QNX still sets PR elapsed time. [PR #14 Linux](https://github.com/kitsnet/score-vision-demo/actions/runs/47411702738) · [PR #14 QNX](https://github.com/kitsnet/score-vision-demo/actions/runs/47411702420) · [Redundant resolver](https://github.com/kitsnet/score-vision-demo/actions/runs/47411702532) · [PR #15 Linux](https://github.com/kitsnet/score-vision-demo/actions/runs/47403883175) · [PR #15 QNX](https://github.com/kitsnet/score-vision-demo/actions/runs/47403883472) · [Canceled Linux run](https://github.com/kitsnet/score-vision-demo/actions/runs/47078015290) · [All-family maintenance](https://github.com/kitsnet/score-vision-demo/actions/runs/47134354605)

For a candidate with PR #14's workload, project about 25 aggregate runner-minutes after removing roughly four minutes of formatter provisioning and about two minutes of duplicate Linux setup and standalone dependency analysis. The Linux resolver and short result jobs offset some of that saving. The QNX workload still sets the elapsed time. A draft revision uses one lightweight runner job. A proven internal documentation-only candidate uses two lightweight Linux jobs and three QNX metadata and status jobs. These are projections until the updated workflows run on hosted runners.

Refresh a family when its expected number of eligible runs times the runner minutes saved per run exceeds the refresh cost. Use the difference between stale and refreshed runs for the same workload when available. Check the restored key, transfer and save times, disk cache action hits and total job time. A restored key alone says little about reuse. Drafts, documentation-only candidates and cache-disabled fork runs do not repay a refresh. Default Actions cache retention is seven days since last access, so avoid warming an inactive family on a calendar. [GitHub cache retention](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#usage-limits-and-eviction-policy)

| Family | What the recent runs show | Refresh decision |
| --- | --- | --- |
| Linux x86_64 | Cold maintenance spent 16m 48s. An older cold Linux run used 31m 39s aggregate and 11m 08s elapsed. Recent warm runs used 12–14m aggregate and about 6m elapsed. Those comparisons include the prior three-runner build layout. | Keep restoring the current family. On eviction or a material compiler, Bazel or dependency change, measure the new combined job and refresh when the next ready PRs will repay it. One or two runs were enough with the old layout. The single output base reduces that advantage. |
| QNX x86_64 | A cold 8.0.4 seed with SDK publication cost 22m 07s aggregate and 27m 39s elapsed. The next warm runtime regression used 9m 05s aggregate and 9m 25s elapsed, with 1,333 disk cache hits. The 8.0.5 PR restored the old snapshot but got only 69 disk cache hits and its build/test step took 14m 56s versus 6m 03s on the warm 8.0.4 regression. A warm maintenance rebuild cost 4m 53s before shared publisher overhead. | An SDK or toolchain change can justify refreshing for several upcoming ready internal PRs. At roughly 9m potential savings per run and roughly 20–22m to rebuild cold, plan for at least three eligible runs and check the first warm 8.0.5 result. Leave a healthy family alone while hits stay high. |
| QNX AArch64 | Maintenance spent 17m 31s on the family before shared publisher overhead. The cold dispatch took 17m 01s aggregate and 17m 20s elapsed. The next warm dispatch took 8m 27s aggregate and 8m 33s elapsed, including new Pi package work. | Keep on demand. A dedicated refresh pays back after about three comparable builds within the retention window. Use it for a series of board or toolchain changes. |

[Cold Linux](https://github.com/kitsnet/score-vision-demo/actions/runs/47078728455) · [Cold x86_64 seed](https://github.com/kitsnet/score-vision-demo/actions/runs/47119558834) · [Warm x86_64 regression](https://github.com/kitsnet/score-vision-demo/actions/runs/47125926306) · [Cold AArch64](https://github.com/kitsnet/score-vision-demo/actions/runs/47129735447) · [Warm AArch64 with Pi IFS](https://github.com/kitsnet/score-vision-demo/actions/runs/47348423666)

After rollout, record the same job totals and elapsed times for a ready internal PR and its draft and documentation-only runs. Keep 8.0.4 registry artifacts available through 8.0.5 cache verification.

## Troubleshooting

- For GHCR access errors, check package Actions access, environment credentials, and token scope. ORAS failures report the command, exit code and recognized details such as an HTTP status or connection error. Logs omit registry response bodies, URLs and headers from ORAS stderr. A lookup warning followed by an authenticated QNX transfer indicates a fallback. Check for an existing tag and compare the manifest's layer digest with the lockfile before any manual registry repair.
- For direct download errors, verify the myQNX entitlement and sign in to accept the Download Center Usage Policy if prompted. An HTML login or agreement response fails archive verification. The job reports auth and transfer failure without printing cookies.
- For cache misses, check the exact configuration, prefix, ref, access mode and retention. For unavailable or oversized snapshots, inspect the warning and sizes before retrying maintenance. If the upload is absent in the cache API, cleanup keeps the old snapshot. [GitHub cache REST API](https://docs.github.com/en/rest/actions/cache)
