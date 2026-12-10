// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <atomic>
#include <memory>
#include <vector>

namespace vision
{
class StatusHud
{
  public:
    explicit StatusHud(bool managed);
    ~StatusHud();

    void observe_pose(const PoseFrame& pose, uint64_t now) noexcept;
    void presented() noexcept
    {
        video_posts_.fetch_add(1, std::memory_order_relaxed);
    }
    void draw(unsigned width, unsigned height, std::vector<uint8_t>& rgb);

  private:
    std::atomic<uint64_t> video_posts_{}, pose_results_{}, latest_pose_{};
    struct Display;
    std::unique_ptr<Display> display_;
};
}  // namespace vision
