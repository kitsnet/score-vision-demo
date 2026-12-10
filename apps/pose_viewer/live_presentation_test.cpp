// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/live_presentation.h"
#include "apps/pose_viewer/render.h"
#include "interfaces/types.h"
#include <iostream>
#include <limits>
#include <memory>
#include <vector>

using namespace vision;

#define CHECK(x)                                              \
    do                                                        \
    {                                                         \
        if (!(x))                                             \
        {                                                     \
            std::cerr << "line " << __LINE__ << ": " #x "\n"; \
            return false;                                     \
        }                                                     \
    } while (0)

namespace
{
constexpr uint64_t ms = 1'000'000;
constexpr uint64_t start = 2'000 * ms;
constexpr uint64_t cadence = 33 * ms;
constexpr uint64_t max_age = LivePresentation::default_pose_age_ns;

struct Stream
{
    LivePresentation live;
    std::unique_ptr<VideoFrame> source = std::make_unique<VideoFrame>();

    explicit Stream(uint64_t pose_age = max_age) : live(pose_age)
    {
        source->width = source->height = source->y_stride = source->uv_stride = 8;
        source->uv_offset = 64;
        source->size_bytes = 96;
    }

    void frame(uint64_t sequence, uint64_t capture, uint64_t epoch = 1)
    {
        source->id = {epoch, sequence};
        source->capture_ns = capture;
        live.add_frame(*source, capture);
    }
};

PoseFrame result(FrameId id, uint64_t capture, uint64_t finish, uint64_t estimator = 7, uint32_t count = 1)
{
    PoseFrame pose{};
    pose.id = id;
    pose.estimator_epoch = estimator;
    pose.capture_ns = capture;
    pose.start_ns = finish - ms;
    pose.end_ns = finish;
    pose.count = count;
    pose.people[0].confidence = 1.f;
    pose.people[0].points[0] = {.5f, .5f, 1.f};
    return pose;
}

bool video_follows_only_camera()
{
    Stream stream;
    auto& live = stream.live;
    FrameId presented{};
    for (uint64_t seq = 1; seq <= 16; ++seq)
    {
        const auto now = start + (seq - 1) * cadence;
        stream.frame(seq, now);
        if (seq == 3)
            live.add_pose(result({1, 1}, start, now), now);
        if (seq == 8)
            live.add_pose(result({1, 5}, start + 4 * cadence, now), now);
        const auto* frame = live.next(now, presented);
        CHECK(frame && frame->id == stream.source->id && frame->capture_ns == now);
        presented = frame->id;
        if (seq == 4)
        {
            const auto* skeleton = live.overlay(now);
            CHECK(skeleton && skeleton->id.sequence == 1 && skeleton->id != frame->id);
            std::vector<uint8_t> rgb;
            render_video(*frame, rgb);
            const auto raw = rgb;
            render_pose(frame->width, frame->height, *skeleton, rgb);
            CHECK(rgb != raw);
            live.add_pose(result({1, 2}, start + cadence, now + ms), now + ms);
            CHECK(!live.next(now + ms, presented));
        }
        if (seq == 8)
            CHECK(live.overlay(now) && live.overlay(now)->id.sequence == 5);
        if (seq == 16)
            CHECK(!live.overlay(now));
        CHECK(!live.next(now, presented));
    }

    // A burst between presentations leaves just its newest camera frame.
    stream.frame(17, start + 16 * cadence);
    stream.frame(18, start + 17 * cadence);
    const auto* newest = live.next(start + 17 * cadence, presented);
    CHECK(newest && newest->id.sequence == 18);
    return true;
}

bool zero_people_and_source_age()
{
    Stream stream(70 * ms);
    auto& live = stream.live;
    stream.frame(1, start);
    stream.frame(2, start + cadence);
    live.add_pose(result({1, 1}, start, start + 60 * ms), start + 60 * ms);
    CHECK(live.overlay(start + 70 * ms - 1));
    CHECK(!live.overlay(start + 70 * ms));

    stream.frame(3, start + 2 * cadence);
    live.add_pose(result({1, 2}, start + cadence, start + 71 * ms), start + 71 * ms);
    CHECK(live.overlay(start + 71 * ms));
    live.add_pose(result({1, 3}, start + 2 * cadence, start + 80 * ms, 7, 0), start + 80 * ms);
    CHECK(!live.overlay(start + 80 * ms));

    // A late positive result cannot undo a more recent empty result.
    live.add_pose(result({1, 2}, start + cadence, start + 81 * ms), start + 81 * ms);
    CHECK(!live.overlay(start + 81 * ms));
    stream.frame(4, start + 3 * cadence);
    live.add_pose(result({1, 4}, start + 3 * cadence, start + 100 * ms), start + 100 * ms);
    CHECK(live.overlay(start + 100 * ms));
    return true;
}

bool camera_and_estimator_epochs()
{
    Stream stream(2'000 * ms);
    auto& live = stream.live;
    stream.frame(1, start);
    live.add_pose(result({1, 1}, start, start + 10 * ms), start + 10 * ms);
    live.add_pose(result({1, 1}, start, start + 20 * ms, 8), start + 20 * ms);
    CHECK(live.overlay(start + 20 * ms) && live.overlay(start + 20 * ms)->estimator_epoch == 8);

    stream.frame(2, start + cadence);
    live.add_pose(result({1, 2}, start + cadence, start + 40 * ms, 8), start + 40 * ms);
    auto late = result({1, 2}, start + cadence, start + 39 * ms);
    live.add_pose(late, start + 41 * ms);
    CHECK(live.overlay(start + 41 * ms) && live.overlay(start + 41 * ms)->estimator_epoch == 8);

    stream.frame(1, start + 2 * cadence, 2);
    CHECK(!live.overlay(start + 2 * cadence));
    live.add_pose(late, start + 2 * cadence);
    CHECK(!live.overlay(start + 2 * cadence));
    live.add_pose(result({2, 1}, start + 2 * cadence, start + 70 * ms, 8), start + 70 * ms);
    CHECK(live.overlay(start + 70 * ms));

    const auto after_loss = start + 2 * cadence + 1'000 * ms;
    CHECK(!live.latest(after_loss));
    CHECK(!live.overlay(after_loss));
    live.clear();
    stream.frame(2, after_loss, 2);
    live.add_pose(result({2, 1}, start + 2 * cadence, after_loss + ms, 8), after_loss + ms);
    CHECK(!live.overlay(after_loss + ms));
    CHECK(live.next(after_loss + ms, {2, 1}));
    return true;
}

bool incompatible_results()
{
    Stream stream;
    auto& live = stream.live;
    stream.frame(1, start);
    stream.frame(2, start + cadence);
    stream.frame(3, start + 2 * cadence);
    stream.frame(2, start + 2 * cadence + ms);
    const auto* current = live.latest(start + 3 * cadence);
    CHECK(current && current->id.sequence == 3);

    const auto now = start + 3 * cadence;
    live.add_pose(result({1, 1}, start, now - 2 * ms), now);
    auto invalid = result({1, 3}, start + cadence, now);
    live.add_pose(invalid, now);
    invalid.capture_ns = start + 2 * cadence;
    invalid.count = invalid.people.size() + 1;
    live.add_pose(invalid, now);
    invalid.count = 0;
    invalid.estimator_epoch = 0;
    live.add_pose(invalid, now);
    invalid.estimator_epoch = 7;
    invalid.end_ns = now + ms;
    live.add_pose(invalid, now);
    invalid.end_ns = now;
    invalid.count = 1;
    invalid.people[0].points[0].x = std::numeric_limits<float>::quiet_NaN();
    live.add_pose(invalid, now);
    live.add_pose(result({1, 4}, start + 2 * cadence + ms, now), now);
    CHECK(live.overlay(now) && live.overlay(now)->id.sequence == 1);
    live.add_pose(result({1, 3}, start + 2 * cadence, now), now);
    CHECK(live.overlay(now) && live.overlay(now)->id.sequence == 3);
    return true;
}
}  // namespace

int main()
{
    return video_follows_only_camera() && zero_people_and_source_age() && camera_and_estimator_epochs() &&
                   incompatible_results()
               ? 0
               : 1;
}
