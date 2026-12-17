# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise the trusted workflow gates without dispatching licensed CI."""

import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import textwrap
import unittest

WORKFLOWS = Path(__file__).resolve().parents[1] / "workflows"
BASE, HEAD, MERGE, NEW, TREE = (digit * 40 for digit in "abcde")
ATTEMPT_URL = "https://example.test/test/repo/actions/runs/99/attempts/1"


def workflow(name):
    return (WORKFLOWS / f"{name}.yml").read_text()


def job(name, job_id):
    return re.search(rf"^  {job_id}:\n(.*?)(?=^  [\w-]+:|\Z)", workflow(name), re.MULTILINE | re.DOTALL)[1]


def script(name, step):
    source = workflow(name).split(f"      - name: {step}\n", 1)[1]
    return textwrap.dedent(re.search(r"^        run: \|\n((?:^          .*\n|^\n)+)", source, re.MULTILINE)[1])


class LinuxRequiredChecksTest(unittest.TestCase):
    def test_docs_only_keeps_required_jobs_scheduled(self):
        for job_id, name in (
            ("matcher-and-format", "Matcher and formatting"),
            ("application-build", "Build all applications"),
            ("standalone-lola-restart", "Standalone LoLa restart"),
            ("lifecycle-managed-recovery", "Lifecycle managed recovery"),
        ):
            with self.subTest(job=job_id):
                header, steps = job("linux", job_id).split("    steps:", 1)
                self.assertIn(f"'{name}'", header)
                self.assertNotIn("docs_only", header)
                self.assertIn("documentation_result", steps)
                if job_id in ("matcher-and-format", "application-build"):
                    external = job("linux", job_id + "-external")
                    self.assertIn(f"'{name}'", external)
                    self.assertNotIn("docs_only", external)
                    self.assertIn("steps: *" + steps.split("&")[1].splitlines()[0], external)
        self.assertIn("if: needs.resolve.outputs.docs_only == 'true'", job("linux", "matcher-and-format"))

    def test_docs_only_skips_application_work_and_full_runs_check_outcomes(self):
        build = job("linux", "application-build").split("      - *documentation_result", 1)[1]
        for step in build.split("      - name: ")[1:]:
            with self.subTest(step=step.splitlines()[0]):
                self.assertRegex(
                    step,
                    r"if: .*?(needs.resolve.outputs.docs_only != 'true'|steps[.]bazel[.]outcome == 'success')",
                )
        for job_id, output in (("standalone-lola-restart", "standalone"), ("lifecycle-managed-recovery", "managed")):
            body = job("linux", job_id)
            self.assertIn("needs.resolve.result == 'success'", body)
            self.assertIn("if: needs.resolve.outputs.docs_only != 'true'", body)
            command = body.split("        run: ", 1)[1].strip()
            for source in ("application-build", "application-build-external"):
                self.assertIn(f"needs.{source}.outputs.{output}", body)
            for outcome in ("success", "failure", "skipped", ""):
                with self.subTest(job=job_id, outcome=outcome):
                    result = subprocess.run(["bash", "-c", command], env={"RESULT": outcome}, timeout=10)
                    self.assertEqual(result.returncode == 0, outcome == "success")

    def test_linux_runs_uncached_itf_and_requires_all_managed_logs(self):
        build = job("linux", "application-build")
        steps = build.split("      - name: ")
        standalone = next(step for step in steps if "//tests/linux:restart" in step)
        managed = next(step for step in steps if "//tests/linux:lifecycle" in step)
        for step in (standalone, managed):
            self.assertIn("--config=itf-linux", step)
            self.assertIn("--nocache_test_results", step)
        self.assertIn("--define=vision_viewer_hud=1", managed)
        self.assertIn("--nozip_undeclared_test_outputs", managed)
        outputs = Path("bazel-testlogs/tests/linux/lifecycle/test.outputs")
        self.assertIn(f"path: {outputs}/*.log", build)
        command = textwrap.dedent(managed.split("        run: |\n", 1)[1])
        with tempfile.TemporaryDirectory() as work:
            logs = Path(work) / outputs
            logs.mkdir(parents=True)
            for missing in ("recovery", "initialization-failure", "supervision", None):
                for name in ("recovery", "initialization-failure", "supervision"):
                    (logs / f"{name}.log").write_text("" if missing == name else "console output")
                for status in (0, 1):
                    with self.subTest(missing=missing, status=status):
                        result = subprocess.run(
                            ["bash", "-ec", f"bazel() {{ return {status}; }}\n" + command], cwd=work, timeout=10
                        )
                        self.assertEqual(result.returncode == 0, missing is None and status == 0)


