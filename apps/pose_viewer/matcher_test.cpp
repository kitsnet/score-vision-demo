// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/matcher.h"
#include "interfaces/types.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include <gtest/gtest.h>
#include <memory>

namespace
{
using namespace vision;

class MatcherFixture : public testing::Test
{
  protected:
    void SetUp() override
    {
        fill_synthetic_frame(*frame, {1, 1});
        ASSERT_TRUE(valid(*frame));
        matcher.add_frame(*frame);
        pose = make_dummy_pose(*frame, 7);
        matcher.add_pose(pose);
    }

    Matcher matcher;
    std::unique_ptr<VideoFrame> frame = std::make_unique<VideoFrame>();
    PoseFrame pose{};
};

TEST_F(MatcherFixture, MatchesFrameAndPoseUntilTheyExpire)
{
    const auto [video, result] = matcher.match(pose.end_ns);
    ASSERT_NE(video, nullptr);
    ASSERT_NE(result, nullptr);
    EXPECT_EQ(video->id, frame->id);
    EXPECT_EQ(result->id, frame->id);
    EXPECT_EQ(matcher.match(pose.end_ns + 2'000'000'000ULL).second, nullptr);
}

TEST_F(MatcherFixture, CameraRestartRejectsOldPoseWithSameSequence)
{
    fill_synthetic_frame(*frame, {2, 1});
    matcher.add_frame(*frame);
    matcher.add_pose(pose);
    EXPECT_EQ(matcher.match(pose.end_ns).second, nullptr);
    EXPECT_EQ(matcher.retention({1, 1}), FrameRetention::Unavailable);

    const auto replacement = make_dummy_pose(*frame, 8);
    matcher.add_pose(replacement);
    const auto* result = matcher.match(replacement.end_ns).second;
    ASSERT_NE(result, nullptr);
    EXPECT_EQ(result->estimator_epoch, 8u);
}

TEST_F(MatcherFixture, EvictsOldestFrameAfterTwentyFourFrames)
{
    ASSERT_EQ(matcher.retention({1, 1}), FrameRetention::Retained);
    for (uint64_t sequence = 2; sequence <= 25; ++sequence)
    {
        frame->id.sequence = sequence;
        matcher.add_frame(*frame);
    }
    EXPECT_EQ(matcher.retention({1, 1}), FrameRetention::Evicted);
    EXPECT_EQ(matcher.retention({1, 2}), FrameRetention::Retained);
    EXPECT_EQ(matcher.retention({1, 26}), FrameRetention::Unavailable);
    EXPECT_EQ(matcher.match(pose.end_ns).second, nullptr);
}

TEST_F(MatcherFixture, RejectsFrameWithoutPixelData)
{
    frame->id.sequence = 2;
    frame->size_bytes = 0;
    EXPECT_FALSE(valid(*frame));
    matcher.add_frame(*frame);
    EXPECT_EQ(matcher.retention(frame->id), FrameRetention::Unavailable);
}
}  // namespace
