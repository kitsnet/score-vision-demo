// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/transport/transport.h"
#ifdef VISION_LIFECYCLE
#include "score/mw/lifecycle/report_running.h"
#include <unistd.h>
#include <cstdlib>
#include <stdexcept>
#include <string_view>
#endif
#include <csignal>
#include <exception>
#include <iostream>
#include <string>

namespace vision
{
inline volatile std::sig_atomic_t stop_requested = 0;

inline void request_stop(int)
{
    stop_requested = 1;
}

#ifdef VISION_LIFECYCLE
inline bool lifecycle_managed()
{
    const auto* managed = std::getenv("VISION_LIFECYCLE_MANAGED");
    return managed && std::string_view(managed) == "1";
}

inline void log_process(const char* event, std::string_view role)
{
    std::cout << (std::string(event) + ' ' + std::string(role) + ' ' + std::to_string(getpid()) + '\n') << std::flush;
}
#endif

inline void report_ready(const char* role)
{
#ifdef VISION_LIFECYCLE
    if (lifecycle_managed())
    {
        if (score_mw_lifecycle_report_running() != 0)
            throw std::runtime_error("Launch Manager did not acknowledge readiness");
        log_process("READY", role);
    }
#else
    (void)role;
#endif
}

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
#ifdef VISION_LIFECYCLE
        if (lifecycle_managed())
        {
            const std::string_view executable(argv[0]);
            log_process("START", executable.substr(executable.find_last_of('/') + 1));
        }
#endif
        init_transport(argv[1]);
        run(argv[1]);
        return 0;
    }
    catch (const std::exception& error)
    {
        std::cerr << argv[0] << ": " << error.what() << '\n';
        return 1;
    }
}
}  // namespace vision
