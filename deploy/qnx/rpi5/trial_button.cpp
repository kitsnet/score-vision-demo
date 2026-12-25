// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "deploy/qnx/rpi5/trial_button.h"

#include <sys/mman.h>
#include <time.h>
#include <cstdio>

int main()
{
    // BCM2712 GIO bank 0, not the RP1 GPIO header. Read the existing
    // input configuration only. The Pi 5 device tree labels GPIO20 PWR_GPIO.
    constexpr std::uint64_t kGioBase = 0x107d508500ULL;
    constexpr unsigned kPower = 1U << 20;
    constexpr unsigned kLength = 12;
    auto* mapping = mmap_device_memory(nullptr, kLength, PROT_READ | PROT_NOCACHE, 0, kGioBase);
    const auto* gpio = static_cast<const volatile std::uint32_t*>(mapping);
    const bool input = mapping != MAP_FAILED && (gpio[0x08 / 4] & kPower) != 0;
    // stdout is a private RAM file. Boot messages from other services can
    // interrupt a UART line, so the host reads readiness after startup.
    std::printf("TRIAL_RETURN armed gpio20=%s timeout_s=120\n", input ? "input" : "unavailable");
    std::fflush(stdout);
    vision::rpi5::TrialButton button;
    const auto start = clock_gettime_mon_ns();
    const timespec interval{0, 10000000};
    for (;;)
    {
        const auto elapsed = (clock_gettime_mon_ns() - start) / 1000000ULL;
        const bool expired = elapsed >= 120000;
        if (expired || (input && button.Update((gpio[0x04 / 4] & kPower) == 0, elapsed)))
        {
            std::fprintf(stderr, "TRIAL_RETURN trigger=%s elapsed_ms=%llu\n", expired ? "timeout" : "button", elapsed);
            return 0;
        }
        nanosleep(&interval, nullptr);
    }
}
