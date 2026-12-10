// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <memory>

namespace vision
{
struct InferenceTiming
{
    uint64_t preprocessed_ns;
    uint64_t inferred_ns;
    uint64_t finished_ns;
};

class MoveNet
{
  public:
    static constexpr unsigned default_long_edge = 256;
    static constexpr unsigned default_threads = 2;

    MoveNet(const char* library,
            const char* model,
            unsigned long_edge = default_long_edge,
            unsigned threads = default_threads);
    ~MoveNet();

    InferenceTiming estimate(const VideoFrame& frame, PoseFrame& pose);

  private:
    struct Interpreter;
    std::unique_ptr<Interpreter> interpreter_;
};
}  // namespace vision
