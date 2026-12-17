// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/presentation.h"
#include "apps/pose_viewer/viewer_settings.h"
#include "interfaces/types.h"
#include <iostream>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string_view>

using namespace vision;
#define CHECK(x)                             \
    do                                       \
    {                                        \
        if (!(x))                            \
        {                                    \
            std::cerr << "failed: " #x "\n"; \
            return 1;                        \
        }                                    \
    } while (0)

namespace
{
bool rejects(const char* backend, const char* mode, const char* hud, const char* age, std::string_view variable)
{
    try
    {
        viewer_settings(nullptr, backend, mode, hud, age);
    }
    catch (const std::runtime_error& error)
    {
        return std::string_view(error.what()).find(variable) == 0;
    }
    return false;
}
}  // namespace

int main()
{
    const auto ppm = viewer_settings(nullptr, nullptr, nullptr, nullptr, nullptr);
    CHECK(!ppm.screen && !ppm.hud && !ppm.live_pose_age_ns && std::string_view(ppm.output) == "latest.ppm");
    const auto screen = viewer_settings(nullptr, "screen", nullptr, "1", nullptr);
    CHECK(screen.screen && screen.hud && !screen.output && screen.live_pose_age_ns == 250'000'000);
    const auto both = viewer_settings("test.ppm", "screen", "exact", "0", "ignored");
    CHECK(both.screen && !both.hud && !both.live_pose_age_ns && std::string_view(both.output) == "test.ppm");
    const auto live = viewer_settings(nullptr, nullptr, "live", nullptr, "70");
    CHECK(!live.screen && live.live_pose_age_ns == 70'000'000 && std::string_view(live.output) == "latest.ppm");
    CHECK(rejects("ppm", nullptr, nullptr, nullptr, "VISION_VIEWER_BACKEND"));
    CHECK(rejects(nullptr, "", nullptr, nullptr, "VISION_VIEWER_MODE"));
    CHECK(rejects(nullptr, nullptr, "true", nullptr, "VISION_VIEWER_HUD"));
    for (const auto* invalid : {"", "0", "-1", " 1", "1ms", "4294967296"})
        CHECK(rejects("screen", nullptr, nullptr, invalid, "VISION_VIEWER_MAX_POSE_AGE_MS"));

    constexpr uint64_t ms = 1'000'000;
    constexpr uint64_t start = 2000 * ms;
    auto frame = std::make_unique<VideoFrame>();
    frame->width = frame->height = frame->y_stride = frame->uv_stride = 8;
    frame->uv_offset = 64;
    frame->size_bytes = 96;
    frame->id = {1, 1};
    frame->capture_ns = start;
    frame->pixels[0] = 42;
    PoseFrame pose{};
    pose.id = frame->id;
    pose.capture_ns = pose.start_ns = start;
    pose.end_ns = start + ms;
    pose.estimator_epoch = 7;
    pose.count = 1;

    Presentation exact(ppm.live_pose_age_ns);
    Presentation video(live.live_pose_age_ns);
    for (auto* viewer : {&exact, &video})
    {
        viewer->add_frame(*frame, start - 1);
        CHECK(viewer->next(start).clear);
        CHECK(!viewer->next(start).clear);
        viewer->add_frame(*frame, start);
        frame->pixels[0] = 0;
        const auto raw = viewer->next(start);
        CHECK(raw.frame && raw.frame->pixels[0] == 42 && !raw.pose);
        frame->pixels[0] = 42;
        viewer->add_pose(pose, pose.end_ns);
    }

    // Only exact mode redraws an already displayed frame on pose arrival or expiry.
    pose.estimator_epoch = 8;
    const auto matched = exact.next(start + ms);
    CHECK(matched.frame && matched.pose && matched.pose->estimator_epoch == 7);
    CHECK(!exact.next(start + 2 * ms).frame);
    CHECK(!video.next(start + ms).frame);
    exact.add_pose(pose, pose.end_ns);
    const auto replacement = exact.next(start + 2 * ms);
    CHECK(replacement.frame && replacement.pose && replacement.pose->estimator_epoch == 8);
    CHECK(!exact.next(start + 601 * ms - 1).frame);
    const auto expired = exact.next(start + 601 * ms);
    CHECK(expired.frame && !expired.pose);

    frame->id.sequence = 2;
    frame->capture_ns = start + 69 * ms;
    video.add_frame(*frame, frame->capture_ns);
    const auto overlay = video.next(frame->capture_ns);
    CHECK(overlay.frame && overlay.pose && overlay.pose->estimator_epoch == 7);
    frame->id.sequence = 3;
    frame->capture_ns = start + 70 * ms;
    video.add_frame(*frame, frame->capture_ns);
    const auto stale = video.next(frame->capture_ns);
    CHECK(stale.frame && !stale.pose);

    for (auto* viewer : {&exact, &video})
    {
        const auto loss = start + (viewer == &exact ? 1000 : 1070) * ms;
        CHECK(!viewer->next(loss - 1).clear);
        CHECK(viewer->next(loss).clear);
        CHECK(!viewer->next(loss + 1).clear);
        frame->id = {2, 1};
        frame->capture_ns = loss + ms;
        viewer->add_frame(*frame, frame->capture_ns);
        viewer->add_pose(pose, frame->capture_ns);
        const auto resumed = viewer->next(frame->capture_ns);
        CHECK(resumed.frame && resumed.frame->id == frame->id && !resumed.pose);
    }
    return 0;
}
