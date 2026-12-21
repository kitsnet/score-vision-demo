// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "deploy/qnx/rpi5/hailo_supervisor.h"
#include <cstdlib>

namespace
{
volatile std::sig_atomic_t stopping = 0;
void stop(int)
{
    stopping = 1;
}
}  // namespace

int main(int argc, char** argv)
{
    if (argc != 2 || std::signal(SIGTERM, stop) == SIG_ERR || std::signal(SIGCHLD, SIG_DFL) == SIG_ERR)
        return EXIT_FAILURE;
    return vision::board::supervise({}, argv[1], stopping);
}
