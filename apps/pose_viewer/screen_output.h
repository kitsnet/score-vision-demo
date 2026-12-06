// SPDX-License-Identifier: Apache-2.0
#pragma once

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

    void submit(unsigned width, unsigned height, uint64_t capture_ns, std::vector<uint8_t>& rgb);
    void clear();
    bool healthy();
    void report_stats();

  private:
    struct Presentation;
    std::unique_ptr<Presentation> presentation_;
};
}  // namespace vision
