// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "libs/image/nv12.h"
#include <algorithm>
#include <cmath>
#include <vector>

namespace vision
{
inline void render_video(const VideoFrame& frame, std::vector<uint8_t>& rgb)
{
    rgb.resize(frame.width * frame.height * 3);
    for (unsigned y = 0; y < frame.height; ++y)
        for (unsigned x = 0; x < frame.width; ++x)
        {
            const auto i = (y * frame.width + x) * 3;
            const auto pixel = nv12_rgb(frame, x, y);
            std::copy(pixel.begin(), pixel.end(), rgb.data() + i);
        }
}

inline void render_pose(unsigned width, unsigned height, const PoseFrame& pose, std::vector<uint8_t>& rgb)
{
    auto draw_pixel = [&](int x, int y) {
        if (x >= 0 && y >= 0 && x < int(width) && y < int(height))
        {
            auto i = (y * width + x) * 3;
            rgb[i] = 20;
            rgb[i + 1] = 255;
            rgb[i + 2] = 50;
        }
    };
    auto visible = [](Keypoint k) {
        return std::isfinite(k.x) && std::isfinite(k.y) && k.x >= 0 && k.x <= 1 && k.y >= 0 && k.y <= 1 &&
               k.confidence > .4f;
    };
    constexpr int edges[][2] = {{0, 1},
                                {0, 2},
                                {1, 3},
                                {2, 4},
                                {5, 6},
                                {5, 7},
                                {7, 9},
                                {6, 8},
                                {8, 10},
                                {5, 11},
                                {6, 12},
                                {11, 12},
                                {11, 13},
                                {13, 15},
                                {12, 14},
                                {14, 16}};
    for (unsigned n = 0; n < std::min<unsigned>(pose.count, pose.people.size()); ++n)
    {
        const auto& points = pose.people[n].points;
        for (auto& edge : edges)
        {
            auto a = points[edge[0]], b = points[edge[1]];
            if (!visible(a) || !visible(b))
                continue;
            int x0 = int(a.x * (width - 1)), y0 = int(a.y * (height - 1)), x1 = int(b.x * (width - 1)),
                y1 = int(b.y * (height - 1));
            int steps = std::max(std::abs(x1 - x0), std::abs(y1 - y0));
            for (int i = 0; i <= steps; ++i)
            {
                int d = std::max(1, steps);
                draw_pixel(x0 + (x1 - x0) * i / d, y0 + (y1 - y0) * i / d);
            }
        }
        for (auto k : points)
            if (visible(k))
                for (int dy = -2; dy <= 2; ++dy)
                    for (int dx = -2; dx <= 2; ++dx)
                        draw_pixel(int(k.x * (width - 1)) + dx, int(k.y * (height - 1)) + dy);
    }
}
}  // namespace vision
