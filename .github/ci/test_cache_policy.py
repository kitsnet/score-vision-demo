import unittest

from cache_policy import cache_plan


class CachePolicyTest(unittest.TestCase):
    def test_external_validation(self):
        for operation in ("update", "recreate-disk", "recreate-all"):
            self.assertEqual(cache_plan("none", operation), self.expected(False, False, False))

    def test_internal_validation(self):
        self.assertEqual(cache_plan("read", "update"), self.expected(True, True, False))

    def test_maintenance(self):
        self.assertEqual(cache_plan("maintenance", "update"), self.expected(True, True, True))
        self.assertEqual(cache_plan("maintenance", "recreate-disk"), self.expected(True, False, True))
        self.assertEqual(cache_plan("maintenance", "recreate-all"), self.expected(False, False, True))

    def test_qnx_cache_switch(self):
        for access in ("read", "maintenance"):
            self.assertEqual(cache_plan(access, "update", qnx_enabled=False), self.expected(False, False, False))

    @staticmethod
    def expected(repository, disk, save):
        return {"restore_repository": repository, "restore_disk": disk, "save": save}


if __name__ == "__main__":
    unittest.main()
