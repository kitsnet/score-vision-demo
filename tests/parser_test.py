# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Portable checks for the console and DLT records used by integration tests."""

import struct
import unittest

from tests.dlt import diagnostic_records
from tests.support.diagnostics import complete_lines, diagnostic
from tests.support.frames import FrameRecord, frame_records


class ConsoleTest(unittest.TestCase):
    def test_snapshot_ignores_unfinished_record(self):
        log = (
            b"startup\xff\n"
            b"2026/12/16 21:01:17.4877308 93088 000 ECU1 VSM DIAG log info verbose 1 "
            b"READY vision_state_manager 438297 uid=21004 gid=21004 supplementary_groups=0 \r\n"
            b"VIEW DIAG"
        )
        self.assertEqual(complete_lines(None), [])
        self.assertEqual(complete_lines(b"unfinished"), [])
        self.assertEqual(
            list(map(diagnostic, complete_lines(log))),
            [
                (None, ""),
                ("VSM", "READY vision_state_manager 438297 uid=21004 gid=21004 supplementary_groups=0"),
            ],
        )

    def test_only_vision_diagnostics(self):
        for prefix in ("VIEW MAIN", "OTHER DIAG", "WEBCAM DIAG"):
            self.assertEqual(diagnostic(f"{prefix} log info verbose 1 CAMERA_OFFLINE"), (None, ""))

    def test_frame_identity(self):
        for app, kind, estimator in (
            ("CAM", "FRAME", 0),
            ("POSE", "POSE", 8),
            ("VIEW", "RAW", 0),
            ("VIEW", "OVERLAY", 8),
        ):
            with self.subTest(kind=kind):
                line = f"[42] {app}  DIAG log debug verbose 4 {kind} 18446744073709551615 12 {estimator}"
                self.assertEqual(
                    list(frame_records(*diagnostic(line))),
                    [(kind, FrameRecord(2**64 - 1, 12, estimator))],
                )

    def test_wrong_publisher_and_incomplete_payload(self):
        with self.assertRaises(AssertionError):
            list(frame_records("CAM", "OVERLAY 1 2 3"))
        self.assertEqual(list(frame_records("VIEW", "RAW 1 2")), [])


class DltTest(unittest.TestCase):
    @staticmethod
    def message(app, context=b"DIAG"):
        # DLTv1 verbose log with a string and three little-endian uint64 arguments.
        payload = struct.pack("<IH", 0x200, 6) + b"FRAME\0"
        payload += b"".join(struct.pack("<IQ", 0x44, value) for value in (42, 7, 0))
        return struct.pack("!BBHBB4s4s", 0x21, 0, 14 + len(payload), 0x51, 4, app, context) + payload

    def test_filter_concatenated_records(self):
        data = self.message(b"TEST") + self.message(b"CAM", b"MAIN") + self.message(b"CAM")
        self.assertEqual(list(diagnostic_records(data)), [("CAM", "FRAME 42 7 0")])

    def test_truncated_datagram(self):
        with self.assertRaises(ValueError):
            list(diagnostic_records(self.message(b"CAM")[:-1]))


if __name__ == "__main__":
    unittest.main()
