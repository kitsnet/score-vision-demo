// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <cstdint>

namespace vision
{
// Plain C ABI shared with main.rs. Never forward a LoLa sample pointer.
struct Snapshot
{
    uint64_t camera_epoch{}, camera_sequence{}, camera_age_ms{};
    uint64_t estimator_epoch{}, pose_sequence{}, pose_age_ms{}, inference_us{};
};

inline Snapshot reading(const PipelineSnapshot& sample, uint64_t now)
{
    if (!sample.camera_epoch || !sample.camera_sequence || !fresh(sample.camera_capture_ns, now))
        return {};
    Snapshot result{sample.camera_epoch, sample.camera_sequence, (now - sample.camera_capture_ns) / 1'000'000};
    if (sample.estimator_epoch && sample.pose_sequence && sample.pose_sequence <= sample.camera_sequence &&
        sample.pose_capture_ns <= sample.camera_capture_ns &&
        (sample.pose_sequence == sample.camera_sequence) == (sample.pose_capture_ns == sample.camera_capture_ns) &&
        fresh(sample.pose_capture_ns, now))
    {
        result.estimator_epoch = sample.estimator_epoch;
        result.pose_sequence = sample.pose_sequence;
        result.pose_age_ms = (now - sample.pose_capture_ns) / 1'000'000;
        result.inference_us = sample.inference_us;
    }
    return result;
}
}  // namespace vision
