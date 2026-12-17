// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/yolo_pose.h"
#include <gtest/gtest.h>
#include <algorithm>
#include <memory>

namespace vision::yolo
{
namespace
{
TEST(YoloInput, CentersWideNv12AndConvertsLimitedRange)
{
    auto frame = std::make_unique<VideoFrame>();
    frame->width = frame->y_stride = frame->uv_stride = 640;
    frame->height = 360;
    frame->uv_offset = 640 * 360;
    frame->size_bytes = frame->uv_offset * 3 / 2;
    std::fill_n(frame->pixels.begin(), frame->uv_offset, 235);
    std::fill_n(frame->pixels.begin() + frame->uv_offset, frame->uv_offset / 2, 128);
    std::vector<uint8_t> rgb;
    const auto crop = prepare(*frame, rgb);
    ASSERT_EQ(rgb.size(), 640u * 640 * 3);
    EXPECT_EQ(crop.top, 140u);
    EXPECT_EQ(crop.height, 360u);
    EXPECT_EQ(rgb[140 * 640 * 3 - 1], 114);
    EXPECT_EQ(rgb[140 * 640 * 3], 255);
    EXPECT_EQ(rgb[500 * 640 * 3], 114);
}
class YoloPose : public testing::Test
{
  protected:
    Heads heads{Head(80), Head(40), Head(20)};
    PoseFrame pose{};
    Letterbox crop{640, 360, 0, 140};
    void SetUp() override
    {
        for (auto& h : heads)
        {
            h.scores.scale = 0.005f;
            h.boxes.scale = 0.1f;
            h.joints.scale = 0.25f;
            h.joints.zero = 1000.f;
        }
    }
};
TEST_F(YoloPose, RejectsLowScoresAndClearsPreviousCount)
{
    pose.count = 4;
    heads[2].scores.data[1] = 60;
    decode(heads, crop, pose);
    EXPECT_EQ(pose.count, 0u);
}
TEST_F(YoloPose, DecodesQuantizedJointsAndExcludesPadding)
{
    auto& head = heads[1];
    constexpr unsigned center = 20 * 40 + 20;
    head.scores.data[center] = 180;
    auto* joint = head.joints.data.data() + center * 51;
    joint[0] = 1001;
    joint[1] = 1000;
    joint[2] = 1000;
    joint[3] = 1000;
    joint[4] = 975;  // Row 120 is above the first camera row at 140.
    joint[5] = 1005;
    decode(heads, crop, pose);
    ASSERT_EQ(pose.count, 1u);
    const auto& person = pose.people[0];
    EXPECT_FLOAT_EQ(person.confidence, 0.9f);
    EXPECT_FLOAT_EQ(person.points[0].x, 328.f / 640);
    EXPECT_FLOAT_EQ(person.points[0].y, 0.5f);
    EXPECT_FLOAT_EQ(person.points[0].confidence, 0.5f);
    EXPECT_FLOAT_EQ(person.points[1].confidence, 0.f);
}
TEST_F(YoloPose, SuppressesAcrossGridsAndKeepsDistantPerson)
{
    for (auto& h : heads)
    {
        const unsigned center = h.grid / 2 * (h.grid + 1);
        h.scores.data[center] = 100 + h.grid;
        for (unsigned side = 0; side < 4; ++side)
            h.boxes.data[center * 64 + side * 16 + h.grid / 10] = 255;
    }
    heads[0].scores.data[20 * 80 + 5] = 150;
    decode(heads, crop, pose);
    ASSERT_EQ(pose.count, 2u);
    EXPECT_FLOAT_EQ(pose.people[0].confidence, 0.9f);
    EXPECT_FLOAT_EQ(pose.people[1].confidence, 0.75f);
}
TEST_F(YoloPose, BoundsOutputToEventCapacity)
{
    auto& head = heads[0];
    for (unsigned i = 0; i < 80; i += 4)
    {
        head.scores.data[i] = 150;
        for (unsigned side = 0; side < 4; ++side)
            head.boxes.data[i * 64 + side * 16 + 1] = 255;
    }
    decode(heads, crop, pose);
    EXPECT_EQ(pose.count, pose.people.size());
}
}  // namespace
}  // namespace vision::yolo
