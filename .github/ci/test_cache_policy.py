# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

import unittest

from cache_policy import cache_plan


class CachePolicyTest(unittest.TestCase):
    def test_external_validation(self):
        for config in ("linux-x86_64", "qnx-x86_64", "qnx-aarch64"):
            for operation in ("update", "recreate-disk", "recreate-all"):
                self.assertEqual(
                    cache_plan("none", operation, config, qnx_enabled=True), self.expected(False, False, False)
                )

    def test_internal_validation(self):
        self.assertEqual(cache_plan("read", "update", "linux-x86_64"), self.expected(True, True, False))
        self.assertEqual(cache_plan("read", "update", "qnx-x86_64", qnx_enabled=True), self.expected(True, True, False))

    def test_maintenance(self):
        config = "linux-x86_64"
        self.assertEqual(cache_plan("maintenance", "update", config), self.expected(True, True, True))
        self.assertEqual(cache_plan("maintenance", "recreate-disk", config), self.expected(True, False, True))
        self.assertEqual(cache_plan("maintenance", "recreate-all", config), self.expected(False, False, True))
        self.assertEqual(
            cache_plan("maintenance", "update", "qnx-aarch64", qnx_enabled=True), self.expected(True, True, True)
        )

    def test_qnx_cache_requires_opt_in(self):
        for config in ("qnx-x86_64", "qnx-aarch64"):
            for access in ("read", "maintenance"):
                self.assertEqual(cache_plan(access, "update", config), self.expected(False, False, False))

    @staticmethod
    def expected(repository, disk, save):
        return {"restore_repository": repository, "restore_disk": disk, "save": save}


if __name__ == "__main__":
    unittest.main()
