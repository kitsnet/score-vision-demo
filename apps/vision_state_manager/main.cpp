// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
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
constexpr std::string_view full_vision = "FullVision";
constexpr std::string_view fallback = "fallback_run_target";
constexpr unsigned max_recovery_attempts = 4;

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
        if (target != full_vision && target != "RawVision")
            throw std::runtime_error("expected FullVision or RawVision");
        auto control = connect_control();
        if (!control->activate_run_target(RunTargetName{target}, true).has_value())
            throw std::runtime_error("Launch Manager rejected the Run Target request");
        score::mw::log::LogInfo("CTRL") << "Requested Run Target" << target;
        return;
    }

    const auto delay = recovery_delay();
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
    vision::VisionStatus status{};
    using vision::RecoveryPhase;
    using vision::VisionTarget;
    auto publish_at = Clock::time_point{};
    std::optional<Clock::time_point> recovery_started;
    bool restore_full_vision = true;
    std::optional<Clock::time_point> recover_at;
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
            recover_at.reset();
            status.target = target == full_vision                           ? VisionTarget::full
                            : (target == fallback || target == "RawVision") ? VisionTarget::raw
                                                                            : VisionTarget::unknown;
            status.phase = RecoveryPhase::idle;
            publish_at = now;
            if (pending->source == RunTargetActivationSource::kStateManagerRequest)
                restore_full_vision = target == full_vision;
            if (target == full_vision && recovery_started)
                status.recovery_ms =
                    std::chrono::duration_cast<std::chrono::milliseconds>(now - *recovery_started).count();
            if (target != fallback)
                recovery_started.reset();
            const auto reason = recovery_reason(pending->source);
            if (target == fallback)
            {
                status.phase = RecoveryPhase::fallback;
                if (reason != vision::RecoveryReason::none)
                {
                    if (!recovery_started)
                    {
                        recovery_started = now;
                        status.last_reason = reason;
                        status.recovery_ms = 0;
                    }
                    if (restore_full_vision)
                    {
                        if (status.recovery_requests < max_recovery_attempts)
                        {
                            recover_at = now + delay;
                            status.phase = RecoveryPhase::waiting;
                        }
                        else
                        {
                            status.phase = RecoveryPhase::exhausted;
                            score::mw::log::LogWarn("DIAG") << "RECOVERY_EXHAUSTED";
                        }
                    }
                }
            }
        }

        if (recover_at && Clock::now() >= *recover_at)
        {
            // An operator may have requested a different target during the delay.
            // Recheck the settled target before requesting FullVision.
            const auto current = control->get_active_run_target();
            recover_at.reset();
            if (!current.has_value())
                recover_at = Clock::now() + delay;
            else if (current.value().as_string_view() == fallback)
            {
                ++status.recovery_requests;
                score::mw::log::LogInfo("DIAG") << "RECOVERY_REQUEST FullVision" << status.recovery_requests;
                if (control->activate_run_target(RunTargetName{full_vision}, true).has_value())
                    status.phase = RecoveryPhase::restoring;
                else if (status.recovery_requests < max_recovery_attempts)
                    recover_at = Clock::now() + delay;
                else
                {
                    status.phase = RecoveryPhase::exhausted;
                    score::mw::log::LogWarn("DIAG") << "RECOVERY_EXHAUSTED";
                }
                publish_at = Clock::now();
            }
        }
        if (publisher && Clock::now() >= publish_at)
        {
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
