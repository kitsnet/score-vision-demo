// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/ppm_output.h"
#include "apps/pose_viewer/presentation.h"
#include "apps/pose_viewer/viewer_settings.h"
#include "interfaces/types.h"
#include "libs/application/error.h"
#include <gmock/gmock.h>
#include <gtest/gtest.h>
#include <filesystem>
#include <memory>
#include <optional>

namespace
{
using namespace vision;
using testing::StartsWith;
constexpr uint64_t ms = 1'000'000;
constexpr uint64_t start = 2000 * ms;

TEST(ViewerSettingsTest, DefaultsToExactPpmWithoutHud)
{
    const auto ppm = viewer_settings(nullptr, nullptr, nullptr, nullptr, nullptr);
    ASSERT_TRUE(ppm.has_value());
    EXPECT_FALSE(ppm->screen);
    EXPECT_FALSE(ppm->hud);
    EXPECT_FALSE(ppm->live_pose_age_ns.has_value());
    EXPECT_STREQ(ppm->output, "latest.ppm");
}

TEST(ViewerSettingsTest, ScreenDefaultsToLiveWithoutPpm)
{
    const auto screen = viewer_settings(nullptr, "screen", nullptr, "1", nullptr);
    ASSERT_TRUE(screen.has_value());
    EXPECT_TRUE(screen->screen);
    EXPECT_TRUE(screen->hud);
    EXPECT_EQ(screen->output, nullptr);
    EXPECT_EQ(screen->live_pose_age_ns, 250 * ms);
}

TEST(ViewerSettingsTest, ExactScreenWithPpmIgnoresLiveAge)
{
    const auto both = viewer_settings("test.ppm", "screen", "exact", "0", "ignored");
    ASSERT_TRUE(both.has_value());
    EXPECT_TRUE(both->screen);
    EXPECT_FALSE(both->hud);
    EXPECT_FALSE(both->live_pose_age_ns.has_value());
    EXPECT_STREQ(both->output, "test.ppm");
}

TEST(ViewerSettingsTest, LivePpmConvertsAgeFromMilliseconds)
{
    const auto live = viewer_settings(nullptr, nullptr, "live", nullptr, "70");
    ASSERT_TRUE(live.has_value());
    EXPECT_FALSE(live->screen);
    EXPECT_EQ(live->live_pose_age_ns, 70 * ms);
    EXPECT_STREQ(live->output, "latest.ppm");
}

TEST(ViewerSettingsTest, NamesInvalidBackendModeOrHudInError)
{
    const auto backend = viewer_settings(nullptr, "ppm", nullptr, nullptr, nullptr);
    ASSERT_FALSE(backend.has_value());
    EXPECT_THAT(backend.error().UserMessage(), StartsWith("VISION_VIEWER_BACKEND"));
    const auto mode = viewer_settings(nullptr, nullptr, "", nullptr, nullptr);
    ASSERT_FALSE(mode.has_value());
    EXPECT_THAT(mode.error().UserMessage(), StartsWith("VISION_VIEWER_MODE"));
    const auto hud = viewer_settings(nullptr, nullptr, nullptr, "true", nullptr);
    ASSERT_FALSE(hud.has_value());
    EXPECT_THAT(hud.error().UserMessage(), StartsWith("VISION_VIEWER_HUD"));
}

TEST(ViewerSettingsTest, RejectsMalformedZeroAndOverflowingLiveAges)
{
    for (const auto* invalid : {"", "0", "-1", " 1", "1ms", "4294967296"})
    {
        SCOPED_TRACE(invalid);
        const auto result = viewer_settings(nullptr, "screen", nullptr, nullptr, invalid);
        ASSERT_FALSE(result.has_value());
        EXPECT_EQ(result.error(), AppError::configuration);
        EXPECT_THAT(result.error().UserMessage(), StartsWith("VISION_VIEWER_MAX_POSE_AGE_MS"));
    }
}

TEST(PpmOutputTest, MissingDirectoryFailsBeforeReadiness)
{
    const auto path = std::filesystem::path(testing::TempDir()) / "missing" / "frame.ppm";
    const PpmOutput output(path.c_str());
    const auto result = output.check();
    ASSERT_FALSE(result.has_value());
    EXPECT_EQ(result.error(), AppError::io);
}

TEST(PpmOutputTest, FailedRenamePreservesDestinationAndCleansUpTemporaryFile)
{
    const auto path = std::filesystem::path(testing::TempDir()) / "frame.ppm";
    const PpmOutput output(path.c_str());
    ASSERT_TRUE(output.check().has_value());
    ASSERT_TRUE(std::filesystem::create_directory(path));
    const auto result = output.present(1, 1, {0, 0, 0});
    ASSERT_FALSE(result.has_value());
    EXPECT_EQ(result.error(), AppError::io);
    EXPECT_TRUE(std::filesystem::is_directory(path));
    EXPECT_FALSE(std::filesystem::exists(path.string() + ".tmp"));
    EXPECT_TRUE(std::filesystem::remove(path));
}

class PresentationFixture : public testing::Test
{
  protected:
    void SetUp() override
    {
        frame->width = frame->height = frame->y_stride = frame->uv_stride = 8;
        frame->uv_offset = 64;
        frame->size_bytes = 96;
        frame->id = {1, 1};
        frame->capture_ns = start;
        frame->pixels[0] = 42;
        pose.id = frame->id;
        pose.capture_ns = pose.start_ns = start;
        pose.end_ns = start + ms;
        pose.estimator_epoch = 7;
        pose.count = 1;
    }

