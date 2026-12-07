// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/matcher.h"
#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include <iostream>
#include <memory>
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
int main()
{
    auto frame = std::make_unique<VideoFrame>();
    fill_synthetic_frame(*frame, {1, 1});
    CHECK(valid(*frame));
    Matcher matcher;
    matcher.add_frame(*frame);
    auto first_pose = make_dummy_pose(*frame, 7);
    matcher.add_pose(first_pose);
    CHECK(matcher.match(now_ns()).second != nullptr);
    CHECK(matcher.match(now_ns() + 2000000000ULL).second == nullptr);
    fill_synthetic_frame(*frame, {2, 1});
    matcher.add_frame(*frame);
    matcher.add_pose(first_pose);
    CHECK(matcher.match(now_ns()).second == nullptr);
    auto restarted_pose = make_dummy_pose(*frame, 8);
    matcher.add_pose(restarted_pose);
    CHECK(matcher.match(now_ns()).second->estimator_epoch == 8);
    CHECK(matcher.retention({2, 1}) == FrameRetention::Retained);
    CHECK(matcher.retention({1, 1}) == FrameRetention::Unavailable);
    for (uint64_t sequence = 2; sequence <= 25; ++sequence)
    {
        frame->id.sequence = sequence;
        matcher.add_frame(*frame);
    }
    CHECK(matcher.retention({2, 1}) == FrameRetention::Evicted);
    CHECK(matcher.retention({2, 2}) == FrameRetention::Retained);
    CHECK(matcher.retention({2, 26}) == FrameRetention::Unavailable);
    CHECK(matcher.match(now_ns()).second == nullptr);

    matcher.clear();
    const uint64_t start = 2'000'000'000;
    for (uint64_t sequence = 1; sequence <= 3; ++sequence)
    {
        frame->id = {3, sequence};
        frame->capture_ns = start + (sequence - 1) * 33'000'000;
        matcher.add_frame(*frame);
    }
    const auto delayed_start = start + Matcher::playback_delay_ns;
    CHECK(matcher.playback(delayed_start - 1, {}, false).first == nullptr);
    auto [first_raw, absent_pose] = matcher.playback(delayed_start, {}, false);
    CHECK(first_raw && first_raw->id.sequence == 1 && !absent_pose);
    auto late_pose = make_dummy_pose(*first_raw, 9);
    late_pose.end_ns = delayed_start;
    matcher.add_pose(late_pose);
    CHECK(matcher.playback(delayed_start + 10'000'000, first_raw->id, false).first == nullptr);

    auto* second_raw = matcher.playback(delayed_start + 33'000'000, first_raw->id, false).first;
    CHECK(second_raw && second_raw->id.sequence == 2);
    auto on_time_pose = make_dummy_pose(*second_raw, 9);
    on_time_pose.end_ns = start + 150'000'000;
    matcher.add_pose(on_time_pose);
    auto [second_frame, second_pose] = matcher.playback(delayed_start + 33'000'000, first_raw->id, false);
    CHECK(second_frame && second_pose && second_frame->id == second_pose->id && second_frame->id.sequence == 2);
    CHECK(matcher.playback(delayed_start + 66'000'000, second_frame->id, true).first == nullptr);
    auto [third_raw, remaining_pose] = matcher.playback(delayed_start + 66'000'000, second_frame->id, false);
    CHECK(third_raw && third_raw->id.sequence == 3 && !remaining_pose);
    frame->size_bytes = 0;
    CHECK(!valid(*frame));
    return 0;
}
