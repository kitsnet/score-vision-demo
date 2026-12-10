// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <memory>

namespace vision
{
class LivePresentation
{
  public:
    static constexpr uint64_t default_pose_age_ns = 250'000'000;

    explicit LivePresentation(uint64_t pose_age_ns) : pose_age_ns_(pose_age_ns) {}

    void add_frame(const VideoFrame& frame, uint64_t now)
    {
        if (!frame.id.epoch || !frame.id.sequence || !valid(frame) || !fresh(frame.capture_ns, now) ||
            frame.capture_ns <= last_capture_ns_ ||
            (frame.id.epoch == last_frame_.epoch && frame.id.sequence <= last_frame_.sequence))
            return;

        if (!camera_online_ || frame.id.epoch != last_frame_.epoch || !fresh(last_capture_ns_, frame.capture_ns))
        {
            pose_ = {};
            stream_start_ns_ = frame.capture_ns;
        }
        *frame_ = frame;
        last_frame_ = frame.id;
        last_capture_ns_ = frame.capture_ns;
        camera_online_ = true;
    }

    void add_pose(const PoseFrame& pose, uint64_t now)
    {
        const bool latest_source = pose.id == last_frame_;
        if (!latest(now) || pose.id.epoch != last_frame_.epoch || !pose.id.sequence || !pose.estimator_epoch ||
            pose.count > pose.people.size() || pose.id.sequence > last_frame_.sequence ||
            pose.capture_ns < stream_start_ns_ || pose.capture_ns > last_capture_ns_ ||
            latest_source != (pose.capture_ns == last_capture_ns_) || pose.capture_ns > pose.start_ns ||
            pose.start_ns > pose.end_ns || pose.end_ns > now)
            return;

        // A replacement can process the same source frame. Its work starts
        // after the previous instance's result, and source order never regresses.
        const bool same_source = pose.id == pose_.id;
        if (pose.id.sequence < pose_.id.sequence || pose.capture_ns < pose_.capture_ns || pose.end_ns <= pose_.end_ns ||
            pose.start_ns < pose_.end_ns || (same_source && pose.estimator_epoch == pose_.estimator_epoch) ||
            same_source != (pose.capture_ns == pose_.capture_ns))
            return;

        const auto normalized = [](float value) {
            return value >= 0.f && value <= 1.f;
        };
        for (unsigned person = 0; person < pose.count; ++person)
        {
            if (!normalized(pose.people[person].confidence))
                return;
            for (const auto& point : pose.people[person].points)
                if (!normalized(point.x) || !normalized(point.y) || !normalized(point.confidence))
                    return;
        }
        pose_ = pose;
    }

    const VideoFrame* latest(uint64_t now) const
    {
        return camera_online_ && fresh(last_capture_ns_, now) ? frame_.get() : nullptr;
    }

    const VideoFrame* next(uint64_t now, FrameId last_rendered) const
    {
        return last_frame_ != last_rendered ? latest(now) : nullptr;
    }

    const PoseFrame* overlay(uint64_t now) const
    {
        return latest(now) && pose_.count && fresh(pose_.capture_ns, now, pose_age_ns_) ? &pose_ : nullptr;
    }

    void clear()
    {
        camera_online_ = false;
        pose_ = {};
    }

  private:
    const uint64_t pose_age_ns_;
    std::unique_ptr<VideoFrame> frame_ = std::make_unique<VideoFrame>();
    FrameId last_frame_{};
    uint64_t last_capture_ns_{}, stream_start_ns_{};
    bool camera_online_{};
    PoseFrame pose_{};
};
}  // namespace vision