    std::unique_ptr<VideoFrame> frame = std::make_unique<VideoFrame>();
    PoseFrame pose{};
    Presentation exact{std::nullopt};
    Presentation live{70 * ms};
};

TEST_F(PresentationFixture, BothModesRejectFutureFramesAndOwnVideoSamples)
{
    for (auto* viewer : {&exact, &live})
    {
        SCOPED_TRACE(viewer == &exact ? "exact" : "live");
        viewer->add_frame(*frame, start - 1);
        EXPECT_TRUE(viewer->next(start).clear);
        EXPECT_FALSE(viewer->next(start).clear);
        viewer->add_frame(*frame, start);
        frame->pixels[0] = 0;
        const auto raw = viewer->next(start);
        ASSERT_NE(raw.frame, nullptr);
        EXPECT_EQ(raw.frame->pixels[0], 42);
        EXPECT_EQ(raw.pose, nullptr);
        frame->pixels[0] = 42;
    }
}

TEST_F(PresentationFixture, ExactRedrawsOnPoseArrivalReplacementAndExpiry)
{
    exact.add_frame(*frame, start);
    ASSERT_NE(exact.next(start).frame, nullptr);
    exact.add_pose(pose, pose.end_ns);
    pose.estimator_epoch = 8;
    const auto matched = exact.next(start + ms);
    EXPECT_NE(matched.frame, nullptr);
    ASSERT_NE(matched.pose, nullptr);
    EXPECT_EQ(matched.pose->estimator_epoch, 7u);
    EXPECT_EQ(exact.next(start + 2 * ms).frame, nullptr);

    exact.add_pose(pose, pose.end_ns);
    const auto replacement = exact.next(start + 2 * ms);
    EXPECT_NE(replacement.frame, nullptr);
    ASSERT_NE(replacement.pose, nullptr);
    EXPECT_EQ(replacement.pose->estimator_epoch, 8u);
    EXPECT_EQ(exact.next(start + 601 * ms - 1).frame, nullptr);
    const auto expired = exact.next(start + 601 * ms);
    EXPECT_NE(expired.frame, nullptr);
    EXPECT_EQ(expired.pose, nullptr);
}

TEST_F(PresentationFixture, LiveWaitsForNextFrameAndExpiresCopiedPoseAtAgeLimit)
{
    live.add_frame(*frame, start);
    ASSERT_NE(live.next(start).frame, nullptr);
    live.add_pose(pose, pose.end_ns);
    pose.estimator_epoch = 8;
    EXPECT_EQ(live.next(start + ms).frame, nullptr);

    frame->id.sequence = 2;
    frame->capture_ns = start + 69 * ms;
    live.add_frame(*frame, frame->capture_ns);
    const auto overlay = live.next(frame->capture_ns);
    EXPECT_NE(overlay.frame, nullptr);
    ASSERT_NE(overlay.pose, nullptr);
    EXPECT_EQ(overlay.pose->estimator_epoch, 7u);

    frame->id.sequence = 3;
    frame->capture_ns = start + 70 * ms;
    live.add_frame(*frame, frame->capture_ns);
    const auto stale = live.next(frame->capture_ns);
    EXPECT_NE(stale.frame, nullptr);
    EXPECT_EQ(stale.pose, nullptr);
}

TEST_F(PresentationFixture, BothModesClearOncePerOutageAndResumeWithoutOldPoses)
{
    constexpr auto loss = start + 1000 * ms;
    for (auto* viewer : {&exact, &live})
    {
        SCOPED_TRACE(viewer == &exact ? "exact" : "live");
        frame->id = {1, 1};
        frame->capture_ns = start;
        viewer->add_frame(*frame, start);
        viewer->add_pose(pose, pose.end_ns);
        ASSERT_NE(viewer->next(pose.end_ns).pose, nullptr);
        EXPECT_FALSE(viewer->next(loss - 1).clear);
        EXPECT_TRUE(viewer->next(loss).clear);
        EXPECT_FALSE(viewer->next(loss + 1).clear);

        frame->id = {2, 1};
        frame->capture_ns = loss + ms;
        viewer->add_frame(*frame, frame->capture_ns);
        viewer->add_pose(pose, frame->capture_ns);
        const auto resumed = viewer->next(frame->capture_ns);
        ASSERT_NE(resumed.frame, nullptr);
        EXPECT_EQ(resumed.frame->id, frame->id);
        EXPECT_EQ(resumed.pose, nullptr);
    }
}
}  // namespace
