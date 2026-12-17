// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/vision_state_manager/recovery_policy.h"
#include "interfaces/types.h"
#include <cassert>
#include <chrono>
#include <optional>
#include <string_view>

namespace
{
using namespace std::chrono_literals;
using namespace vision;
constexpr RecoveryPolicy::Time start{};
constexpr auto fallback = RecoveryPolicy::fallback;

void check_request(RecoveryPolicy& policy,
                   std::optional<std::string_view> target,
                   RecoveryPolicy::Time now,
                   bool expected)
{
    const bool requested = policy.begin_full_request(target, now);
    assert(requested == expected);
}

void operator_changes_target()
{
    RecoveryPolicy policy(3s);
    const auto& status = policy.status();
    policy.activated(fallback, false, RecoveryReason::unexpected_exit, start);
    policy.activated(RecoveryPolicy::raw, true, RecoveryReason::none, start + 1s);
    assert(status.phase == RecoveryPhase::idle && status.target == VisionTarget::raw);
    assert(!policy.check_due(start + 3s));

    policy.activated(fallback, false, RecoveryReason::alive_failure, start + 4s);
    assert(status.phase == RecoveryPhase::fallback);
    assert(!policy.check_due(start + 7s));
    policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, start + 8s);
    assert(status.recovery_requests == 0 && status.recovery_ms == 4000);

    policy.activated(fallback, false, RecoveryReason::unknown, start + 9s);
    assert(status.phase == RecoveryPhase::waiting && status.recovery_ms == 0);
    policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, start + 10s);
    assert(!policy.check_due(start + 12s));
    assert(status.last_reason == RecoveryReason::unknown && status.recovery_ms == 1000);
}

void recheck_before_request()
{
    RecoveryPolicy policy(3s);
    policy.activated(fallback, false, RecoveryReason::none, start);
    assert(!policy.check_due(start + 3s));
    policy.activated(fallback, false, RecoveryReason::unexpected_exit, start + 4s);
    assert(policy.check_due(start + 7s));
    check_request(policy, std::nullopt, start + 7100ms, false);
    assert(!policy.check_due(start + 10099ms));
    assert(policy.check_due(start + 10100ms));
    // The operator's activation callback has not arrived yet.
    check_request(policy, RecoveryPolicy::raw, start + 10100ms, false);
    assert(!policy.check_due(start + 15s));
    assert(policy.status().recovery_requests == 0);
}

void repeated_fallback_retains_history()
{
    RecoveryPolicy policy(3s);
    const auto& status = policy.status();
    policy.activated(fallback, false, RecoveryReason::alive_failure, start);
    policy.activated(fallback, false, RecoveryReason::unknown, start + 2s);
    assert(!policy.check_due(start + 4999ms));
    check_request(policy, fallback, start + 5s, true);
    policy.request_completed(true, start + 5s);
    assert(status.phase == RecoveryPhase::restoring && status.recovery_ms == 0);
    assert(!policy.check_due(start + 8s));
    policy.activated(fallback, false, RecoveryReason::unexpected_exit, start + 9s);
    check_request(policy, fallback, start + 12s, true);
    policy.request_completed(true, start + 12s);
    policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, start + 12345ms);
    assert(status.target == VisionTarget::full && status.phase == RecoveryPhase::idle);
    assert(status.recovery_requests == 2);
    policy.activated(RecoveryPolicy::raw, true, RecoveryReason::none, start + 14s);
    assert(status.last_reason == RecoveryReason::alive_failure && status.recovery_ms == 12345);
}

void process_budget(bool accepted)
{
    RecoveryPolicy policy(3s);
    const auto& status = policy.status();
    auto now = start;
    for (unsigned attempt = 1; attempt <= 4; ++attempt)
    {
        if (accepted || attempt == 1)
            policy.activated(fallback, false, RecoveryReason::unexpected_exit, now);
        assert(status.phase == RecoveryPhase::waiting);
        assert(!policy.check_due(now + 2999ms));
        check_request(policy, fallback, now + 3s, true);
        assert(status.recovery_requests == attempt);
        now += 3100ms;
        policy.request_completed(accepted, now);
        if (accepted)
        {
            assert(status.phase == RecoveryPhase::restoring);
            policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, now);
        }
    }
    if (!accepted)
        assert(status.phase == RecoveryPhase::exhausted && !policy.check_due(now + 3s));
    policy.activated(fallback, false, RecoveryReason::alive_failure, now + 4s);
    assert(status.phase == RecoveryPhase::exhausted && status.target == VisionTarget::raw);
    assert(!policy.check_due(now + 7s) && status.recovery_requests == 4);
}
}  // namespace

int main()
{
    operator_changes_target();
    recheck_before_request();
    repeated_fallback_retains_history();
    process_budget(false);
    process_budget(true);
}
