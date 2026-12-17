// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "libs/image/nv12_downscale.h"
#include <gtest/gtest.h>
#include <iterator>
#include <limits>
#include <memory>
#include <vector>

using namespace vision;

namespace
{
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
    ASSERT_TRUE(downscale_nv12_half(view, *frame));
    EXPECT_TRUE(valid(*frame));
    EXPECT_EQ(frame->width, 4u);
    EXPECT_EQ(frame->height, 4u);
    constexpr uint8_t expected[] = {6,  8,  10, 12, 26, 28,  30, 32,  46, 48,  50, 52,
                                    66, 68, 70, 72, 21, 107, 25, 115, 61, 127, 65, 135};
    for (std::size_t i = 0; i < std::size(expected); ++i)
        EXPECT_EQ(frame->pixels[i], expected[i]) << "byte " << i;
}

TEST(Nv12DownscaleTest, AveragesPackedLumaAndChroma)
{
    check_downscale(8, 8, 64);
}

TEST(Nv12DownscaleTest, SkipsPaddingBetweenRowsAndPlanes)
{
    check_downscale(13, 16, 113);
}

TEST(Nv12DownscaleTest, RejectsInvalidPlaneLayoutsAndDimensions)
{
    uint8_t pixels[24]{};
    auto frame = std::make_unique<VideoFrame>();
    EXPECT_FALSE(downscale_nv12_half({nullptr, 24, 4, 4, 4, 4, 16}, *frame));
    EXPECT_FALSE(downscale_nv12_half({pixels, 23, 4, 4, 4, 4, 16}, *frame));
    EXPECT_FALSE(downscale_nv12_half({pixels, 24, 4, 4, 4, 4, 15}, *frame));
    EXPECT_FALSE(downscale_nv12_half({pixels, 24, 4, 4, 4, 3, 16}, *frame));
    EXPECT_FALSE(downscale_nv12_half({pixels, 24, 6, 4, 6, 6, 24}, *frame));
    EXPECT_FALSE(downscale_nv12_half({pixels, 24, 4, 4, std::numeric_limits<std::size_t>::max(), 4, 16}, *frame));
    EXPECT_FALSE(downscale_nv12_half({pixels, 24, 2 * max_width + 4, 4, 4, 4, 16}, *frame));
}
}  // namespace
