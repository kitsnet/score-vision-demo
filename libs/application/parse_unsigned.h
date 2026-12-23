// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <charconv>
#include <optional>
#include <string_view>

namespace vision
{
inline std::optional<unsigned> parse_unsigned(std::string_view value) noexcept
{
    if (value.empty())
        return std::nullopt;
    unsigned number{};
    const auto* end = value.data() + value.size();
    const auto result = std::from_chars(value.data(), end, number);
    if (result.ec != std::errc{} || result.ptr != end)
        return std::nullopt;
    return number;
}
}  // namespace vision
