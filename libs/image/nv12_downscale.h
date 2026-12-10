// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <cstddef>

namespace vision
{
struct Nv12View
{
    const uint8_t* pixels;
    std::size_t size_bytes;
    unsigned width, height;
    std::size_t y_stride, uv_stride, uv_offset;
};

// Halve both dimensions with a 2 × 2 box filter on each plane. The result is tightly packed.
bool downscale_nv12_half(const Nv12View& source, VideoFrame& output);
}  // namespace vision
