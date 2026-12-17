// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include <chrono>
#include <optional>
#include <string_view>

namespace vision
{
class RecoveryPolicy
{
  public:
    using Time = std::chrono::steady_clock::time_point;
    static constexpr std::string_view full = "FullVision";
    static constexpr std::string_view raw = "RawVision";
    static constexpr std::string_view fallback = "fallback_run_target";

    explicit RecoveryPolicy(std::chrono::milliseconds delay) : delay_(delay) {}

    void activated(std::string_view target, bool requested, RecoveryReason reason, Time now);
    bool check_due(Time now) const
    {
        return deadline_ && now >= *deadline_;
    }
    // A failed read is nullopt. Only a settled fallback authorizes a request.
    bool begin_full_request(std::optional<std::string_view> current, Time now);
    void request_completed(bool accepted, Time now);
    const VisionStatus& status() const
    {
        return status_;
    }

  private:
    void schedule(Time now);

    std::chrono::milliseconds delay_;
    VisionStatus status_{};
    bool restore_full_{true};
    std::optional<Time> started_;
    std::optional<Time> deadline_;
};
}  // namespace vision
