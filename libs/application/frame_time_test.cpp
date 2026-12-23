// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "libs/application/frame_time.h"
#include <gtest/gtest.h>
#include <cstdlib>
#include <exception>

namespace
{
TEST(FrameTimeDeathTest, ClockFailureTerminatesWithoutAnActiveException)
{
    EXPECT_EXIT(
        {
            std::set_terminate([] {
                std::_Exit(std::current_exception() ? 1 : 42);
            });
            (void)vision::clock_ns(static_cast<clockid_t>(-1));
        },
        testing::ExitedWithCode(42),
        "");
}
}  // namespace
