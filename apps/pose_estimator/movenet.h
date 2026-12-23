// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "apps/pose_estimator/inference_timing.h"
#include "interfaces/types.h"
#include "libs/application/error.h"
#include <memory>

namespace vision
{
class MoveNet
{
  public:
    static constexpr unsigned default_long_edge = 256;
    static constexpr unsigned default_threads = 2;

    static score::Result<MoveNet> load(const char* library,
                                       const char* model,
                                       unsigned long_edge = default_long_edge,
                                       unsigned threads = default_threads);
    MoveNet(MoveNet&&) noexcept;
    ~MoveNet();

    score::Result<InferenceTiming> estimate(const VideoFrame& frame, PoseFrame& pose);

  private:
    struct Interpreter;
    explicit MoveNet(std::unique_ptr<Interpreter> interpreter);
    std::unique_ptr<Interpreter> interpreter_;
};
}  // namespace vision
