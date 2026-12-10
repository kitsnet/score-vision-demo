// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <algorithm>

namespace vision
{
inline std::array<uint8_t, 3> nv12_rgb(const VideoFrame& frame, unsigned x, unsigned y)
{
    // Limited-range BT.601. Each 2 × 2 luma block shares an interleaved UV pair.
    const auto uv = frame.uv_offset + (y / 2) * frame.uv_stride + (x & ~1u);
    const int luma = std::max(0, int(frame.pixels[y * frame.y_stride + x]) - 16);
    const int u = int(frame.pixels[uv]) - 128;
    const int v = int(frame.pixels[uv + 1]) - 128;
    const auto byte = [](int channel) {
        return uint8_t(std::clamp(channel, 0, 255));
    };
    return {byte((298 * luma + 409 * v + 128) >> 8),
            byte((298 * luma - 100 * u - 208 * v + 128) >> 8),
            byte((298 * luma + 516 * u + 128) >> 8)};
}
}  // namespace vision
