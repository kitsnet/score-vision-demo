// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/vision_state_manager/recovery_policy.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"
#include "score/mw/lifecycle/ilm_control.hpp"
#include "score/mw/log/logging.h"
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <memory>
#include <mutex>
#include <optional>
#include <thread>
#include <utility>

namespace
{
using namespace std::chrono_literals;
using score::mw::lifecycle::ILmControl;
using score::mw::lifecycle::RunTargetActivationSource;
using score::mw::lifecycle::RunTargetName;

using Clock = std::chrono::steady_clock;
using vision::RecoveryPolicy;

struct Activation
{
    RunTargetActivationSource source;
    RunTargetName target;
};

std::chrono::milliseconds recovery_delay()
{
    const char* setting = std::getenv("VISION_RECOVERY_DELAY_MS");
    if (!setting)
        return 3s;
    const std::string_view value(setting);
    const auto* end = value.data() + value.size();
    unsigned milliseconds{};
    const auto result = std::from_chars(value.data(), end, milliseconds);
    if (result.ec != std::errc{} || result.ptr != end || milliseconds < 1000)
        throw std::runtime_error("VISION_RECOVERY_DELAY_MS must be an integer of at least 1000");
    return std::chrono::milliseconds(milliseconds);
}

const char* source_name(RunTargetActivationSource source)
{
    switch (source)
    {
        case RunTargetActivationSource::kInitialActivation:
            return "initial";
        case RunTargetActivationSource::kRecoveryAction:
        case RunTargetActivationSource::kRecoveryAfterUnexpectedExit:
        case RunTargetActivationSource::kRecoveryAfterAliveFailure:
            return "recovery";
        case RunTargetActivationSource::kStateManagerRequest:
            return "request";
        default:
            return "unknown";
    }
}

vision::RecoveryReason recovery_reason(RunTargetActivationSource source)
{
    switch (source)
    {
        case RunTargetActivationSource::kRecoveryAfterUnexpectedExit:
            return vision::RecoveryReason::unexpected_exit;
        case RunTargetActivationSource::kRecoveryAfterAliveFailure:
            return vision::RecoveryReason::alive_failure;
        case RunTargetActivationSource::kRecoveryAction:
            return vision::RecoveryReason::unknown;
        default:
            return vision::RecoveryReason::none;
    }
}

std::unique_ptr<ILmControl> connect_control()
{
    for (unsigned attempt = 0; attempt < 4 && !vision::stop_requested; ++attempt)
    {
        auto created = ILmControl::Create("StateManager/LaunchManager/Instance");
        if (created.has_value())
        {
            auto control = std::move(created).value();
            if (control->wait_for_connection(5s).has_value())
                return control;
        }
        std::this_thread::sleep_for(100ms);
    }
    throw std::runtime_error("cannot connect to Launch Manager");
}

void run(const char* requested_target)
{
    if (requested_target)
    {
        const std::string_view target(requested_target);
        if (target != RecoveryPolicy::full && target != RecoveryPolicy::raw)
            throw std::runtime_error("expected FullVision or RawVision");
        auto control = connect_control();
        if (!control->activate_run_target(RunTargetName{target}, true).has_value())
            throw std::runtime_error("Launch Manager rejected the Run Target request");
        score::mw::log::LogInfo("CTRL") << "Requested Run Target" << target;
        return;
    }

    RecoveryPolicy policy(recovery_delay());
    // Keep callback state alive until after the control client joins its callbacks.
    std::mutex mutex;
    std::optional<Activation> activation;
    auto control = connect_control();
    if (!control
             ->register_run_target_activation_callback([&](auto source, auto target) {
                 const std::lock_guard<std::mutex> lock(mutex);
                 activation = Activation{source, target};
             })
             .has_value())
        throw std::runtime_error("cannot subscribe to Launch Manager Run Target activations");

    vision::ApplicationHealth health("vision_state_manager");

    std::optional<vision::Publisher<vision::Status>> publisher;
    try
    {
        publisher.emplace();
    }
    catch (const std::exception& error)
    {
        score::mw::log::LogWarn("DIAG") << "STATUS_UNAVAILABLE" << std::string_view(error.what());
    }
    auto publish_at = Clock::time_point{};
    auto on_policy_update = [&]() {
        if (policy.status().phase == vision::RecoveryPhase::exhausted)
            score::mw::log::LogWarn("DIAG") << "RECOVERY_EXHAUSTED";
        publish_at = Clock::now();
    };
    while (!vision::stop_requested)
    {
        std::optional<Activation> pending;
        {
            const std::lock_guard<std::mutex> lock(mutex);
            pending.swap(activation);
        }
        if (pending)
        {
            const auto target = pending->target.as_string_view();
            const auto now = Clock::now();
            score::mw::log::LogInfo("DIAG")
                << "RUN_TARGET" << std::string_view(target) << std::string_view(source_name(pending->source));
            policy.activated(target,
                             pending->source == RunTargetActivationSource::kStateManagerRequest,
                             recovery_reason(pending->source),
                             now);
            on_policy_update();
        }

        if (policy.check_due(Clock::now()))
        {
            // An operator may have changed the target before its callback arrives.
            const auto current = control->get_active_run_target();
            std::optional<std::string_view> target;
            if (current.has_value())
                target = current.value().as_string_view();
            if (policy.begin_full_request(target, Clock::now()))
            {
                score::mw::log::LogInfo("DIAG") << "RECOVERY_REQUEST FullVision" << policy.status().recovery_requests;
                const auto result = control->activate_run_target(RunTargetName{RecoveryPolicy::full}, true);
                policy.request_completed(result.has_value(), Clock::now());
                on_policy_update();
            }
        }
        if (publisher && Clock::now() >= publish_at)
        {
            auto status = policy.status();
            status.published_ns = vision::now_ns();
            (void)publisher->send([&](auto& sample) {
                sample = status;
            });
            publish_at = Clock::now() + 250ms;
        }
        health.report_progress();
        std::this_thread::sleep_for(25ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return vision::run_application(
        argc,
        argv,
        [&]() {
            run(argc == 3 ? argv[2] : nullptr);
        },
        "[FullVision|RawVision]");
}
