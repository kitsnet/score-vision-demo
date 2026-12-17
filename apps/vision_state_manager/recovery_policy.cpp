// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/vision_state_manager/recovery_policy.h"

namespace vision
{
void RecoveryPolicy::schedule(Time now)
{
    constexpr unsigned max_requests = 4;
    if (status_.recovery_requests >= max_requests)
    {
        status_.phase = RecoveryPhase::exhausted;
        return;
    }
    deadline_ = now + delay_;
    status_.phase = RecoveryPhase::waiting;
}

void RecoveryPolicy::activated(std::string_view target, bool requested, RecoveryReason reason, Time now)
{
    deadline_.reset();
    if (requested)
        restore_full_ = target == full;

    if (target != fallback)
    {
        status_.target = target == full  ? VisionTarget::full
                         : target == raw ? VisionTarget::raw
                                         : VisionTarget::unknown;
        status_.phase = RecoveryPhase::idle;
        if (target == full && started_)
            status_.recovery_ms = std::chrono::duration_cast<std::chrono::milliseconds>(now - *started_).count();
        started_.reset();
        return;
    }

    status_.target = VisionTarget::raw;
    status_.phase = RecoveryPhase::fallback;
    if (reason == RecoveryReason::none)
        return;

    // Repeated fallbacks restart the delay but belong to the same outage.
    if (!started_)
    {
        started_ = now;
        status_.last_reason = reason;
        status_.recovery_ms = 0;
    }
    if (restore_full_)
        schedule(now);
}

bool RecoveryPolicy::begin_full_request(std::optional<std::string_view> current, Time now)
{
    if (!check_due(now))
        return false;
    deadline_.reset();
    if (!current)
    {
        schedule(now);
        return false;
    }
    if (current != fallback)
        return false;

    ++status_.recovery_requests;
    return true;
}

void RecoveryPolicy::request_completed(bool accepted, Time now)
{
    if (accepted)
        status_.phase = RecoveryPhase::restoring;
    else
        schedule(now);
}
}  // namespace vision
