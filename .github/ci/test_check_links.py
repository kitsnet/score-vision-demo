# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

from pathlib import Path
import tempfile
import unittest

from check_links import check


class LocalLinksTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.index = self.root / "README.md"
        self.page = self.root / "docs" / "guide.md"
        self.page.parent.mkdir()
        self.page.write_text(
            """<a id="old-section"></a>
<a name='legacy'></a>
## Build & run
## Build & run
[Repeat](#build--run-1) [Home](../README.md)
"""
        )

    def errors(self, text):
        self.index.write_text(text)
        return list(check(self.root, [self.index, self.page]))

    def test_headings_explicit_anchors_and_reference_definitions(self):
        self.assertEqual(
            self.errors(
                "[Guide](docs/guide.md#build--run) [Old](docs/guide.md#old-section)\n"
                "[legacy]: docs/guide.md#legacy\n[Sources](docs/)\n"
            ),
            [],
        )

    def test_reports_all_broken_paths_and_fragments_with_line_numbers(self):
        errors = self.errors("[Page](missing.md)\n[Section](docs/guide.md#missing)\n[Outside](../)\n")
        self.assertEqual(len(errors), 3)
        for number, target in enumerate(("missing.md", "docs/guide.md#missing", "../"), 1):
            self.assertIn(f"README.md:{number}:", errors[number - 1])
            self.assertIn(target, errors[number - 1])

    def test_ignores_external_links_and_code_examples(self):
        self.assertEqual(
            self.errors("[Web](https://example.org/) `[Inline](missing)`\n```md\n[Example](missing)\n```\n"),
            [],
        )

    def test_bad_links_are_reported_without_interrupting_the_scan(self):
        targets = [
            "bad%00.md",
            "%2e%2e/outside",
            "%2FREADME.md",
            "docs%5Cguide.md",
            "docs/guide.md#%FF",
            "docs/guide.md#%zz",
            "missing/../README.md",
            "README.md/",
            "x" * 300,
            "bad\x1b[31m.md",
            "last-missing.md",
        ]
        errors = self.errors("\n".join(f"[Bad]({target})" for target in targets))
        self.assertEqual(len(errors), len(targets))
        self.assertNotIn("\x1b", "".join(errors))
        self.assertIn("last-missing.md", errors[-1])

    def test_symlink_loops_and_linked_directories(self):
        (self.root / "loop").symlink_to("loop")
        (self.root / "alias").symlink_to("docs")
        self.assertEqual(len(self.errors("[Loop](loop) [Alias](alias/guide.md)")), 2)
        errors = list(check(self.root, [self.root / "alias/guide.md"]))
        self.assertIn("Cannot safely read", errors[0])

    def test_invalid_page_encoding_and_filename(self):
        self.index.write_bytes(b"\xff")
        errors = list(check(self.root, [self.index, self.root / "bad\udcff.md"]))
        self.assertEqual(len(errors), 2)
        self.assertTrue(all(error.isascii() for error in errors))

    def test_valid_encoded_and_parenthesized_paths(self):
        (self.root / "notes (1).txt").touch()
        self.assertEqual(self.errors("[Notes](notes%20(1).txt) [Anchor](docs/guide.md?x=1#%6Cegacy)"), [])
