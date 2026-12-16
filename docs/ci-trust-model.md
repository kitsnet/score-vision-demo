# CI trust model for public release

**Decision.** Preserve this repository's Git and PR history and use GitHub-hosted CI. Keep the four Linux checks, hosted QNX x86_64 KVM validation, on-demand AArch64 cross-builds, private checksum-addressed GHCR SDK storage, and the three Bazel cache families. Enable licensed services only after confirming the applicable permissions and completing the [publication checklist](publication.md). [Contribution workflow](../CONTRIBUTING.md#pre-merge-ci) · [SDK and cache configuration](ci-caching.md)

## Execution and access boundaries

| Execution context | Trust decision |
| --- | --- |
| Workflow running in an independent external fork | Runs under the fork's repository identity and cache scope. The project grants the fork no Actions access to the private SDK package. An approval for a base-repository PR run does not grant the fork repository access. |
| Unapproved external `pull_request` workflow in the base repository | Require approval for all external contributors. Review the current revision and workflows waiting for approval before granting execution. |
| Approved external `pull_request` workflow in the base repository | Treat approval as permission to execute the entire candidate in the base repository's context. A candidate can change its workflow and may gain access to eligible base caches and private packages. The checked-in Linux fork jobs request no cache access and a read-only token. |
| Maintainer-controlled workflow | Manual QNX jobs are dispatched from `main`. Automatic QNX uses the trusted `pull_request_target` definition on `main`. Same-repository branches can run automatically, so write access is limited to maintainers trusted to run code with licensed resources. |

GitHub's **Require approval for all external contributors** setting is the boundary for native external PR runs. Before approving **any** workflow, including Linux-only and draft jobs, review the entire candidate and its executable inputs. Review workflow changes, local actions, build scripts, Bazel extensions, dependency and lockfile changes, compiler wrappers, tests and runtime inputs. Review new revisions before approving their runs. Restrict changes to Actions permissions, event policies, caches and credential environments to maintainers. [Fork run approval](https://docs.github.com/en/actions/how-tos/manage-workflow-runs/approve-runs-from-forks) · [Repository Actions settings](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/enabling-features-for-your-repository/managing-github-actions-settings-for-a-repository)

### Trusted QNX paths

