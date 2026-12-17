// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/screen_pixels.h"
#include <gtest/gtest.h>
#include <array>

TEST(ScreenPixelsTest, PacksBlueGreenRedAndOpaqueAlphaInByteOrder)
{
    const std::array<uint8_t, 9> rgb{255, 0, 0, 0, 0, 255, 20, 255, 50};
    const std::array<uint8_t, 12> expected{0, 0, 255, 255, 255, 0, 0, 255, 50, 255, 20, 255};
    std::array<uint8_t, 12> packed{};
    vision::pack_screen_rgba8888_row(rgb.data(), packed.data(), rgb.size() / 3);
    EXPECT_EQ(packed, expected);
}
