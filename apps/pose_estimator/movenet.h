// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <memory>

namespace vision
{
class MoveNet
{
  public:
    static constexpr unsigned default_long_edge = 256;

    MoveNet(const char* library, const char* model, unsigned long_edge = default_long_edge);
    ~MoveNet();

    void estimate(const VideoFrame& frame, PoseFrame& pose);

  private:
    struct Interpreter;
    std::unique_ptr<Interpreter> interpreter_;
};
}  // namespace vision
