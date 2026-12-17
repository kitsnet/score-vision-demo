# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Read complete Baselibs console lines and extract DIAG payloads."""

import re

LOG_APP_IDS = {
    "camera_provider": "CAM",
    "pose_estimator": "POSE",
    "pose_viewer": "VIEW",
    "vision_state_manager": "VSM",
}
DIAGNOSTIC = re.compile(r"\b(CAM|POSE|VIEW|VSM)\s+DIAG\s+log\s+\w+\s+verbose\s+\d+\s+(.*)")


def diagnostic(line):
    """Extract the App ID and payload from a Baselibs console record."""
    match = DIAGNOSTIC.search(line)
    return (match[1], match[2].strip()) if match else (None, "")


def complete_lines(content):
    # A writer may still be finishing the last line.
    return (content or b"").rpartition(b"\n")[0].decode(errors="replace").splitlines()
