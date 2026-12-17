// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "apps/pose_viewer/live_presentation.h"
#include "apps/pose_viewer/matcher.h"
#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <optional>
#include <utility>

namespace vision
{
// Selected samples belong to the viewer and remain valid until the next update.
struct PresentationDecision
{
    bool clear{};
    const VideoFrame* frame{};
    const PoseFrame* pose{};
};

class Presentation
{
  public:
    explicit Presentation(std::optional<uint64_t> live_pose_age_ns)
    {
        if (live_pose_age_ns)
            live_.emplace(*live_pose_age_ns);
    }

    void add_frame(const VideoFrame& frame, uint64_t now)
    {
        if (live_)
            live_->add_frame(frame, now);
        else if (fresh(frame.capture_ns, now))
            matcher_.add_frame(frame);
    }

    void add_pose(const PoseFrame& pose, uint64_t now)
    {
        if (live_)
            live_->add_pose(pose, now);
        else
            matcher_.add_pose(pose);
    }

    PresentationDecision next(uint64_t now)
    {
        const auto* latest = live_ ? live_->latest(now) : matcher_.latest();
        if (!latest || !fresh(latest->capture_ns, now))
        {
            if (live_)
                live_->clear();
            else
                matcher_.clear();
            last_rendered_ = {};
            last_estimator_epoch_ = 0;
            return {!std::exchange(offline_, true)};
        }

        offline_ = false;
        auto [frame, pose] =
            live_ ? std::make_pair(live_->next(now, last_rendered_), live_->overlay(now)) : matcher_.match(now);
        if (!live_ && !frame)
            frame = latest;
        const auto estimator_epoch = pose ? pose->estimator_epoch : 0;
        if (!frame || (frame->id == last_rendered_ && estimator_epoch == last_estimator_epoch_))
            return {};
        last_rendered_ = frame->id;
        last_estimator_epoch_ = estimator_epoch;
        return {false, frame, pose};
    }

  private:
    Matcher matcher_;
    std::optional<LivePresentation> live_;
    FrameId last_rendered_{};
    uint64_t last_estimator_epoch_{};
    bool offline_{};
};
}  // namespace vision
