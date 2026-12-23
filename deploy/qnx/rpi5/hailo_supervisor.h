// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <chrono>
#include <csignal>

namespace vision::board
{
struct Services
{
    const char* launcher{"/opt/score-vision/lifecycle/bin/policy_exec"};
    const char* driver{"/dev/hailo"};
    const char* worker{"/dev/name/local/vision-hailo"};
    std::chrono::milliseconds startup{15000}, stall{3000}, grace{1000}, teardown{3000}, poll{100}, backoff{1000};
};

bool configure_log_pipe();
int supervise(const Services& services, const char* uid, const volatile std::sig_atomic_t& stopping);
}  // namespace vision::board
