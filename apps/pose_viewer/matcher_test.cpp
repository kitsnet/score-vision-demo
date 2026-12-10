// Copyright 2026 Nikita Belenkiy and contributors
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
    auto [matched_frame, matched_pose] = matcher.match(now_ns());
    CHECK(matched_frame && matched_pose && matched_frame->id == matched_pose->id && matched_pose->id == frame->id);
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

    frame->size_bytes = 0;
    CHECK(!valid(*frame));
    return 0;
}
