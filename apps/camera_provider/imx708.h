// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <memory>

namespace vision
{
class Imx708
{
  public:
    Imx708();
    ~Imx708();

    bool take(std::unique_ptr<VideoFrame>& frame);
    bool healthy();
    void report_stats(uint64_t published, uint64_t publish_drops);

  private:
    struct Capture;
    std::unique_ptr<Capture> capture_;
};
}  // namespace vision
