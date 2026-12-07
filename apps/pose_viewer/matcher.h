// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <algorithm>
#include <cstddef>
#include <deque>
#include <memory>
#include <utility>

namespace vision
{
enum class FrameRetention
{
    Retained,
    Evicted,
    Unavailable,
};

class Matcher
{
    static constexpr std::size_t history_size = 24;
    static constexpr uint64_t max_pose_age_ns = 600'000'000;
    std::deque<std::unique_ptr<VideoFrame>> frames_;
    std::deque<PoseFrame> poses_;
    uint64_t epoch_{};

    const PoseFrame* pose_for(FrameId id, uint64_t now, bool require_people = false) const
    {
        for (auto pose = poses_.rbegin(); pose != poses_.rend(); ++pose)
            if (id == pose->id && (!require_people || pose->count > 0) && fresh(pose->capture_ns, now) &&
                fresh(pose->end_ns, now, max_pose_age_ns))
                return &*pose;
        return nullptr;
    }

  public:
    static constexpr uint64_t playback_delay_ns = 250'000'000;
    static constexpr uint64_t overlay_hold_ns = 160'000'000;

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
            if (const auto* pose = pose_for((*frame)->id, now))
                return {frame->get(), pose};
        return {nullptr, nullptr};
    }
    std::pair<const VideoFrame*, const PoseFrame*> playback(uint64_t now, FrameId last, bool holding_overlay) const
    {
        const VideoFrame* raw = nullptr;
        for (auto frame = frames_.rbegin(); frame != frames_.rend(); ++frame)
        {
            const auto& candidate = **frame;
            if ((candidate.id.epoch == last.epoch && candidate.id.sequence <= last.sequence) ||
                !fresh(candidate.capture_ns, now) || now - candidate.capture_ns < playback_delay_ns)
                continue;
            if (const auto* pose = pose_for(candidate.id, now, true))
                return {&candidate, pose};
            if (!raw)
                raw = &candidate;
        }
        return {holding_overlay ? nullptr : raw, nullptr};
    }
    const VideoFrame* latest() const
    {
        return frames_.empty() ? nullptr : frames_.back().get();
    }
    FrameRetention retention(FrameId id) const
    {
        if (frames_.empty() || id.epoch != epoch_)
            return FrameRetention::Unavailable;
        if (frames_.size() == history_size && id.sequence < frames_.front()->id.sequence)
            return FrameRetention::Evicted;
        const auto found = std::find_if(frames_.begin(), frames_.end(), [&](const auto& frame) {
            return frame->id == id;
        });
        return found == frames_.end() ? FrameRetention::Unavailable : FrameRetention::Retained;
    }
};
}  // namespace vision
