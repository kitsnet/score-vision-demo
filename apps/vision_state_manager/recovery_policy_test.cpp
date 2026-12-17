// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/vision_state_manager/recovery_policy.h"
#include "interfaces/types.h"
#include <gtest/gtest.h>
#include <chrono>
#include <optional>

namespace
{
using namespace std::chrono_literals;
using namespace vision;
constexpr RecoveryPolicy::Time start{};
constexpr auto fallback = RecoveryPolicy::fallback;

TEST(RecoveryPolicyTest, OperatorActivationCancelsPendingRecovery)
{
    RecoveryPolicy policy(3s);
    const auto& status = policy.status();
    policy.activated(fallback, false, RecoveryReason::unexpected_exit, start);
    policy.activated(RecoveryPolicy::raw, true, RecoveryReason::none, start + 1s);
    EXPECT_EQ(status.phase, RecoveryPhase::idle);
    EXPECT_EQ(status.target, VisionTarget::raw);
    EXPECT_FALSE(policy.check_due(start + 3s));

    policy.activated(fallback, false, RecoveryReason::alive_failure, start + 4s);
    EXPECT_EQ(status.phase, RecoveryPhase::fallback);
    EXPECT_FALSE(policy.check_due(start + 7s));
    policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, start + 8s);
    EXPECT_EQ(status.recovery_requests, 0);
    EXPECT_EQ(status.recovery_ms, 4000);

    policy.activated(fallback, false, RecoveryReason::unknown, start + 9s);
    EXPECT_EQ(status.phase, RecoveryPhase::waiting);
    EXPECT_EQ(status.recovery_ms, 0);
    policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, start + 10s);
    EXPECT_FALSE(policy.check_due(start + 12s));
    EXPECT_EQ(status.last_reason, RecoveryReason::unknown);
    EXPECT_EQ(status.recovery_ms, 1000);
}

TEST(RecoveryPolicyTest, RechecksActiveTargetBeforeRequestingFullVision)
{
    RecoveryPolicy policy(3s);
    policy.activated(fallback, false, RecoveryReason::none, start);
    EXPECT_FALSE(policy.check_due(start + 3s));
    policy.activated(fallback, false, RecoveryReason::unexpected_exit, start + 4s);
    EXPECT_TRUE(policy.check_due(start + 7s));
    EXPECT_FALSE(policy.begin_full_request(std::nullopt, start + 7100ms));
    EXPECT_FALSE(policy.check_due(start + 10099ms));
    EXPECT_TRUE(policy.check_due(start + 10100ms));
    // The operator's activation callback has not arrived yet.
    EXPECT_FALSE(policy.begin_full_request(RecoveryPolicy::raw, start + 10100ms));
    EXPECT_FALSE(policy.check_due(start + 15s));
    EXPECT_EQ(policy.status().recovery_requests, 0);
}

TEST(RecoveryPolicyTest, RepeatedFallbackPreservesOriginalCauseAndElapsedTime)
{
    RecoveryPolicy policy(3s);
    const auto& status = policy.status();
    policy.activated(fallback, false, RecoveryReason::alive_failure, start);
    policy.activated(fallback, false, RecoveryReason::unknown, start + 2s);
    EXPECT_FALSE(policy.check_due(start + 4999ms));
    ASSERT_TRUE(policy.begin_full_request(fallback, start + 5s));
    policy.request_completed(true, start + 5s);
    EXPECT_EQ(status.phase, RecoveryPhase::restoring);
    EXPECT_EQ(status.recovery_ms, 0);
    EXPECT_FALSE(policy.check_due(start + 8s));
    policy.activated(fallback, false, RecoveryReason::unexpected_exit, start + 9s);
    ASSERT_TRUE(policy.begin_full_request(fallback, start + 12s));
    policy.request_completed(true, start + 12s);
    policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, start + 12345ms);
    EXPECT_EQ(status.target, VisionTarget::full);
    EXPECT_EQ(status.phase, RecoveryPhase::idle);
    EXPECT_EQ(status.recovery_requests, 2);
    policy.activated(RecoveryPolicy::raw, true, RecoveryReason::none, start + 14s);
    EXPECT_EQ(status.last_reason, RecoveryReason::alive_failure);
    EXPECT_EQ(status.recovery_ms, 12345);
}

void process_budget(bool accepted)
{
    RecoveryPolicy policy(3s);
    const auto& status = policy.status();
    auto now = start;
    for (unsigned attempt = 1; attempt <= 4; ++attempt)
    {
        SCOPED_TRACE(attempt);
        if (accepted || attempt == 1)
            policy.activated(fallback, false, RecoveryReason::unexpected_exit, now);
        EXPECT_EQ(status.phase, RecoveryPhase::waiting);
        EXPECT_FALSE(policy.check_due(now + 2999ms));
        ASSERT_TRUE(policy.begin_full_request(fallback, now + 3s));
        EXPECT_EQ(status.recovery_requests, attempt);
        now += 3100ms;
        policy.request_completed(accepted, now);
        if (accepted)
        {
            EXPECT_EQ(status.phase, RecoveryPhase::restoring);
            policy.activated(RecoveryPolicy::full, true, RecoveryReason::none, now);
        }
    }
    if (!accepted)
    {
        EXPECT_EQ(status.phase, RecoveryPhase::exhausted);
        EXPECT_FALSE(policy.check_due(now + 3s));
    }
    policy.activated(fallback, false, RecoveryReason::alive_failure, now + 4s);
    EXPECT_EQ(status.phase, RecoveryPhase::exhausted);
    EXPECT_EQ(status.target, VisionTarget::raw);
    EXPECT_FALSE(policy.check_due(now + 7s));
    EXPECT_EQ(status.recovery_requests, 4);
}

TEST(RecoveryPolicyTest, RejectedRequestsExhaustProcessBudget)
{
    process_budget(false);
}

TEST(RecoveryPolicyTest, SuccessfulRestartsDoNotResetProcessBudget)
{
    process_budget(true);
}
}  // namespace
