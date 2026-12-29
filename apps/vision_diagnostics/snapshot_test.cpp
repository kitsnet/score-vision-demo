// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "apps/vision_diagnostics/snapshot.h"
#include "interfaces/types.h"
#include <gtest/gtest.h>
#include <memory>

namespace vision
{
namespace
{
constexpr uint64_t ms = 1'000'000;
constexpr uint64_t start = 2'000 * ms;
constexpr uint64_t finish = start + 75 * ms;

struct SnapshotFixture : testing::Test
{
    Pipeline pipeline;
    std::unique_ptr<VideoFrame> source = std::make_unique<VideoFrame>();
    PoseFrame pose{{1, 1}, 7, start, start + 10 * ms, finish};

    void SetUp() override
    {
        source->id = {1, 1};
        source->capture_ns = start;
        source->width = source->height = source->y_stride = source->uv_stride = 8;
        source->uv_offset = 64;
        source->size_bytes = 96;
    }
};

TEST_F(SnapshotFixture, EmptySceneIsFreshAndExpiresIndependentlyOfVideo)
{
    EXPECT_EQ(pipeline.read(start).camera_epoch, 0);
    pipeline.observe(*source, start);
    pipeline.observe(pose, finish);
    source->id.sequence = 4;
    source->capture_ns += 100 * ms;
    pipeline.observe(*source, source->capture_ns);
    const auto sample = pipeline.read(start + 105 * ms);
    EXPECT_EQ(sample.camera_epoch, 1);
    EXPECT_EQ(sample.camera_sequence, 4);
    EXPECT_EQ(sample.camera_capture_ns, source->capture_ns);
    EXPECT_EQ(sample.estimator_epoch, 7);
    EXPECT_EQ(sample.pose_sequence, 1);
    EXPECT_EQ(sample.pose_capture_ns, start);
    EXPECT_EQ(sample.inference_us, 65'000);
    EXPECT_EQ(pipeline.read(start + 1000 * ms).estimator_epoch, 0);
    EXPECT_EQ(pipeline.read(start + 1000 * ms).camera_epoch, 1);
    EXPECT_EQ(pipeline.read(start + 1100 * ms).camera_epoch, 0);
}

TEST_F(SnapshotFixture, ReplacementCanProcessSameFrameButOldResultsCannotReturn)
{
    pipeline.observe(*source, start);
    pipeline.observe(pose, finish);
    auto replacement = pose;
    replacement.estimator_epoch = 8;
    replacement.start_ns = finish;
    replacement.end_ns = finish + ms;
    pipeline.observe(replacement, replacement.end_ns);
    pipeline.observe(pose, replacement.end_ns);
    EXPECT_EQ(pipeline.read(replacement.end_ns).estimator_epoch, 8);

    source->id.epoch = 2;
    source->capture_ns = finish + 2 * ms;
    pipeline.observe(*source, source->capture_ns);
    pipeline.observe(replacement, source->capture_ns);
    EXPECT_EQ(pipeline.read(source->capture_ns).camera_epoch, 2);
    EXPECT_EQ(pipeline.read(source->capture_ns).estimator_epoch, 0);
}

TEST_F(SnapshotFixture, RejectsInvalidAndOutOfOrderSamples)
{
    source->size_bytes = 0;
    pipeline.observe(*source, start);
    EXPECT_EQ(pipeline.read(start).camera_epoch, 0);
    source->size_bytes = 96;
    pipeline.observe(*source, start - 1);
    EXPECT_EQ(pipeline.read(start).camera_epoch, 0);
    pipeline.observe(*source, start);
    pipeline.observe(pose, finish - 1);
    EXPECT_EQ(pipeline.read(finish).estimator_epoch, 0);
    pose.start_ns = finish + 1;
    pipeline.observe(pose, finish);
    EXPECT_EQ(pipeline.read(finish).estimator_epoch, 0);
    pose.start_ns = start;
    pose.id.sequence = 2;
    pipeline.observe(pose, finish);
    EXPECT_EQ(pipeline.read(finish).estimator_epoch, 0);
    source->capture_ns += ms;
    pipeline.observe(*source, finish);
    EXPECT_EQ(pipeline.read(finish).camera_capture_ns, start);
}
}  // namespace
}  // namespace vision
