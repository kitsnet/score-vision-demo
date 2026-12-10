# Protected rollout for QNX head statuses

Use this procedure for the dedicated `fix/qnx-head-validation-status` PR. Keep the four native Linux checks, `qnx/validation` from GitHub Actions, strict up-to-date enforcement and the existing credential environments in force. The [publisher template](ci/qnx-status-bootstrap.yml) is inert under `docs/`. Execute it only after the maintainer approves the filled-in source and the protected rollout.

1. Review the draft PR and record the full reviewed head and current `main` SHAs. Pause other merges while validating and deploying this change. Verify strict protection and the five required sources with the branch protection API. Confirm the head contains current `main`.

   ```bash
   repo=kitsnet/score-vision-demo
   gh api "repos/$repo/branches/main/protection/required_status_checks" --jq '{strict,checks}'
   gh pr view "$pr" --repo "$repo" --json baseRefName,headRefOid,isDraft,potentialMergeCommit
   ```

2. Mark the reviewed PR ready once. The existing base workflow supplies the normal Linux and full QNX checks on that candidate. Use its automatic QNX validation if available. If it did not start, use the existing `qnx.yml` dispatch from `main` with the PR number, reviewed full head and `force_full=true`. Wait for the accepted attempt and any competing legacy status writers for this PR to finish before publishing. A different head or base needs fresh review and its own checks.
3. From the trusted resolver job in that attempt, record the PR number, base, head and tested synthetic SHA. Read the tested commit's tree and ordered parents from GitHub. Verify the trusted x86_64 build job completed the pinned checkout, KVM preflight, build and runtime tests. The publisher checks the registered workflow, reusable workflow source SHAs, run and attempt metadata, the exact resolver output, the build steps and the original attempt's legacy status. A failed legacy reporting job qualifies only when its successful build and pending ownership are verified and the trusted reporter recorded the known stale-candidate error. Inspect the live synthetic commit for a conflicting `qnx/validation` status. If it belongs to a different completed legacy attempt, review and record the status ID as well. If the owner is active, wait for that attempt to settle.

   ```bash
   gh api "repos/$repo/actions/runs/$run/attempts/$attempt/jobs" \
       --jq '.jobs[] | {id,name,conclusion}'
   gh api "repos/$repo/git/commits/$tested_merge" --jq '{parents:[.parents[].sha],tree:.tree.sha}'
   current_merge=$(gh api "repos/$repo/git/ref/pull/$pr/merge" --jq .object.sha)
   gh api "repos/$repo/commits/$current_merge/status" \
       --jq '.statuses[] | select(.context == "qnx/validation") | {id,state,creator:.creator.login,target_url}'
   ```

4. In a clean checkout based on the verified `main` SHA, prepare `ci/qnx-status-bootstrap`. Replace only `.github/workflows/qnx.yml` with the reviewed template and fill its literal pins from step 3. Leave `LEGACY_SHADOW_STATUS_ID` empty unless an identified status owned by another completed attempt needs reconciliation. Review the resulting single-file commit and its exact SHA before authorizing a push and dispatch. The temporary workflow uses the canonical registered path with a metadata-only job. It has no checkout, package access, credential environment or cache restoration.
5. After approval, push that exact temporary commit and confirm the remote ref points to it. Dispatch the registered `qnx.yml` explicitly on the temporary ref. The publisher verifies equivalence before writing the head status and updates a blocking legacy status only on the verified live synthetic SHA. If GitHub regenerates the SHA during publication, inspect the new SHA and rerun the metadata publisher after confirming equivalence. If any identity or evidence changed, hold the merge for review.

   ```bash
   git push origin "$reviewed_publisher_commit:refs/heads/ci/qnx-status-bootstrap"
   gh api "repos/$repo/git/ref/heads/ci/qnx-status-bootstrap" --jq .object.sha
   gh workflow run qnx.yml --repo "$repo" --ref ci/qnx-status-bootstrap
   ```

6. Read the head and live synthetic status plus the merge box. Verify all five checks pass, the reviewed head is current and the prospective candidate still matches the reviewed ordered parents and tree. After maintainer approval, squash using GitHub's protected merge with the head precondition. Compare the resulting `main` tree with the validated tree. Delete the temporary publisher branch after the protected rollout and retain the evidence links in the PR.

   ```bash
   gh pr checks "$pr" --repo "$repo" --required
   gh pr merge "$pr" --repo "$repo" --squash --match-head-commit "$head"
   git push origin --delete ci/qnx-status-bootstrap
   ```

## Follow-up for PR #26

Run 48527648991 covers the old PR #26 base, head and tested tree. The rollout changes `main`, so bring #26 up to date once after the rollout and review the new head. Keep the existing application and hardware results as evidence for unchanged behavior. The old run cannot satisfy the new required status by itself. PR #26 includes Markdown below `docs/` subdirectories, which currently falls outside the trusted documentation-only classifier. Let the updated branch get its four native Linux checks and one automatic QNX validation. Use its result for the new head and the existing run for historical comparison. [PR #26](https://github.com/kitsnet/score-vision-demo/pull/26) · [Existing QNX evidence](https://github.com/kitsnet/score-vision-demo/actions/runs/48527648991)
