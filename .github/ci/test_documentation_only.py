# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path
import subprocess
import tempfile
import unittest


class DocumentationOnlyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.git("init", "--quiet")
        self.git("config", "user.name", "CI policy test")
        self.git("config", "user.email", "ci-test@example.com")
        self.git("config", "core.filemode", "true")
        self.write("README.md", "Intro")
        self.write("docs/old.md", "Old page")
        self.write(".github/workflows/test.yml", "Workflow")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", "-C", self.root, *args], text=True).strip()

    def write(self, name, content):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content)

    def commit(self):
        self.git("add", "--all")
        self.git(
            "-c", "core.hooksPath=/dev/null", "commit", "--quiet", "--no-gpg-sign", "--allow-empty", "-m", "Test tree"
        )
        return self.git("rev-parse", "HEAD")

    def docs_only(self):
        script = Path(__file__).with_name("documentation_only.sh")
        candidate = self.commit()
        result = subprocess.run(["bash", script, self.root / ".git", self.base, candidate], check=False)
        return result.returncode == 0

    def test_allows_regular_documentation_additions_edits_and_deletions(self):
        self.write("README.md", "Updated intro")
        self.write("CONTRIBUTING.md", "Contributor guide")
        self.write("docs/new-page.md", "New page")
        (self.root / "docs/old.md").unlink()
        self.assertTrue(self.docs_only())

    def test_empty_diff_requires_validation(self):
        self.assertFalse(self.docs_only())

    def test_large_diff_still_checks_the_last_path(self):
        for i in range(305):
            self.write(f"docs/page-{i}.md", "New page")
        self.write("tests/new_test.py", "raise SystemExit(1)")
        self.assertFalse(self.docs_only())

    def test_rename_checks_the_source_path(self):
        (self.root / ".github/workflows/test.yml").rename(self.root / "docs/workflow.md")
        self.assertFalse(self.docs_only())

    def test_rejects_build_input_under_docs(self):
        self.write("docs/BUILD.bazel", 'exports_files(["old.md"])')
        self.assertFalse(self.docs_only())

    def test_rejects_symlink_at_allowlisted_path(self):
        page = self.root / "docs/old.md"
        page.unlink()
        page.symlink_to("../.github/workflows/test.yml")
        self.assertFalse(self.docs_only())

    def test_rejects_executable_markdown(self):
        (self.root / "docs/old.md").chmod(0o755)
        self.assertFalse(self.docs_only())

    def test_rejects_filename_with_newline(self):
        self.write("docs/unexpected\npath.md", "New page")
        self.assertFalse(self.docs_only())
