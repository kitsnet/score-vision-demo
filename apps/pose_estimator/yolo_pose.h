// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "interfaces/types.h"
#include <cstddef>
#include <vector>

namespace vision::yolo
{
constexpr unsigned edge = 640;
struct Letterbox
{
    unsigned width, height, left, top;
};
Letterbox prepare(const VideoFrame& frame, std::vector<uint8_t>& rgb);

template <class T>
struct Tensor
{
    std::vector<T> data;
    float scale{}, zero{};
    float value(size_t i) const
    {
        return (data[i] - zero) * scale;
    }
};
struct Head
{
    unsigned grid;
    Tensor<uint8_t> boxes, scores;
    Tensor<uint16_t> joints;
    explicit Head(unsigned size) : grid(size)
    {
        boxes.data.resize(size * size * 64);
        scores.data.resize(size * size);
        joints.data.resize(size * size * 51);
    }
};
using Heads = std::array<Head, 3>;
void decode(const Heads& heads, Letterbox crop, PoseFrame& pose);
}  // namespace vision::yolo
