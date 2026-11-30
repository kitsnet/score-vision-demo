// SPDX-License-Identifier: Apache-2.0
#pragma once

#ifdef VISION_DEVELOPMENT_TRANSPORT
#include "dev_transport.h"
#else
#include "score_transport.h"
#endif
#include <csignal>
#include <exception>
#include <iostream>

namespace vision
{
inline volatile std::sig_atomic_t stop_requested = 0;

inline void request_stop(int)
{
    stop_requested = 1;
}

inline void log_frame(const char* kind, FrameId id, uint64_t estimator_epoch = 0)
{
    std::cout << kind << ' ' << id.epoch << ' ' << id.sequence << ' ' << estimator_epoch << std::endl;
}

template <class Run>
int run_application(int argc, char** argv, Run run, const char* optional_argument = nullptr)
{
    if (argc < 2 || argc > (optional_argument ? 3 : 2))
    {
        std::cerr << "usage: " << argv[0] << ' ' << transport_argument;
        if (optional_argument)
            std::cerr << ' ' << optional_argument;
        std::cerr << '\n';
        return 2;
    }

    std::signal(SIGTERM, request_stop);
    std::signal(SIGINT, request_stop);
    try
    {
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
