// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstdint>
#include <optional>

namespace vision::hailo
{
struct Report
{
    uint64_t frames;
    uint64_t people;
    uint64_t elapsed_ms;
};

class Stats
{
  public:
    explicit Stats(uint64_t start_ns) : start_ns_{start_ns} {}

    // Count validated replies only. A gap stays in the elapsed time across worker replacements.
    std::optional<Report> completed(uint64_t now_ns, uint32_t people)
    {
        ++frames_;
        people_ += people;
        const auto elapsed = now_ns - start_ns_;
        if (elapsed < 5'000'000'000)
            return std::nullopt;
        const Report report{frames_, people_, elapsed / 1'000'000};
        start_ns_ = now_ns;
        frames_ = people_ = 0;
        return report;
    }

  private:
    uint64_t start_ns_;
    uint64_t frames_{};
    uint64_t people_{};
};
}  // namespace vision::hailo
