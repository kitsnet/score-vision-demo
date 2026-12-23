// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "score/result/result.h"
#include <string_view>

namespace vision
{
enum class AppError : score::result::ErrorCode
{
    configuration,
    lifecycle,
    io,
    inference,
    unavailable,
};

class AppErrorDomain final : public score::result::ErrorDomain
{
    std::string_view MessageFor(const score::result::ErrorCode& code) const noexcept override
    {
        switch (static_cast<AppError>(code))
        {
            case AppError::configuration:
                return "Invalid configuration";
            case AppError::lifecycle:
                return "Lifecycle failure";
            case AppError::io:
                return "I/O failure";
            case AppError::inference:
                return "Inference failure";
            case AppError::unavailable:
                return "Inference temporarily unavailable";
        }
        return "Unknown application error";
    }
};

// Baselibs compares domain addresses and borrows the message. Keep the domain
// shared across translation units and use stable text for the detail.
inline constexpr AppErrorDomain app_error_domain{};
inline score::result::Error MakeError(AppError code, std::string_view detail) noexcept
{
    return {static_cast<score::result::ErrorCode>(code), app_error_domain, detail};
}
}  // namespace vision
