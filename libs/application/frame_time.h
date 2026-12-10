// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstdint>
#include <ctime>
#include <random>
#include <stdexcept>

namespace vision
{
inline uint64_t now_ns()
{
    timespec t{};
    if (clock_gettime(CLOCK_MONOTONIC, &t))
        throw std::runtime_error("clock_gettime");
    return uint64_t(t.tv_sec) * 1000000000ULL + t.tv_nsec;
}
inline uint64_t new_epoch()
{
    std::random_device r;
    return ((uint64_t(r()) << 32) ^ r()) | 1ULL;
}
inline bool fresh(uint64_t t, uint64_t now, uint64_t max_age = 1000000000ULL)
{
    return t && t <= now && now - t < max_age;
}
}  // namespace vision
