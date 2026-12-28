// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <cstdint>

namespace vision
{
// Plain C ABI shared with main.rs. A zero epoch means there is no fresh sample.
struct Snapshot
{
    uint64_t camera_epoch{}, camera_sequence{}, camera_age_ms{};
    uint64_t estimator_epoch{}, pose_sequence{}, pose_age_ms{}, inference_us{};
};

class Pipeline
{
  public:
    void observe(const VideoFrame& frame, uint64_t now)
    {
        if (!valid(frame) || !frame.id.epoch || !frame.id.sequence || !fresh(frame.capture_ns, now) ||
            frame.capture_ns <= camera_ns_ ||
            (frame.id.epoch == camera_.epoch && frame.id.sequence <= camera_.sequence))
            return;

        if (frame.id.epoch != camera_.epoch || !fresh(camera_ns_, frame.capture_ns))
        {
            stream_start_ = frame.capture_ns;
            pose_ = {};
        }
        camera_ = frame.id;
        camera_ns_ = frame.capture_ns;
    }

    void observe(const PoseFrame& pose, uint64_t now)
    {
        // The pose may lag behind video, but it must belong to this stream.
        if (!pose.estimator_epoch || !pose.id.sequence || pose.id.epoch != camera_.epoch ||
            pose.id.sequence > camera_.sequence || !fresh(pose.capture_ns, now) || pose.capture_ns < stream_start_ ||
            pose.capture_ns > camera_ns_ || (pose.id == camera_) != (pose.capture_ns == camera_ns_))
            return;
        if (pose.count > pose.people.size() || pose.capture_ns > pose.start_ns || pose.start_ns > pose.end_ns ||
            pose.end_ns > now)
            return;

        // Only a replacement estimator may report another result for the same frame.
        const bool same_source = pose.id.sequence == pose_.sequence;
        if (pose.start_ns < pose_.end || pose.end_ns <= pose_.end || pose.id.sequence < pose_.sequence ||
            pose.capture_ns < pose_.capture || same_source != (pose.capture_ns == pose_.capture) ||
            (same_source && pose.estimator_epoch == pose_.epoch))
            return;
        pose_ = {pose.estimator_epoch, pose.id.sequence, pose.capture_ns, pose.start_ns, pose.end_ns};
    }

    Snapshot read(uint64_t now) const
    {
        if (!fresh(camera_ns_, now))
            return {};
        Snapshot result{camera_.epoch, camera_.sequence, (now - camera_ns_) / 1'000'000};
        if (fresh(pose_.capture, now))
        {
            result.estimator_epoch = pose_.epoch;
            result.pose_sequence = pose_.sequence;
            result.pose_age_ms = (now - pose_.capture) / 1'000'000;
            result.inference_us = (pose_.end - pose_.start) / 1'000;
        }
        return result;
    }

  private:
    FrameId camera_{};
    uint64_t camera_ns_{}, stream_start_{};
    struct
    {
        uint64_t epoch{}, sequence{}, capture{}, start{}, end{};
    } pose_;
};
}  // namespace vision
