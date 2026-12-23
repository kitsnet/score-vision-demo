// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstdint>
#include <ctime>
#include <exception>

namespace vision
{
inline uint64_t clock_ns(clockid_t clock) noexcept
{
    timespec t{};
    // Timing and supervision cannot safely continue with a fabricated timestamp.
    if (clock_gettime(clock, &t) != 0)
        std::terminate();
    return uint64_t(t.tv_sec) * 1000000000ULL + t.tv_nsec;
}
inline uint64_t now_ns() noexcept
{
    return clock_ns(CLOCK_MONOTONIC);
}
inline bool fresh(uint64_t t, uint64_t now, uint64_t max_age = 1000000000ULL)
{
    return t && t <= now && now - t < max_age;
}
}  // namespace vision
