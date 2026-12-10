// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <algorithm>
#include <cmath>

namespace vision
{
constexpr unsigned scene_width = 640;
constexpr unsigned scene_height = 480;

inline int subject_x(FrameId id)
{
    return 100 + static_cast<int>(id.sequence % 220) * 2;
}

inline void fill_synthetic_frame(VideoFrame& frame, FrameId id)
{
    frame.id = id;
    frame.capture_ns = now_ns();
    frame.width = scene_width;
    frame.height = scene_height;
    frame.y_stride = scene_width;
    frame.uv_stride = scene_width;
    frame.uv_offset = scene_width * scene_height;
    frame.size_bytes = scene_width * scene_height * 3 / 2;
    std::fill(frame.pixels.begin(), frame.pixels.end(), 128);
    const int center = subject_x(id);
    for (unsigned y = 0; y < scene_height; ++y)
        for (unsigned x = 0; x < scene_width; ++x)
            frame.pixels[y * scene_width + x] =
                std::abs(int(x) - center) < 45 && y > 80 && y < 400 ? 210 : uint8_t(40 + (x + y) % 40);
}
// Fixed COCO keypoints follow the same horizontal motion as the synthetic camera target.
inline PoseFrame make_dummy_pose(const VideoFrame& frame, uint64_t estimator_epoch)
{
    PoseFrame pose{};
    pose.id = frame.id;
    pose.capture_ns = frame.capture_ns;
    pose.estimator_epoch = estimator_epoch;
    pose.start_ns = now_ns();
    pose.count = 1;
    pose.people[0].confidence = 1;
    const float x = float(subject_x(frame.id)) / scene_width;
    constexpr std::array<std::array<float, 2>, 17> offsets{{{0, .20f},
                                                            {-.012f, .18f},
                                                            {.012f, .18f},
                                                            {-.025f, .20f},
                                                            {.025f, .20f},
                                                            {-.05f, .32f},
                                                            {.05f, .32f},
                                                            {-.085f, .43f},
                                                            {.085f, .43f},
                                                            {-.10f, .53f},
                                                            {.10f, .53f},
                                                            {-.035f, .56f},
                                                            {.035f, .56f},
                                                            {-.045f, .68f},
                                                            {.045f, .68f},
                                                            {-.05f, .81f},
                                                            {.05f, .81f}}};
    for (unsigned i = 0; i < offsets.size(); ++i)
        pose.people[0].points[i] = {x + offsets[i][0], offsets[i][1], 1};
    pose.end_ns = now_ns();
    return pose;
}
}  // namespace vision
