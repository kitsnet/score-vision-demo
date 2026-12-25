// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstdint>

namespace vision::rpi5
{
// Require an idle button after boot, then a debounced press and release.
// An already held key must not turn a power-on into a reboot.
class TrialButton
{
  public:
    bool Update(bool pressed, std::uint64_t now_ms)
    {
        if (pressed != sample_)
        {
            sample_ = pressed;
            since_ms_ = now_ms;
        }
        if (now_ms - since_ms_ < 50)
        {
            return false;
        }
        if (!pressed)
        {
            const bool released = state_ == State::Pressed;
            state_ = State::Ready;
            return released;
        }
        if (state_ == State::Ready)
        {
            state_ = State::Pressed;
        }
        return false;
    }

  private:
    enum class State
    {
        WaitingForIdle,
        Ready,
        Pressed
    };
    State state_ = State::WaitingForIdle;
    bool sample_ = true;
    std::uint64_t since_ms_ = 0;
};
}  // namespace vision::rpi5
