// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <cstdint>
#include <memory>
#include <vector>

namespace vision
{
class StatusHud;

class ScreenOutput
{
  public:
    ScreenOutput(uint64_t pose_age_ns, StatusHud* hud);
    ~ScreenOutput();

    void submit(const VideoFrame& frame, const PoseFrame* pose, std::vector<uint8_t>& rgb);
    void clear();
    bool healthy();
    void report_stats();

  private:
    struct Presentation;
    std::unique_ptr<Presentation> presentation_;
};
}  // namespace vision
