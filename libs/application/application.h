// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/transport/score_transport.h"
#include "score/mw/lifecycle/alive.h"
#include "score/mw/lifecycle/report_running.h"
#include <charconv>
#include <unistd.h>
#include <chrono>
#include <csignal>
#include <cstdlib>
#include <exception>
#include <iostream>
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

inline void log_process(const char* event, std::string_view role)
{
    std::cout << (std::string(event) + ' ' + std::string(role) + ' ' + std::to_string(getpid()) + '\n') << std::flush;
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
        std::cout << (std::string("READY ") + role + ' ' + std::to_string(getpid()) +
                      " uid=" + std::to_string(geteuid()) + " gid=" + std::to_string(getegid()) +
                      " supplementary_groups=" + std::to_string(getgroups(0, nullptr)) + '\n')
                  << std::flush;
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
    std::cout << (std::string(kind) + ' ' + std::to_string(id.epoch) + ' ' + std::to_string(id.sequence) + ' ' +
                  std::to_string(estimator_epoch) + '\n')
              << std::flush;
}

template <class Run>
int run_application(int argc, char** argv, Run run, const char* optional_arguments = nullptr, int optional_count = 1)
{
    if (argc != 2 && (!optional_arguments || argc != 2 + optional_count))
    {
        std::cerr << "usage: " << argv[0] << ' ' << transport_argument;
        if (optional_arguments)
            std::cerr << ' ' << optional_arguments;
        std::cerr << '\n';
        return 2;
    }

    std::signal(SIGTERM, request_stop);
    std::signal(SIGINT, request_stop);
    try
    {
        if (lifecycle_managed())
        {
            const std::string_view executable(argv[0]);
            log_process("START", executable.substr(executable.find_last_of('/') + 1));
        }
        init_transport(argv[1]);
        run();
        return 0;
    }
    catch (const std::exception& error)
    {
        std::cerr << argv[0] << ": " << error.what() << '\n';
        return 1;
    }
}
}  // namespace vision
