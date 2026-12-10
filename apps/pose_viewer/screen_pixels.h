// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstddef>
#include <cstdint>

namespace vision
{
inline void pack_screen_rgba8888_row(const uint8_t* rgb, uint8_t* pixels, std::size_t width)
{
    // Screen RGBA8888 is packed as 0xAARRGGBB. The Pi stores the blue byte first.
    for (std::size_t x = 0; x < width; ++x)
    {
        pixels[0] = rgb[2];
        pixels[1] = rgb[1];
        pixels[2] = rgb[0];
        pixels[3] = 255;
        rgb += 3;
        pixels += 4;
    }
}
}  // namespace vision
