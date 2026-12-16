# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Frame identities and rendered image format shared by the scenarios."""

import re
from typing import NamedTuple

FRAME = re.compile(r"\b(FRAME|POSE|RAW|OVERLAY) (\d+) (\d+) (\d+)\b")
FRAME_APP_IDS = {"FRAME": "CAM", "POSE": "POSE", "RAW": "VIEW", "OVERLAY": "VIEW"}
PPM_HEADER = b"P6\n640 480\n255\n"


class FrameRecord(NamedTuple):
    camera_epoch: int
    sequence: int
    estimator_epoch: int


def frame_records(app_id, payload):
    for event, epoch, sequence, estimator in FRAME.findall(payload):
        assert app_id == FRAME_APP_IDS[event], (app_id, payload)
        yield event, FrameRecord(int(epoch), int(sequence), int(estimator))
