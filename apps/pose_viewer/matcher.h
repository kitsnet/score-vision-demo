// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <cstddef>
#include <deque>
#include <memory>
#include <utility>

namespace vision
{
class Matcher
{
    static constexpr std::size_t history_size = 24;
    static constexpr uint64_t max_pose_age_ns = 600'000'000;
    std::deque<std::unique_ptr<VideoFrame>> frames_;
    std::deque<PoseFrame> poses_;
    uint64_t epoch_{};

  public:
    void clear()
    {
        frames_.clear();
        poses_.clear();
        epoch_ = 0;
    }
    void add_frame(const VideoFrame& frame)
    {
        if (!valid(frame))
            return;
        if (epoch_ != frame.id.epoch)
        {
            clear();
            epoch_ = frame.id.epoch;
        }
        if (!frames_.empty() && frames_.back()->id == frame.id)
            return;
        frames_.push_back(std::make_unique<VideoFrame>(frame));
        if (frames_.size() > history_size)
            frames_.pop_front();
    }
    void add_pose(const PoseFrame& pose)
    {
        if (pose.id.epoch == epoch_ && pose.count <= pose.people.size())
        {
            poses_.push_back(pose);
            if (poses_.size() > history_size)
                poses_.pop_front();
        }
    }
    std::pair<const VideoFrame*, const PoseFrame*> match(uint64_t now) const
    {
        for (auto frame = frames_.rbegin(); frame != frames_.rend(); ++frame)
            for (auto pose = poses_.rbegin(); pose != poses_.rend(); ++pose)
                if ((*frame)->id == pose->id && fresh(pose->capture_ns, now) &&
                    fresh(pose->end_ns, now, max_pose_age_ns))
                    return {frame->get(), &*pose};
        return {nullptr, nullptr};
    }
    const VideoFrame* latest() const
    {
        return frames_.empty() ? nullptr : frames_.back().get();
    }
};
}  // namespace vision
