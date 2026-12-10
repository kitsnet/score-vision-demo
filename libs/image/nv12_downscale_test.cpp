// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "libs/image/nv12_downscale.h"
#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <limits>
#include <memory>
#include <vector>

using namespace vision;

namespace
{
void check(bool condition, const char* message)
{
    if (!condition)
    {
        std::cerr << message << '\n';
        std::exit(1);
    }
}

void check_downscale(unsigned y_stride, unsigned uv_stride, unsigned uv_offset)
{
    constexpr unsigned width = 8, height = 8;
    std::vector<uint8_t> pixels(uv_offset + 3 * uv_stride + width, 255);
    for (unsigned y = 0; y < height; ++y)
        for (unsigned x = 0; x < width; ++x)
            pixels[y * y_stride + x] = y * 10 + x;
    for (unsigned y = 0; y < height / 2; ++y)
        for (unsigned x = 0; x < width / 2; ++x)
        {
            const auto idx = uv_offset + y * uv_stride + 2 * x;
            pixels[idx] = 10 + 20 * y + 2 * x;
            pixels[idx + 1] = 100 + 10 * y + 4 * x;
        }
    const Nv12View view{pixels.data(), pixels.size(), width, height, y_stride, uv_stride, uv_offset};
    auto frame = std::make_unique<VideoFrame>();
    check(downscale_nv12_half(view, *frame), "valid NV12 rejected");
    check(valid(*frame) && frame->width == 4 && frame->height == 4, "wrong packed geometry");
    constexpr uint8_t expected[] = {6,  8,  10, 12, 26, 28,  30, 32,  46, 48,  50, 52,
                                    66, 68, 70, 72, 21, 107, 25, 115, 61, 127, 65, 135};
    check(std::equal(std::begin(expected), std::end(expected), frame->pixels.begin()), "incorrect luma or UV average");
}
}  // namespace

int main()
{
    check_downscale(8, 8, 64);
    check_downscale(13, 16, 113);
    uint8_t pixels[24]{};
    auto frame = std::make_unique<VideoFrame>();
    const auto rejects = [&](Nv12View view) {
        check(!downscale_nv12_half(view, *frame), "invalid NV12 accepted");
    };
    rejects({nullptr, 24, 4, 4, 4, 4, 16});
    rejects({pixels, 23, 4, 4, 4, 4, 16});
    rejects({pixels, 24, 4, 4, 4, 4, 15});
    rejects({pixels, 24, 4, 4, 4, 3, 16});
    rejects({pixels, 24, 6, 4, 6, 6, 24});
    rejects({pixels, 24, 4, 4, std::numeric_limits<std::size_t>::max(), 4, 16});
    rejects({pixels, 24, 2 * max_width + 4, 4, 4, 4, 16});
}
