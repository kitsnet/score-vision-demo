// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "apps/pose_estimator/inference_timing.h"
#include "interfaces/types.h"

namespace vision::hailo
{
constexpr char endpoint[] = "vision-hailo";
constexpr uint16_t infer = 0x500;
struct Result
{
    PoseFrame pose;
    InferenceTiming timing;
};
}  // namespace vision::hailo
