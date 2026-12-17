// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "apps/pose_viewer/live_presentation.h"
#include <charconv>
#include <cstdint>
#include <optional>
#include <stdexcept>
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

inline uint64_t live_pose_age(const char* setting)
{
    if (!setting)
        return LivePresentation::default_pose_age_ns;
    const std::string_view value(setting);
    const auto end = value.data() + value.size();
    unsigned age_ms{};
    const auto parsed = std::from_chars(value.data(), end, age_ms);
    if (parsed.ec != std::errc{} || parsed.ptr != end || age_ms == 0)
        throw std::runtime_error("VISION_VIEWER_MAX_POSE_AGE_MS must be a positive integer");
    return uint64_t(age_ms) * 1'000'000;
}

inline ViewerSettings viewer_settings(const char* output,
                                      const char* backend,
                                      const char* mode,
                                      const char* hud,
                                      const char* age)
{
    const bool screen = backend && std::string_view(backend) == "screen";
    if (backend && !screen)
        throw std::runtime_error("VISION_VIEWER_BACKEND must be screen when set");
    const std::string_view selection = mode ? mode : (screen ? "live" : "exact");
    if (selection != "live" && selection != "exact")
        throw std::runtime_error("VISION_VIEWER_MODE must be live or exact");
    const bool hud_enabled = hud && std::string_view(hud) == "1";
    if (hud && !hud_enabled && std::string_view(hud) != "0")
        throw std::runtime_error("VISION_VIEWER_HUD must be 0 or 1");
    if (!output && !screen)
        output = "latest.ppm";
    ViewerSettings settings{output, screen, hud_enabled, std::nullopt};
    if (selection == "live")
        settings.live_pose_age_ns = live_pose_age(age);
    return settings;
}
}  // namespace vision