Public fork approval and `pull_request_target` are independent. The latter runs from the base branch on the listed PR events. For an external PR it can resolve metadata and post a pending status, even before native workflow approval. It cannot reach SDK publication or execution of the external candidate. A label is never a QNX approval. A synchronization event may announce a new candidate and cannot authorize execution. [Secure use of pull_request_target](https://docs.github.com/en/actions/reference/security/securely-using-pull_request_target) · [Workflow events](https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows)

Ready same-repository PRs trigger validation automatically. For a fork, a maintainer dispatches QNX from `main` with the PR number and reviewed full head SHA. Both paths use the [trusted resolver](../.github/workflows/qnx-target.yml). It checks that the PR is open against `main`, the head matches the requested revision and the head contains current `main`. It matches GitHub's merge SHA to `refs/pull/<number>/merge` and verifies that the commit's parents are the current base first and the PR head second. It records the merge commit and its Git tree. The build tests that pinned merge commit. The documentation classifier from the verified base examines the complete diff from the base to that commit.

Pending and final `qnx/validation` statuses use the exact PR head. Status writers serialize by head. Before publishing a result, the [reporting job](../.github/workflows/qnx.yml) checks that the attempt still owns the pending status and rechecks the PR and base ancestry. GitHub can regenerate the merge SHA. The result remains valid only if the ordered parents and tree still match the tested commit. A changed base, head or tree requires fresh validation. A late automatic fork announcement preserves any existing QNX status on that head, including a reviewed attempt in progress.

Trusted publication checks out its own workflow revision, reads candidate lockfile JSON through the API, validates its repository rules, origins and checksums, and publishes only a verified archive. The publisher alone receives package write access. Status writers receive status write access and have no checkout or QNX credentials. The build jobs have package read access. Trusted setup stages the SDK before checking out the candidate and scopes the myQNX credentials and registry login to staging. The candidate runs with access to the installed compiler license and the SDK. Runner disposability and deployment environment rules control lifetime and admission. Code deliberately run in the licensed job shares its runner and can access resources available there. [GitHub environments](https://docs.github.com/en/actions/how-tos/deploy/configure-and-manage-deployments/manage-environments)

### Cache integrity and confidentiality

The repository publishes shared cache snapshots only through trusted maintenance from `main`. Reviewed external validation requests `cache-mode: none`. Internal validation uses `read` and trusted maintenance uses `write`. GitHub scopes cache credentials and ref access independently of the workflow's repository token permissions. Saves in a native PR merge scope cannot replace a `main` snapshot. An approved external candidate controls its native PR workflow definition and may request cache access permitted by GitHub. [Cache scope and modes](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching)

Restricting writes protects snapshot integrity. Confidentiality depends on who can execute or restore in the relevant repository and ref context and on cache contents. Consider default-branch caches accessible to approved external workflows. Pruning known SDK digests does not classify the rest of the repository cache or compiled outputs. Likewise, a private package can be accessible from workflows in a linked or explicitly granted repository. Treat classification, package settings, and licensing as separate release checks. [Cache restrictions](https://docs.github.com/en/actions/reference/workflows-and-actions/dependency-caching#restrictions-for-accessing-a-cache) · [GitHub package access and inheritance](https://docs.github.com/en/packages/learn-github-packages/configuring-a-packages-access-control-and-visibility)

## Public experiment

The public test used harmless marker data in a cache and a private GHCR package. It used the all-external-contributors approval setting with no repository-level execution policies configured. The independent fork ran dispatches with its own repository identity. The final tested PR head was `cd4e8e2ec025dac5cd2b26c9976d3124ee4ed906`. [PR #1](https://github.com/kitsnet/action-trust-test/pull/1) · [Base probe](https://github.com/kitsnet/action-trust-test/blob/main/.github/workflows/probe.yml) · [Marker seed](https://github.com/kitsnet/action-trust-test/blob/main/.github/workflows/seed.yml) · [Fork probe](https://github.com/rkitsnet/action-trust-test/blob/cd4e8e2ec025dac5cd2b26c9976d3124ee4ed906/.github/workflows/probe.yml) · [New external workflow](https://github.com/rkitsnet/action-trust-test/blob/cd4e8e2ec025dac5cd2b26c9976d3124ee4ed906/.github/workflows/new-workflow.yml)

| Experiment | Repository | Run | Observed result |
| --- | --- | --- | --- |
| Maintainer dispatch | `kitsnet/action-trust-test` | [48141056484](https://github.com/kitsnet/action-trust-test/actions/runs/48141056484) | Cache and private GHCR access granted |
| First approved external PR | `kitsnet/action-trust-test` | [48147078824](https://github.com/kitsnet/action-trust-test/actions/runs/48147078824) | Both resources accessible |
| Subsequent approved revision | `kitsnet/action-trust-test` | [48147975863](https://github.com/kitsnet/action-trust-test/actions/runs/48147975863) | Both resources accessible |
| Independent fork before PR approval | `rkitsnet/action-trust-test` | [48146181266](https://github.com/rkitsnet/action-trust-test/actions/runs/48146181266) | Neither resource accessible |
| Independent fork after PR approval | `rkitsnet/action-trust-test` | [48149454149](https://github.com/rkitsnet/action-trust-test/actions/runs/48149454149) | Neither resource accessible |
| Unapproved amended PR | `kitsnet/action-trust-test` | [48151469951](https://github.com/kitsnet/action-trust-test/actions/runs/48151469951) | `action_required`, zero jobs |
| Maintainer labels unapproved amended PR | `kitsnet/action-trust-test` | [48151591995](https://github.com/kitsnet/action-trust-test/actions/runs/48151591995) | `action_required`, zero jobs |
| Existing workflow after new workflow introduced | `kitsnet/action-trust-test` | [48153419800](https://github.com/kitsnet/action-trust-test/actions/runs/48153419800) | `action_required`, zero jobs |
| Newly introduced external workflow | `kitsnet/action-trust-test` | [48153420064](https://github.com/kitsnet/action-trust-test/actions/runs/48153420064) | `action_required`, zero jobs |

These observations apply to the tested repository, settings and events. GitHub's documented warnings about base-branch caches and private package access still apply. The experiment exercised native fork workflows, so the trusted QNX paths require their own review.

## Required-check marker experiments

Production run 48527648991 passed QNX validation and reported success on synthetic merge `849826f4`. The next squash attempt selected `ea481e8c` with the same ordered parents and tree. GitHub had no QNX status on that replacement SHA. [Production PR #26](https://github.com/kitsnet/score-vision-demo/pull/26) · [QNX run](https://github.com/kitsnet/score-vision-demo/actions/runs/48527648991)

A dedicated branch in `action-trust-test` required a PR, a current base and both marker checks from the GitHub Actions app. Administrators were subject to the rule.

| Scenario | Observed result |
| --- | --- |
| Head-only status and native `pull_request` check | The pending head marker blocked squash. GitHub regenerated the synthetic merge SHA with the same parents and tree, then allowed squash after head success. A failing native check still blocked squash. [PR #2](https://github.com/kitsnet/action-trust-test/pull/2) · [PR #5](https://github.com/kitsnet/action-trust-test/pull/5) |
| Base advancement | A green PR became `BEHIND`. Its updated head required a fresh status. [PR #3](https://github.com/kitsnet/action-trust-test/pull/3) |
| Synthetic merge status | An optional pending status had no effect. A pending status with the required name blocked a green head. Success on that same synthetic SHA cleared the block. [PR #4](https://github.com/kitsnet/action-trust-test/pull/4) |
| External fork | A native check passed, but squash remained blocked until the trusted manual dispatcher posted success on the exact reviewed fork head. A stale-head dispatch failed without publishing. [PR #6](https://github.com/kitsnet/action-trust-test/pull/6) · [Stale dispatch](https://github.com/kitsnet/action-trust-test/actions/runs/48550600154) |

A manual dispatch of an already registered workflow on a reviewed control branch produced the expected GitHub Actions status. The marker jobs exercised GitHub's gate without a QNX build or licensed resources. The maintainer opened the fork PR in a repository configured for first-time contributor approval. The production all-external approval checkpoint and automatic fork announcement were outside that experiment. The [protected rollout](qnx-status-rollout.md) retains the five required checks and uses the rollout PR's own validated evidence.

## Alternatives considered

- **Repository-level actor restrictions.** Actor rules can limit who triggers workflows. The all-external approval model gives this small project an explicit review of each candidate while allowing outside contributions to use native checks after review. An applicable event policy is still required for public `pull_request_target`. [Workflow execution policies](https://docs.github.com/en/actions/how-tos/administer/control-workflow-execution)
- **Separate private CI repository.** This would provide another repository and package/cache access boundary. It would also need a cross-repository mechanism to resolve candidates, trigger builds and publish trusted statuses. The project can operate the existing boundary with one maintainer reviewing each external candidate.
- **Dedicated cache branch.** A separate ref could change which workflows can restore the snapshots. It would require explicit restore-scope verification and maintenance, while SDK package access and licensing would still need their own controls.
- **Exclusively local QNX validation.** This would keep licensed execution off GitHub and make every required KVM validation and status update a maintainer operation. The approved model preserves reproducible hosted CI, with physical Pi checks performed locally at release milestones.
