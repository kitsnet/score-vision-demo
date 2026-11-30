// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "types.h"
#include <algorithm>
#include <cmath>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <vector>

namespace vision
{
inline void render(const VideoFrame& frame, const PoseFrame* pose, const std::filesystem::path& path)
{
    if (!valid(frame))
        return;
    std::vector<uint8_t> rgb(frame.width * frame.height * 3);
    auto clamp = [](int x) {
        return uint8_t(std::clamp(x, 0, 255));
    };
    for (unsigned y = 0; y < frame.height; ++y)
        for (unsigned x = 0; x < frame.width; ++x)
        {
            // Limited-range BT.601. Each 2 × 2 luma block shares an interleaved UV pair.
            const auto uv = frame.uv_offset + (y / 2) * frame.uv_stride + (x & ~1u);
            const int Y = std::max(0, int(frame.pixels[y * frame.y_stride + x]) - 16);
            const int U = int(frame.pixels[uv]) - 128;
            const int V = int(frame.pixels[uv + 1]) - 128;
            const auto i = (y * frame.width + x) * 3;
            rgb[i] = clamp((298 * Y + 409 * V + 128) >> 8);
            rgb[i + 1] = clamp((298 * Y - 100 * U - 208 * V + 128) >> 8);
            rgb[i + 2] = clamp((298 * Y + 516 * U + 128) >> 8);
        }
    auto draw_pixel = [&](int x, int y) {
        if (x >= 0 && y >= 0 && x < int(frame.width) && y < int(frame.height))
        {
            auto i = (y * frame.width + x) * 3;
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
    if (pose && pose->id == frame.id)
        for (unsigned n = 0; n < std::min<unsigned>(pose->count, pose->people.size()); ++n)
        {
            const auto& points = pose->people[n].points;
            for (auto& edge : edges)
            {
                auto a = points[edge[0]], b = points[edge[1]];
                if (!visible(a) || !visible(b))
                    continue;
                int x0 = int(a.x * (frame.width - 1)), y0 = int(a.y * (frame.height - 1)),
                    x1 = int(b.x * (frame.width - 1)), y1 = int(b.y * (frame.height - 1));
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
                            draw_pixel(int(k.x * (frame.width - 1)) + dx, int(k.y * (frame.height - 1)) + dy);
        }
    auto temp = path;
    temp += ".tmp";
    std::ofstream out(temp, std::ios::binary | std::ios::trunc);
    out << "P6\n" << frame.width << " " << frame.height << "\n255\n";
    out.write(reinterpret_cast<const char*>(rgb.data()), rgb.size());
    out.close();
    if (!out)
        throw std::runtime_error("render write");
    std::filesystem::rename(temp, path);
}
}  // namespace vision
