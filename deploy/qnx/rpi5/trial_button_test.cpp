// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "deploy/qnx/rpi5/trial_button.h"

#include <gtest/gtest.h>

namespace vision::rpi5
{
TEST(TrialButton, HeldAtPowerOnDoesNotReboot)
{
    TrialButton button;
    EXPECT_FALSE(button.Update(true, 0));
    EXPECT_FALSE(button.Update(true, 2000));
    EXPECT_FALSE(button.Update(false, 2010));
    EXPECT_FALSE(button.Update(false, 2060));
    EXPECT_FALSE(button.Update(false, 6000));
}

TEST(TrialButton, RejectsBounceAndRequiresDebouncedRelease)
{
    TrialButton button;
    EXPECT_FALSE(button.Update(false, 0));
    EXPECT_FALSE(button.Update(false, 50));
    EXPECT_FALSE(button.Update(true, 100));
    EXPECT_FALSE(button.Update(true, 149));
    EXPECT_FALSE(button.Update(false, 150));
    EXPECT_FALSE(button.Update(false, 200));

    EXPECT_FALSE(button.Update(true, 300));
    EXPECT_FALSE(button.Update(true, 350));
    EXPECT_FALSE(button.Update(false, 400));
    EXPECT_FALSE(button.Update(true, 410));
    EXPECT_FALSE(button.Update(false, 420));
    EXPECT_FALSE(button.Update(false, 469));
    EXPECT_TRUE(button.Update(false, 470));
    EXPECT_FALSE(button.Update(false, 480));
}
}  // namespace vision::rpi5
