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
BASE, HEAD, MERGE, NEW = (digit * 40 for digit in "abcd")


def workflow(name):
    return (WORKFLOWS / f"{name}.yml").read_text()


def job(name, job_id):
    return re.search(rf"^  {job_id}:\n(.*?)(?=^  [\w-]+:|\Z)", workflow(name), re.MULTILINE | re.DOTALL)[1]


def script(name, step):
    source = workflow(name).split(f"      - name: {step}\n", 1)[1]
    return textwrap.dedent(re.search(r"^        run: \|\n((?:^          .*\n|^\n)+)", source, re.MULTILINE)[1])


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
            import json, os, sys
            from pathlib import Path
            endpoint = next(arg for arg in sys.argv[1:] if arg.startswith("repos/"))
            result = json.loads(os.environ["MOCK_API"])
            if "/statuses/" in endpoint:
                Path(os.environ["POSTED"]).write_text(endpoint)
            elif endpoint in result:
                data = result[endpoint]
                print(data if isinstance(data, str) else json.dumps(data))
            else:
                sys.exit(1)
            """)
        )
        mock.chmod(0o755)
        sleep = self.path / "sleep"
        sleep.write_text("#!/bin/sh\nexit 0\n")
        sleep.chmod(0o755)
        self.data = {
            "repos/test/repo/pulls/42": {
                "state": "open",
                "base": {"ref": "main", "repo": {"id": 1}},
                "head": {"sha": HEAD, "repo": {"id": 2}},
                "draft": False,
                "mergeable": True,
                "merge_commit_sha": MERGE,
            },
            "repos/test/repo/git/ref/heads/main": BASE,
            "repos/test/repo/git/ref/pull/42/merge": MERGE,
            f"repos/test/repo/git/commits/{MERGE}": f"{BASE} {HEAD}",
            f"repos/test/repo/commits/{MERGE}/status": "https://example.test/test/repo/actions/runs/99/attempts/1",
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
            "MERGE_SHA": MERGE,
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

    def test_fork_events_wait_and_dispatch_pins_the_current_merge(self):
        output = self.path / "output"
        for event, expected in (("pull_request_target", "await-review"), ("workflow_dispatch", "validate")):
            result = self.resolve(GITHUB_EVENT_NAME=event)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertIn(f"mode={expected}\n", output.read_text())
            self.assertIn(f"commit={MERGE}\nexternal=true\n", output.read_text())
            output.unlink()

    def test_dispatch_requires_main_and_the_current_full_head(self):
        for env, diagnostic in (
            ({"HEAD_SHA": HEAD[:12]}, "full reviewed PR head SHA"),
            ({"HEAD_SHA": NEW}, "PR head changed"),
            ({"GITHUB_REF": "refs/heads/candidate"}, "Dispatch PR validation from main"),
        ):
            result = self.resolve(**env)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn(diagnostic, result.stdout)
            self.assertFalse((self.path / "output").exists())

    def test_resolution_rejects_a_merge_from_an_older_base(self):
        self.data["repos/test/repo/git/ref/heads/main"] = NEW
        result = self.resolve()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("did not provide a verifiable merge commit", result.stdout)

    def test_status_writer_rejects_a_superseded_head_base_merge_or_attempt(self):
        step = "Publish the result for the current merge candidate"
        for env in ({"HEAD_SHA": NEW}, {"BASE_SHA": NEW}, {"GITHUB_RUN_ATTEMPT": "2"}):
            with self.subTest(env=env):
                result = self.run_step("qnx", step, **env)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse((self.path / "posted").exists())
        self.data["repos/test/repo/git/ref/pull/42/merge"] = NEW
        result = self.run_step("qnx", step)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("no longer current", result.stdout)
        self.assertFalse((self.path / "posted").exists())

        self.data["repos/test/repo/git/ref/pull/42/merge"] = MERGE
        self.assertEqual(self.run_step("qnx", step).returncode, 0)
        self.assertEqual((self.path / "posted").read_text(), f"repos/test/repo/statuses/{MERGE}")
