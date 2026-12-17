// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/yolo_pose.h"
#include "libs/image/nv12.h"
#include <algorithm>
#include <cmath>

namespace vision::yolo
{
Letterbox prepare(const VideoFrame& frame, std::vector<uint8_t>& rgb)
{
    const auto longest = std::max(frame.width, frame.height);
    const auto width = std::max(1u, frame.width * edge / longest);
    const auto height = std::max(1u, frame.height * edge / longest);
    Letterbox crop{width, height, (edge - width) / 2, (edge - height) / 2};
    rgb.assign(edge * edge * 3, 114);
    for (unsigned y = 0; y < height; ++y)
    {
        auto* pixel = rgb.data() + 3 * ((y + crop.top) * edge + crop.left);
        for (unsigned x = 0; x < width; ++x)
        {
            const auto color =
                nv12_rgb(frame, (2 * x + 1) * frame.width / (2 * width), (2 * y + 1) * frame.height / (2 * height));
            pixel = std::copy(color.begin(), color.end(), pixel);
        }
    }
    return crop;
}
namespace
{
struct Box
{
    float left, top, right, bottom;
    float area() const
    {
        return std::max(0.f, right - left) * std::max(0.f, bottom - top);
    }
};
struct Candidate
{
    const Head* head;
    unsigned index;
    float score;
};

// Each side is encoded as a distribution over 16 distances in grid units.
float distance(const Tensor<uint8_t>& boxes, unsigned offset)
{
    const auto first = boxes.data.begin() + offset;
    const auto peak = *std::max_element(first, first + 16);
    float sum = 0, weighted = 0;
    for (unsigned i = 0; i < 16; ++i)
    {
        const auto weight = std::exp((first[i] - peak) * boxes.scale);
        sum += weight;
        weighted += weight * i;
    }
    return weighted / sum;
}
bool overlaps(Box a, Box b)
{
    const Box shared{
        std::max(a.left, b.left), std::max(a.top, b.top), std::min(a.right, b.right), std::min(a.bottom, b.bottom)};
    return shared.area() > 0.5f * (a.area() + b.area() - shared.area());
}
}  // namespace
void decode(const Heads& heads, Letterbox crop, PoseFrame& pose)
{
    std::vector<Candidate> candidates;
    for (const auto& head : heads)
        for (unsigned i = 0; i < head.grid * head.grid; ++i)
        {
            const float score = head.scores.value(i);
            if (score >= 0.35f && score <= 1.f)
                candidates.push_back({&head, i, score});
        }
    std::sort(candidates.begin(), candidates.end(), [](auto a, auto b) {
        return a.score > b.score;
    });
    std::array<Box, std::tuple_size_v<decltype(pose.people)>> kept{};
    pose.count = 0;
    for (const auto& candidate : candidates)
    {
        const auto& head = *candidate.head;
        const auto i = candidate.index;
        const auto stride = edge / head.grid;
        const auto x = i % head.grid, y = i / head.grid;
        const float cx = x + 0.5f, cy = y + 0.5f;
        const auto& boxes = head.boxes;
        const Box box{stride * (cx - distance(boxes, 64 * i)),
                      stride * (cy - distance(boxes, 64 * i + 16)),
                      stride * (cx + distance(boxes, 64 * i + 32)),
                      stride * (cy + distance(boxes, 64 * i + 48))};
        if (std::any_of(kept.begin(), kept.begin() + pose.count, [box](Box prior) {
                return overlaps(box, prior);
            }))
            continue;
        kept[pose.count] = box;
        auto& person = pose.people[pose.count++];
        person.confidence = candidate.score;
        unsigned offset = 51 * i;
        for (auto& joint : person.points)
        {
            const float u = ((2 * head.joints.value(offset) + x) * stride - crop.left) / crop.width;
            const float v = ((2 * head.joints.value(offset + 1) + y) * stride - crop.top) / crop.height;
            const float confidence = 1.f / (1.f + std::exp(-head.joints.value(offset + 2)));
            joint = u >= 0 && u <= 1 && v >= 0 && v <= 1 ? Keypoint{u, v, confidence} : Keypoint{};
            offset += 3;
        }
        if (pose.count == pose.people.size())
            break;
    }
}
}  // namespace vision::yolo
