// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/hud_model.h"
#include <gtest/gtest.h>

using namespace vision;

namespace
{
constexpr uint64_t second = 1'000'000'000;

TEST(PoseResultTest, AcceptsCompletedEmptyResultButRejectsMissingOrFutureResult)
{
    PoseFrame empty{};
    empty.id = {1, 1};
    empty.estimator_epoch = 1;
    empty.capture_ns = 1;
    empty.start_ns = 2;
    empty.end_ns = 3;
    EXPECT_TRUE(is_pose_result(empty, second));
    EXPECT_FALSE(is_pose_result(PoseFrame{}, second));
    EXPECT_FALSE(is_pose_result(empty, 2));
}

TEST(HudModelTest, DistinguishesMissingEmptyAndPositiveResults)
{
    HudModel hud(true);
    EXPECT_FALSE(hud.status_current(second));
    EXPECT_EQ(hud.availability(second, 0, false), PoseAvailability::no_results);
    EXPECT_EQ(hud.availability(second, second, false), PoseAvailability::no_people);
    EXPECT_EQ(hud.availability(second, second, true), PoseAvailability::detected);
    EXPECT_EQ(hud.availability(2 * second, second, false), PoseAvailability::no_results);
}

TEST(HudModelTest, MeasuresVideoAndPoseRatesOverElapsedTime)
{
    HudModel hud(true);
    hud.measure(second, 1, 1);
    const auto rates = hud.measure(2 * second, 31, 26);
    EXPECT_EQ(rates.video, 30.0);
    EXPECT_EQ(rates.pose, 25.0);
    const auto later = hud.measure(4 * second, 91, 26);
    EXPECT_EQ(later.video, 30.0);
    EXPECT_EQ(later.pose, 0.0);
}

TEST(HudModelTest, RawVisionMarksEstimatorUnavailable)
{
    HudModel hud(true);
    hud.update_status({4 * second, 0, 0, VisionTarget::raw, RecoveryPhase::idle, RecoveryReason::none});
    EXPECT_EQ(hud.availability(4 * second, 4 * second, false), PoseAvailability::unavailable);
    EXPECT_STREQ(hud.text(4 * second, 0, false).rows[3].data(), "LAST: --");
}

TEST(HudModelTest, ShowsUnexpectedExitThroughRecoveryUntilStatusExpires)
{
    HudModel hud(true);
    hud.update_status({5 * second, 0, 0, VisionTarget::raw, RecoveryPhase::waiting, RecoveryReason::unexpected_exit});
    auto panel = hud.text(5 * second, 0, false);
    EXPECT_STREQ(panel.rows[1].data(), "RAWVISION / RECOVERY WAIT");
    EXPECT_STREQ(panel.rows[3].data(), "LAST: UNEXPECTED PROCESS EXIT");
    hud.update_status({8 * second, 1, 0, VisionTarget::raw, RecoveryPhase::restoring, RecoveryReason::unexpected_exit});
    EXPECT_EQ(hud.availability(8 * second, 0, false), PoseAvailability::starting);
    hud.update_status({9 * second, 1, 3050, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::unexpected_exit});
    panel = hud.text(9 * second, 9 * second, false);
    EXPECT_TRUE(panel.pose_current);
    EXPECT_STREQ(panel.rows[1].data(), "FULLVISION");
    EXPECT_STREQ(panel.rows[2].data(), "ESTIMATOR: NO PEOPLE");
    EXPECT_STREQ(panel.rows[3].data(), "LAST: UNEXPECTED PROCESS EXIT");
    EXPECT_STREQ(panel.rows[4].data(), "3.05 S   RECOVERY REQUESTS 1");
    EXPECT_FALSE(hud.status_current(11 * second));
}

TEST(HudModelTest, ShowsFullRecoveryExhaustedMessageForRawVision)
{
    HudModel hud(true);
    hud.update_status({second, 4, 0, VisionTarget::raw, RecoveryPhase::exhausted, RecoveryReason::unexpected_exit});
    const auto panel = hud.text(second, 0, false);
    EXPECT_STREQ(panel.rows[1].data(), "RAWVISION / RECOVERY EXHAUSTED");
}

TEST(HudModelTest, IgnoresOlderStatusDuringAliveRecovery)
{
    HudModel hud(true);
    hud.update_status({12 * second, 1, 0, VisionTarget::raw, RecoveryPhase::waiting, RecoveryReason::alive_failure});
    hud.update_status({11 * second, 1, 3050, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::unexpected_exit});
    const auto panel = hud.text(12 * second, 0, false);
    EXPECT_STREQ(panel.rows[3].data(), "LAST: ALIVE SUPERVISION FAILURE");
    EXPECT_STREQ(panel.rows[4].data(), "-- S   RECOVERY REQUESTS 1");
}

TEST(HudModelTest, KeepsRecoveryHistoryAcrossManagerRestart)
{
    HudModel hud(true);
    hud.update_status({15 * second, 2, 3020, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::alive_failure});
    hud.update_status({16 * second, 0, 0, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::none});
    const auto panel = hud.text(16 * second, 0, false);
    EXPECT_STREQ(panel.rows[3].data(), "LAST: ALIVE SUPERVISION FAILURE");
    EXPECT_STREQ(panel.rows[4].data(), "3.02 S   RECOVERY REQUESTS 2");
}
}  // namespace
