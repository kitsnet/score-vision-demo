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
