// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <cstdint>
#include <memory>
#include <vector>

namespace vision
{
class ScreenOutput
{
  public:
    ScreenOutput();
    ~ScreenOutput();

    void submit(const VideoFrame& frame, uint64_t estimator_epoch, std::vector<uint8_t>& rgb);
    void clear();
    bool healthy();
    void report_stats();

  private:
    struct Presentation;
    std::unique_ptr<Presentation> presentation_;
};
}  // namespace vision