class WorkflowPermissionsTest(unittest.TestCase):
    def test_licensed_paths_require_the_canonical_repository_main_and_matching_visibility(self):
        for workflow_name, job_id in (
            ("qnx", "resolve"),
            ("qnx-aarch64", "resolve"),
            ("qnx-build", "build"),
            ("qnx-sdp", "discover"),
            ("qnx-sdk-seed", "seed"),
            ("cache-maintenance", "provision"),
            ("cache-maintenance", "qnx-x86_64"),
            ("cache-maintenance", "qnx-aarch64"),
        ):
            with self.subTest(workflow=workflow_name, job=job_id):
                guard = re.search(r"^    if: >-\n((?:^      .*\n)+)", job(workflow_name, job_id), re.MULTILINE)[1]
                self.assertIn("github.repository == 'kitsnet/score-vision-demo' &&", guard)
                self.assertIn("github.ref == 'refs/heads/main' &&", guard)
                self.assertIn(
                    "vars.QNX_LICENSED_CI == (github.event.repository.private && 'private' || 'public')", guard
                )

    def test_trusted_calls_forward_environment_secrets(self):
        for caller, job_id, callee in (
            ("qnx", "provision", "qnx-sdp"),
            ("qnx", "qnx-validation", "qnx-build"),
            ("qnx", "qnx-validation-external", "qnx-build"),
            ("qnx-aarch64", "provision", "qnx-sdp"),
            ("qnx-aarch64", "build", "qnx-build"),
            ("qnx-aarch64", "build-external", "qnx-build"),
            ("cache-maintenance", "provision", "qnx-sdp"),
            ("cache-maintenance", "qnx-x86_64", "qnx-build"),
            ("cache-maintenance", "qnx-aarch64", "qnx-build"),
        ):
            with self.subTest(workflow=caller, job=job_id):
                body = job(caller, job_id)
                self.assertIn(f"    uses: ./.github/workflows/{callee}.yml\n", body)
                self.assertIn("    secrets: inherit\n", body)

    def test_licensed_build_checks_credentials_first(self):
        step = "Check required QNX credentials"
        build = job("qnx-build", "build")
        self.assertIn(f"    steps:\n      - name: {step}\n", build)
        check = build.split(f"      - name: {step}\n", 1)[1].split("      - name:", 1)[0]
        required = ("SCORE_QNX_LICENSE", "SCORE_QNX_USER", "SCORE_QNX_PASSWORD")
        credentials = {name: f"test-value-for-{name}" for name in required}
        for name in required:
            self.assertIn(f"          {name}: ${{{{ secrets.{name} }}}}\n", check)

        for missing in [(), required] + [(name,) for name in required]:
            with self.subTest(missing=missing):
                result = subprocess.run(
                    ["bash", "-c", script("qnx-build", step)],
                    capture_output=True,
                    text=True,
                    env={**credentials, **dict.fromkeys(missing, "")},
                    timeout=10,
                )
                self.assertEqual(result.returncode, int(bool(missing)))
                self.assertEqual(
                    result.stdout.splitlines(),
                    [f"::error::Missing required QNX secret {name}" for name in missing],
                )
                self.assertEqual(result.stderr, "")

    def test_external_trigger_and_cache_permissions(self):
        self.assertIn("github.event_name == 'workflow_dispatch'", job("qnx", "qnx-validation-external"))
        self.assertIn("needs.resolve.outputs.mode == 'validate'", job("qnx", "provision"))
        for name, run in (
            ("qnx", "qnx-validation"),
            ("qnx-aarch64", "build"),
            ("linux", "application-build"),
            ("linux", "matcher-and-format"),
        ):
            self.assertIn("cache-mode: read", job(name, run))
            self.assertIn("cache-mode: none", job(name, run + "-external"))
        for name in ("qnx", "qnx-aarch64"):
            self.assertNotIn("actions: write", workflow(name))
        self.assertNotRegex(workflow("qnx").split("  workflow_dispatch:")[0], r"\blabeled\b")
        maintenance = job("cache-maintenance", "qnx-x86_64")
        self.assertIn("vars.QNX_PERSISTENT_CACHE == 'true'", maintenance)
        self.assertIn("cache-mode: write", maintenance)

    def test_publishers_and_status_jobs_exclude_candidate_execution(self):
        publisher = job("qnx-sdp", "publish")
        self.assertIn("environment: sdk-publish", publisher)
        self.assertIn("packages: write", publisher)
        self.assertIn("ref: ${{ github.workflow_sha }}", publisher)
        self.assertIn("contents/MODULE.bazel.lock", publisher)
        self.assertIn(
            "github.event.pull_request.head.repo.id == github.event.repository.id", job("qnx-sdp", "discover")
        )
        seed = job("qnx-sdk-seed", "seed")
        self.assertIn("github.event_name == 'workflow_dispatch'", seed)
        self.assertIn("ref: ${{ github.workflow_sha }}", seed)
        for writer in ("pending", "report"):
            body = job("qnx", writer)
            self.assertIn("statuses: write", body)
            self.assertIn("group: qnx-status-${{ needs.resolve.outputs.head }}", body)
            self.assertNotRegex(body, r"(?m)^ +(?:- )?uses:")
            self.assertNotIn("secrets.", body)
        build = job("qnx-build", "build")
        self.assertLess(build.index("Stage the QNX SDK"), build.index("ref: ${{ inputs.commit }}"))
        self.assertLess(build.index("Stage the compiler license"), build.index("ref: ${{ inputs.commit }}"))
        self.assertNotIn("SCORE_QNX_PASSWORD", build.split("ref: ${{ inputs.commit }}")[1])


