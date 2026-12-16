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
        self.write("docs/quickstart/linux.md", "Quick start")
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

    def docs_only(self, base=None):
        script = Path(__file__).with_name("documentation_only.sh")
        candidate = self.commit()
        result = subprocess.run(["bash", script, self.root / ".git", base or self.base, candidate], capture_output=True)
        return result.returncode == 0

    def test_allows_regular_documentation_additions_edits_and_deletions(self):
        self.write("README.md", "Updated intro")
        self.write("CONTRIBUTING.md", "Contributor guide")
        self.write("docs/new-page.md", "New page")
        (self.root / "docs/old.md").unlink()
        self.assertTrue(self.docs_only())

    def test_empty_diff_requires_validation(self):
        self.assertFalse(self.docs_only())

    def test_unavailable_base_requires_validation(self):
        self.write("docs/tutorials/intro.md", "New page")
        self.assertFalse(self.docs_only(base="a" * 40))

    def test_requires_full_revision_ids(self):
        self.write("docs/tutorials/intro.md", "New page")
        self.assertFalse(self.docs_only(base=self.base[:12]))

    def test_unusual_filenames_require_validation(self):
        for name in ("two words", "a\tb", "a\nb", "a\\b", "é", "a\udcff", "a%2fb", "a*", "a[1]", "$(echo x)", "-a"):
            with self.subTest(name=name):
                path = f"docs/tutorials/{name}.md"
                self.write(path, "Unexpected")
                self.assertFalse(self.docs_only())
                (self.root / path).unlink()

    def test_incomplete_diff_after_allowed_record_requires_validation(self):
        script = Path(__file__).with_name("documentation_only.sh")
        command = r"""
            git() {
                printf ':100644 100644 %040d %040d M\0README.md\0:100644' 1 2
            }
            source "$0"
        """
        result = subprocess.run(["bash", "-c", command, script, ".git", self.base, self.base])
        self.assertEqual(result.returncode, 1)

    def test_reviewed_directories_and_rename_between_them(self):
        self.write("docs/quickstart/linux.md", "Updated")
        self.write("docs/tutorials/AGENTS.example.md", "Example")
        self.write("docs/experiments/xnnpack.md", "Experiment")
        self.write("docs/verification/pi_5.md", "Evidence")
        (self.root / "docs/old.md").rename(self.root / "docs/tutorials/01-start.md")
        self.assertTrue(self.docs_only())

    def test_unreviewed_paths_require_validation(self):
        for path in ("docs/other/page.md", "docs/tutorials/sub/page.md", "docs/quickstart/.hidden.md", "AGENTS.md"):
            with self.subTest(path=path):
                self.write(path, "Unexpected")
                self.assertFalse(self.docs_only())
                (self.root / path).unlink()

    def test_mixed_diff_with_nested_build_input(self):
        self.write("docs/tutorials/guide.md", "New page")
        self.write("docs/tutorials/BUILD.bazel", 'exports_files(["guide.md"])')
        self.assertFalse(self.docs_only())

    def test_rename_checks_the_destination_path(self):
        (self.root / "docs/quickstart/linux.md").rename(self.root / "tool.py")
        self.assertFalse(self.docs_only())

    def test_removing_executable_bit_still_requires_validation(self):
        page = self.root / "docs/quickstart/linux.md"
        page.chmod(0o755)
        self.base = self.commit()
        page.chmod(0o644)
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
        page = self.root / "docs/quickstart/linux.md"
        page.unlink()
        page.symlink_to("../../.github/workflows/test.yml")
        self.assertFalse(self.docs_only())

    def test_rejects_executable_markdown(self):
        (self.root / "docs/old.md").chmod(0o755)
        self.assertFalse(self.docs_only())

    def test_rejects_filename_with_newline(self):
        self.write("docs/unexpected\npath.md", "New page")
        self.assertFalse(self.docs_only())
