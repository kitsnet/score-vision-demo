// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "apps/pose_viewer/live_presentation.h"
#include "libs/application/error.h"
#include "libs/application/parse_unsigned.h"
#include <cstdint>
#include <optional>
#include <string_view>

namespace vision
{
struct ViewerSettings
{
    const char* output;
    bool screen;
    bool hud;
    // Exact matching has its own freshness limits.
    std::optional<uint64_t> live_pose_age_ns;
};

inline score::Result<ViewerSettings> viewer_settings(const char* output,
                                                     const char* backend,
                                                     const char* mode,
                                                     const char* hud,
                                                     const char* age)
{
    const bool screen = backend && std::string_view(backend) == "screen";
    if (backend && !screen)
        return score::MakeUnexpected(AppError::configuration, "VISION_VIEWER_BACKEND must be screen when set");
    const std::string_view selection = mode ? mode : (screen ? "live" : "exact");
    if (selection != "live" && selection != "exact")
        return score::MakeUnexpected(AppError::configuration, "VISION_VIEWER_MODE must be live or exact");
    const bool hud_enabled = hud && std::string_view(hud) == "1";
    if (hud && !hud_enabled && std::string_view(hud) != "0")
        return score::MakeUnexpected(AppError::configuration, "VISION_VIEWER_HUD must be 0 or 1");
    if (!output && !screen)
        output = "latest.ppm";
    ViewerSettings settings{output, screen, hud_enabled, std::nullopt};
    if (selection == "live")
    {
        settings.live_pose_age_ns = LivePresentation::default_pose_age_ns;
        if (age)
        {
            const auto age_ms = parse_unsigned(age);
            if (!age_ms || *age_ms == 0)
                return score::MakeUnexpected(AppError::configuration,
                                             "VISION_VIEWER_MAX_POSE_AGE_MS must be a positive integer");
            settings.live_pose_age_ns = uint64_t(*age_ms) * 1'000'000;
        }
    }
    return settings;
}
}  // namespace vision
