// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "apps/sovd_gateway/reading.h"
#include "interfaces/types.h"
#include <gtest/gtest.h>

namespace vision
{
namespace
{
constexpr uint64_t ms = 1'000'000;
constexpr PipelineSnapshot sample{1, 4, 1100 * ms, 7, 1, 1000 * ms, 65'000};

TEST(Reading, AgesAndExpiresCachedSamplesWithoutNewEvents)
{
    const auto value = reading(sample, 1105 * ms);
    EXPECT_EQ(value.camera_epoch, 1);
    EXPECT_EQ(value.camera_sequence, 4);
    EXPECT_EQ(value.camera_age_ms, 5);
    EXPECT_EQ(value.estimator_epoch, 7);
    EXPECT_EQ(value.pose_sequence, 1);
    EXPECT_EQ(value.pose_age_ms, 105);
    EXPECT_EQ(value.inference_us, 65'000);
    EXPECT_EQ(reading(sample, 2000 * ms).estimator_epoch, 0);
    EXPECT_EQ(reading(sample, 2000 * ms).camera_epoch, 1);
    EXPECT_EQ(reading(sample, 2100 * ms).camera_epoch, 0);
    EXPECT_EQ(reading(sample, 2100 * ms).estimator_epoch, 0);
}

TEST(Reading, RejectsAbsentFutureAndInconsistentSamples)
{
    EXPECT_EQ(reading({}, 1100 * ms).camera_epoch, 0);
    EXPECT_EQ(reading(sample, 1099 * ms).camera_epoch, 0);
    auto invalid = sample;
    invalid.pose_sequence = 5;
    EXPECT_EQ(reading(invalid, 1100 * ms).estimator_epoch, 0);
    invalid.pose_sequence = sample.camera_sequence;
    EXPECT_EQ(reading(invalid, 1100 * ms).estimator_epoch, 0);
    invalid = sample;
    invalid.pose_capture_ns = 1101 * ms;
    EXPECT_EQ(reading(invalid, 1200 * ms).estimator_epoch, 0);
}
}  // namespace
}  // namespace vision
