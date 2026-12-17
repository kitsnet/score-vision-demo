// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstdint>

namespace vision
{
struct InferenceTiming
{
    uint64_t preprocessed_ns;
    uint64_t inferred_ns;
    uint64_t finished_ns;
};
}  // namespace vision
