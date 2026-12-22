// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/hailo_stats.h"

#include <gtest/gtest.h>

namespace vision::hailo
{
namespace
{
TEST(HailoStats, IncludesTheBoundaryFrameAndCountsEmptyFrames)
{
    Stats stats{100};
    EXPECT_FALSE(stats.completed(5'000'000'099, 0));
    const auto report = stats.completed(5'000'000'100, 2);
    ASSERT_TRUE(report);
    EXPECT_EQ(report->frames, 2U);
    EXPECT_EQ(report->people, 2U);
    EXPECT_EQ(report->elapsed_ms, 5000U);
}

TEST(HailoStats, IncludesOutageTimeAndResetsAtTheActualReport)
{
    Stats stats{0};
    EXPECT_FALSE(stats.completed(1'000'000'000, 2));
    const auto resumed = stats.completed(12'345'678'900, 3);
    ASSERT_TRUE(resumed);
    EXPECT_EQ(resumed->frames, 2U);
    EXPECT_EQ(resumed->people, 5U);
    EXPECT_EQ(resumed->elapsed_ms, 12345U);

    EXPECT_FALSE(stats.completed(15'000'000'000, 0));
    const auto next = stats.completed(17'345'678'900, 0);
    ASSERT_TRUE(next);
    EXPECT_EQ(next->frames, 2U);
    EXPECT_EQ(next->people, 0U);
    EXPECT_EQ(next->elapsed_ms, 5000U);
}
}  // namespace
}  // namespace vision::hailo