@unittest.skipUnless(shutil.which("jq"), "workflow shell requires jq")
class CandidateResolutionTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        mock = self.path / "gh"
        mock.write_text(
            textwrap.dedent("""\
            #!/usr/bin/env python3
            import json, os, subprocess, sys
            from pathlib import Path
            endpoint = next(arg for arg in sys.argv[1:] if arg.startswith("repos/"))
            result = json.loads(os.environ["MOCK_API"])
            if "/statuses/" in endpoint:
                fields = dict(sys.argv[i + 1].split("=", 1) for i, arg in enumerate(sys.argv) if arg == "-f")
                Path(os.environ["POSTED"]).write_text(json.dumps({"endpoint": endpoint, **fields}))
            elif endpoint in result:
                data = json.dumps(result[endpoint])
                if "--jq" in sys.argv:
                    sys.exit(subprocess.run(["jq", "-r", sys.argv[sys.argv.index("--jq") + 1]], input=data, text=True).returncode)
                print(data)
            else:
                sys.exit(1)
            """)
        )
        mock.chmod(0o755)
        sleep = self.path / "sleep"
        sleep.write_text("#!/bin/sh\nexit 0\n")
        sleep.chmod(0o755)
        self.pr = {
            "state": "open",
            "base": {"ref": "main", "repo": {"id": 1}, "sha": BASE},
            "head": {"sha": HEAD, "repo": {"id": 2}},
            "draft": False,
            "mergeable": True,
            "merge_commit_sha": MERGE,
        }
        self.merge_commit = {"parents": [{"sha": BASE}, {"sha": HEAD}], "tree": {"sha": TREE}}
        self.main_ref = "repos/test/repo/git/ref/heads/main"
        self.merge_ref = "repos/test/repo/git/ref/pull/42/merge"
        self.compare = f"repos/test/repo/compare/{BASE}...{HEAD}?per_page=1"
        self.status = f"repos/test/repo/commits/{HEAD}/status"
        self.data = {
            "repos/test/repo/pulls/42": self.pr,
            self.main_ref: {"object": {"sha": BASE}},
            self.merge_ref: {"object": {"sha": MERGE}},
            self.compare: {"merge_base_commit": {"sha": BASE}},
            f"repos/test/repo/git/commits/{MERGE}": self.merge_commit,
            self.status: {"statuses": [self.qnx_status("pending")]},
        }
        self.env = {
            **os.environ,
            "PATH": f"{self.path}:{os.environ['PATH']}",
            "GITHUB_EVENT_NAME": "workflow_dispatch",
            "GITHUB_REF": "refs/heads/main",
            "GITHUB_REPOSITORY": "test/repo",
            "GITHUB_REPOSITORY_ID": "1",
            "GITHUB_SERVER_URL": "https://example.test",
            "GITHUB_RUN_ID": "99",
            "GITHUB_RUN_ATTEMPT": "1",
            "GITHUB_OUTPUT": str(self.path / "output"),
            "PR_NUMBER": "42",
            "HEAD_SHA": HEAD,
            "BASE_SHA": BASE,
            "TESTED_MERGE_SHA": MERGE,
            "TESTED_TREE_SHA": TREE,
            "REQUIRE_CURRENT_HEAD": "true",
            "MODE": "validate",
            "ALLOW_INTERNAL_DISPATCH": "true",
            "ALLOW_BRANCH_REGRESSION": "false",
            "DOCS_ONLY": "false",
            "VALIDATION_RESULT": "success",
            "POSTED": str(self.path / "posted"),
        }

    def run_step(self, name, step, **env):
        return subprocess.run(
            ["bash", "-c", script(name, step)],
            capture_output=True,
            text=True,
            env={**self.env, **env, "MOCK_API": json.dumps(self.data)},
            timeout=10,
        )

    def resolve(self, **env):
        return self.run_step("qnx-target", "Verify the PR and pin its test merge commit", **env)

    def report(self, **env):
        return self.run_step("qnx", "Publish the result on the current PR head", **env)

    def pending(self, **env):
        return self.run_step("qnx", "Mark the current PR head pending", **env)

    def qnx_status(self, state, target_url=ATTEMPT_URL):
        return {"context": "qnx/validation", "state": state, "target_url": target_url}

    def assert_status_posted(self, state):
        status = json.loads((self.path / "posted").read_text())
        self.assertEqual(status["endpoint"], f"repos/test/repo/statuses/{HEAD}")
        self.assertEqual(status["state"], state)
        self.assertEqual(status["target_url"], ATTEMPT_URL)
        self.assertEqual(status["context"], "qnx/validation")

    def assert_no_post(self):
        self.assertFalse((self.path / "posted").exists())

    def test_fork_events_wait_and_dispatch_pins_the_current_merge(self):
        output = self.path / "output"
        for event, expected in (("pull_request_target", "await-review"), ("workflow_dispatch", "validate")):
            with self.subTest(event=event):
                result = self.resolve(GITHUB_EVENT_NAME=event)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                fields = dict(line.split("=", 1) for line in output.read_text().splitlines())
                self.assertEqual(
                    fields,
                    {
                        "mode": expected,
                        "pr_number": "42",
                        "base": BASE,
                        "head": HEAD,
                        "commit": MERGE,
                        "tree": TREE,
                        "external": "true",
                        "draft": "false",
                    },
                )
                output.unlink()

    def test_dispatch_requires_main_and_the_current_full_head(self):
        for env, diagnostic in (
            ({"HEAD_SHA": HEAD[:12]}, "full reviewed PR head SHA"),
            ({"HEAD_SHA": NEW}, "PR head changed"),
            ({"GITHUB_REF": "refs/heads/candidate"}, "Dispatch PR validation from main"),
        ):
            with self.subTest(env=env):
                result = self.resolve(**env)
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(diagnostic, result.stdout)
                self.assertFalse((self.path / "output").exists())

    def test_resolution_rejects_a_merge_from_an_older_base(self):
        self.data[self.main_ref]["object"]["sha"] = NEW
        result = self.resolve()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not provide a verifiable merge commit", result.stdout)

    def test_head_must_contain_current_main_for_qnx_statuses(self):
        self.data[self.compare]["merge_base_commit"]["sha"] = NEW
        result = self.resolve()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("Update the PR head to include current main", result.stdout)
        self.assertEqual(self.resolve(REQUIRE_CURRENT_HEAD="false").returncode, 0)
        result = self.report()
        self.assertNotEqual(result.returncode, 0)
        self.assert_no_post()

    def test_same_candidate_and_equivalent_regeneration_publish_on_head(self):
        for current in (MERGE, NEW):
            with self.subTest(current=current):
                self.pr["merge_commit_sha"] = current
                self.data[self.merge_ref]["object"]["sha"] = current
                self.data[f"repos/test/repo/git/commits/{current}"] = self.merge_commit
                result = self.report()
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assertIn(f"tested merge {MERGE} and current merge {current}", result.stdout)
                self.assert_status_posted("success")
                (self.path / "posted").unlink()

    def test_regeneration_with_changed_parents_or_tree_is_rejected(self):
        self.pr["merge_commit_sha"] = NEW
        self.data[self.merge_ref]["object"]["sha"] = NEW
        for change in (
            {"parents": [{"sha": HEAD}, {"sha": BASE}]},
            {"parents": [{"sha": BASE}, {"sha": HEAD}, {"sha": NEW}]},
            {"parents": [{"sha": NEW}, {"sha": HEAD}]},
            {"tree": {"sha": NEW}},
        ):
            with self.subTest(change=change):
                self.data[f"repos/test/repo/git/commits/{NEW}"] = {**self.merge_commit, **change}
                result = self.report()
                self.assertNotEqual(result.returncode, 0)
                self.assertIn("does not match the tested parents and tree", result.stdout)
                self.assert_no_post()

    def test_status_writers_reject_changed_head_base_and_pr_target(self):
        for changes in (
            {"head": {**self.pr["head"], "sha": NEW}},
            {"base": {**self.pr["base"], "ref": "topic"}},
            {"base": {**self.pr["base"], "repo": {"id": 3}}},
            {"base": {**self.pr["base"], "sha": NEW}},
            {"state": "closed"},
        ):
            with self.subTest(changes=changes):
                self.data["repos/test/repo/pulls/42"] = {**self.pr, **changes}
                self.assertNotEqual(self.pending().returncode, 0)
                self.assertNotEqual(self.report().returncode, 0)
                self.assert_no_post()
        self.data["repos/test/repo/pulls/42"] = self.pr
        self.data[self.main_ref]["object"]["sha"] = NEW
        self.assertNotEqual(self.pending().returncode, 0)
        self.assertNotEqual(self.report().returncode, 0)
        self.assert_no_post()

    def test_competing_attempt_cannot_publish_the_final_status(self):
        report = self.report(GITHUB_RUN_ATTEMPT="2")
        self.assertNotEqual(report.returncode, 0)
        self.assertIn("no longer owns the pending QNX status", report.stdout)
        self.assert_no_post()

    def test_external_announcement_preserves_active_and_completed_statuses(self):
        for state in ("pending", "success", "failure"):
            with self.subTest(state=state):
                self.data[self.status]["statuses"] = [self.qnx_status(state)]
                result = self.pending(MODE="await-review", GITHUB_RUN_ID="100")
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                self.assert_no_post()
        self.data[self.status]["statuses"] = []
        self.assertEqual(self.pending(MODE="await-review").returncode, 0)
        self.assert_status_posted("pending")
