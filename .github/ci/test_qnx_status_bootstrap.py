# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Check the inert rollout publisher against local GitHub metadata fixtures."""

import contextlib
import io
import json
from pathlib import Path
import subprocess
import textwrap
import unittest
from unittest.mock import patch

TEMPLATE = Path(__file__).resolve().parents[2] / "docs/ci/qnx-status-bootstrap.yml"
REPO = "kitsnet/score-vision-demo"
REPO_ID = 1478182980
WORKFLOW_ID = 437243516
BRANCH = "fix/qnx-head-validation-status"
BASE, HEAD, TESTED, CURRENT, TREE = (digit * 40 for digit in "abcde")
ATTEMPT = "actions/runs/99/attempts/1"
EVIDENCE_URL = f"https://github.com/{REPO}/{ATTEMPT}"


class BootstrapPublisherTest(unittest.TestCase):
    def setUp(self):
        template = TEMPLATE.read_text().split("          python3 - <<'PY'\n", 1)[1].removesuffix("          PY\n")
        self.publisher = compile(textwrap.dedent(template), str(TEMPLATE), "exec")
        self.pins = {
            "ROLLOUT_PR": "50",
            "BASE_SHA": BASE,
            "HEAD_SHA": HEAD,
            "TESTED_MERGE_SHA": TESTED,
            "TESTED_TREE_SHA": TREE,
            "VALIDATION_RUN": "99",
            "VALIDATION_ATTEMPT": "1",
            "LEGACY_SHADOW_STATUS_ID": "",
        }
        base = {"sha": BASE, "ref": "main", "repo": {"id": REPO_ID}}
        head = {"sha": HEAD, "ref": BRANCH, "repo": {"id": REPO_ID}}
        self.run = {
            "id": 99,
            "run_attempt": 1,
            "status": "completed",
            "conclusion": "success",
            "workflow_id": WORKFLOW_ID,
            "path": ".github/workflows/qnx.yml",
            "repository": {"id": REPO_ID},
            "head_repository": {"id": REPO_ID},
            "event": "pull_request_target",
            "head_branch": BRANCH,
            "head_sha": HEAD,
            "pull_requests": [{"number": 50, "base": base, "head": head}],
            "referenced_workflows": [
                {"path": f"{REPO}/.github/workflows/{name}.yml@{BASE}", "sha": BASE, "ref": "refs/heads/main"}
                for name in ("qnx-target", "qnx-build", "qnx-sdp")
            ],
        }
        self.resolve, self.build, self.report = [
            {"id": job_id, "name": name, "run_id": 99, "run_attempt": 1, "status": "completed", "conclusion": "success"}
            for job_id, name in (
                (101, "resolve / Resolve validation target"),
                (102, "QNX x86_64 build and runtime validation / QNX x86_64 build and runtime validation"),
                (103, "Report QNX validation"),
            )
        ]
        self.build["steps"] = [
            {"name": name, "conclusion": "success"}
            for name in (
                "Verify QEMU KVM inside the Bazel test sandbox",
                "Check out the pinned source",
                "Record the build commit",
                "Build Logging and the QNX deployment, and run any required runtime tests",
                "Record the autonomous IFS used by deployment and supervision",
            )
        ]
        self.tested_status = self.status("success")
        commit = {"parents": [{"sha": BASE}, {"sha": HEAD}], "tree": {"sha": TREE}}
        self.data = {
            "actions/runs/99": dict(self.run),
            ATTEMPT: self.run,
            f"{ATTEMPT}/jobs?per_page=100": {"jobs": [self.resolve, self.build, self.report]},
            "actions/jobs/101/logs": f"2026-12-10T10:41:46Z PR #50 merge candidate {TESTED} (main {BASE}, head {HEAD})\n",
            f"git/commits/{TESTED}": commit,
            f"git/commits/{CURRENT}": commit,
            f"git/commits/{HEAD}": {"tree": {"sha": TREE}},
            f"compare/{BASE}...{HEAD}?per_page=1": {"merge_base_commit": {"sha": BASE}},
            f"commits/{TESTED}/statuses?per_page=100": [self.tested_status],
            f"commits/{HEAD}/status": {"statuses": []},
            f"commits/{CURRENT}/status": {"statuses": []},
            "pulls/50": {
                "state": "open",
                "draft": False,
                "mergeable": True,
                "base": base,
                "head": head,
                "merge_commit_sha": CURRENT,
            },
            "git/ref/heads/main": {"object": {"sha": BASE}},
            "git/ref/pull/50/merge": {"object": {"sha": CURRENT}},
        }
        self.posts = []

    def status(self, state, target=EVIDENCE_URL, status_id=123):
        return {
            "id": status_id,
            "context": "qnx/validation",
            "state": state,
            "target_url": target,
            "creator": {"login": "github-actions[bot]"},
        }

    def gh(self, command, *, text):
        self.assertEqual(command[:2], ["gh", "api"])
        path = command[2].removeprefix(f"repos/{REPO}/")
        if path.startswith("statuses/"):
            self.assertIn("state=success", command)
            self.assertIn(f"target_url={EVIDENCE_URL}", command)
            self.posts.append(path)
            return ""
        response = self.data[path]
        return response if isinstance(response, str) else json.dumps(response)

    def execute(self):
        with (
            patch.dict("os.environ", self.pins),
            patch.object(subprocess, "check_output", side_effect=self.gh),
            contextlib.redirect_stdout(io.StringIO()),
        ):
            exec(self.publisher, {})

    def test_publishes_only_head_for_regenerated_equivalent_candidate(self):
        self.execute()
        self.assertEqual(self.posts, [f"statuses/{HEAD}"])

    def test_dispatch_must_use_the_verified_main_revision(self):
        self.run.update(event="workflow_dispatch", head_branch="ci/qnx-status-bootstrap", head_sha=BASE)
        with self.assertRaisesRegex(SystemExit, "validation dispatch must have run on the reviewed main commit"):
            self.execute()
        self.assertEqual(self.posts, [])
        self.run.update(head_branch="main", pull_requests=[])
        self.execute()
        self.assertEqual(self.posts, [f"statuses/{HEAD}"])

    def test_rejects_mismatched_trusted_run_identity_or_reusable_workflow_source(self):
        for change in ({"workflow_id": 1}, {"run_attempt": 2}, {"head_sha": BASE}, {"referenced_workflows": []}):
            with self.subTest(change=change):
                self.data[ATTEMPT] = {**self.run, **change}
                with self.assertRaises(SystemExit):
                    self.execute()
                self.assertEqual(self.posts, [])

    def test_rejects_missing_legacy_attempt_owner_or_runtime_success(self):
        self.tested_status["target_url"] += "0"
        with self.assertRaisesRegex(SystemExit, "did not own a legacy status"):
            self.execute()
        self.tested_status["target_url"] = EVIDENCE_URL
        self.build["steps"][3]["conclusion"] = "failure"
        with self.assertRaisesRegex(SystemExit, "KVM validation steps did not all succeed"):
            self.execute()
        self.assertEqual(self.posts, [])

    def test_rejects_changed_tree_even_with_a_successful_legacy_attempt(self):
        self.data[f"git/commits/{CURRENT}"] = {**self.data[f"git/commits/{CURRENT}"], "tree": {"sha": HEAD}}
        with self.assertRaisesRegex(SystemExit, "current candidate does not match"):
            self.execute()
        self.assertEqual(self.posts, [])

    def test_recovers_a_successful_build_when_only_the_legacy_report_rejected_regeneration(self):
        self.tested_status["state"] = "pending"
        self.run["conclusion"] = self.report["conclusion"] = "failure"
        self.data["actions/jobs/103/logs"] = (
            '2026-12-10T10:57:03Z echo "::error::The tested merge candidate is no longer current. Validate the new candidate."\n'
        )
        with self.assertRaisesRegex(SystemExit, "Only the known legacy reporter failure"):
            self.execute()
        self.assertEqual(self.posts, [])
        self.data["actions/jobs/103/logs"] = (
            "2026-12-10T10:57:03Z ##[error]The tested merge candidate is no longer current. Validate the new candidate.\n"
        )
        self.execute()
        self.assertEqual(self.posts, [f"statuses/{HEAD}"])

    def test_only_repairs_the_reviewed_shadow_after_its_legacy_owner_is_inactive(self):
        url = f"https://github.com/{REPO}/actions/runs/88/attempts/2"
        self.data[f"commits/{CURRENT}/status"]["statuses"] = [self.status("pending", url, status_id=456)]
        self.data["actions/runs/88"] = {**self.run, "id": 88, "run_attempt": 2, "status": "in_progress"}
        with self.assertRaisesRegex(SystemExit, "unexpected status on the synthetic SHA"):
            self.execute()
        self.pins["LEGACY_SHADOW_STATUS_ID"] = "456"
        with self.assertRaisesRegex(SystemExit, "legacy run is active"):
            self.execute()
        self.assertEqual(self.posts, [])
        self.data["actions/runs/88"]["status"] = "completed"
        self.execute()
        self.assertEqual(self.posts, [f"statuses/{HEAD}", f"statuses/{CURRENT}"])
