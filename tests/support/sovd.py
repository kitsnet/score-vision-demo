# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Check the read-only OpenSOVD resource in standalone and managed deployments."""

RESOURCE = "/sovd/v1/apps/vision/data/pipeline.status"


def pipeline_status(result):
    assert result["id"] == "pipeline.status"
    data = result["data"]
    assert set(data) == {"camera", "pose"}
    camera, pose = data["camera"], data["pose"]
    if camera is not None:
        assert set(camera) == {"epoch", "sequence", "age_ms"}
        assert isinstance(camera["epoch"], str) and isinstance(camera["sequence"], str)
        assert 0 <= camera["age_ms"] < 1000
    if pose is not None:
        assert camera is not None
        assert set(pose) == {"estimator_epoch", "sequence", "age_ms", "inference_us"}
        assert isinstance(pose["estimator_epoch"], str) and isinstance(pose["sequence"], str)
        assert int(pose["sequence"]) <= int(camera["sequence"])
        assert 0 <= pose["age_ms"] < 1000
        assert pose["inference_us"] > 0
    return camera, pose
