// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/transport/score_transport.h"
#include "score/mw/lifecycle/alive.h"
#include "score/mw/lifecycle/report_running.h"
#include "score/mw/log/logging.h"
#include <charconv>
#include <sys/stat.h>
#include <unistd.h>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <exception>
#include <optional>
#include <stdexcept>
#include <string>
#include <string_view>

namespace vision
{
inline volatile std::sig_atomic_t stop_requested = 0;

inline void request_stop(int)
{
    stop_requested = 1;
}

inline bool lifecycle_managed()
{
    const auto* managed = std::getenv("VISION_LIFECYCLE_MANAGED");
    return managed && std::string_view(managed) == "1";
}

// Own one Alive client on the same thread that reports completed loop work.
class ApplicationHealth
{
  public:
    explicit ApplicationHealth(const char* role)
    {
        if (!lifecycle_managed())
            return;

        const auto* setting = std::getenv("VISION_ALIVE_INTERVAL_MS");
        const std::string_view value = setting ? setting : "";
        unsigned milliseconds{};
        const auto* end = value.data() + value.size();
        const auto result = std::from_chars(value.data(), end, milliseconds);
        if (result.ec != std::errc{} || result.ptr != end || milliseconds == 0)
            throw std::runtime_error("VISION_ALIVE_INTERVAL_MS must be a positive integer");

        interval_ = std::chrono::milliseconds(milliseconds);
        alive_.emplace(role);
        if (score_mw_lifecycle_report_running() != 0)
            throw std::runtime_error("Launch Manager did not acknowledge readiness");
        score::mw::log::LogInfo("DIAG") << (std::string("READY ") + role + ' ' + std::to_string(getpid()) +
                                            " uid=" + std::to_string(geteuid()) + " gid=" + std::to_string(getegid()) +
                                            " supplementary_groups=" + std::to_string(getgroups(0, nullptr)));
    }

    void report_progress()
    {
        if (!alive_ || stop_requested)
            return;

        const auto now = Clock::now();
        if (now >= next_report_)
        {
            alive_->ReportAlive();
            next_report_ = now + interval_;
        }
    }

  private:
    using Clock = std::chrono::steady_clock;
    Clock::time_point next_report_ = Clock::time_point::min();
    std::chrono::milliseconds interval_{};
    std::optional<score::mw::lifecycle::Alive> alive_;
};

inline void log_frame(const char* kind, FrameId id, uint64_t estimator_epoch = 0)
{
    score::mw::log::LogDebug("DIAG") << std::string_view(kind) << id.epoch << id.sequence << estimator_epoch;
}

template <class Run>
int run_application(int argc, char** argv, Run run, const char* optional_arguments = nullptr, int optional_count = 1)
{
    if (const auto* config = std::getenv("MW_LOG_CONFIG_FILE"))
    {
        struct stat info{};
        if (stat(config, &info) != 0 || !S_ISREG(info.st_mode) || access(config, R_OK) != 0)
        {
            score::mw::log::LogError("INIT") << "Cannot read MW_LOG_CONFIG_FILE" << std::string_view(config);
            return 1;
        }
    }

    if (argc != 2 && (!optional_arguments || argc != 2 + optional_count))
    {
        auto usage = score::mw::log::LogError("INIT");
        usage << "usage:" << std::string_view(argv[0]) << std::string_view(transport_argument);
        if (optional_arguments)
            usage << std::string_view(optional_arguments);
        return 2;
    }

    std::signal(SIGTERM, request_stop);
    std::signal(SIGINT, request_stop);
    try
    {
        if (lifecycle_managed())
        {
            const std::string_view executable(argv[0]);
            score::mw::log::LogInfo("DIAG")
                << "START" << executable.substr(executable.find_last_of('/') + 1) << getpid();
        }
        init_transport(argv[1]);
        run();
        return 0;
    }
    catch (const std::exception& error)
    {
        score::mw::log::LogError("INIT") << std::string_view(argv[0]) << std::string_view(error.what());
        return 1;
    }
}
}  // namespace vision
