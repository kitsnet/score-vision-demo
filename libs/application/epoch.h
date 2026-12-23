// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "libs/application/error.h"
#include <cstdint>
#include <fstream>

namespace vision
{
// Read the platform random source directly so a failed read is a startup
// error. Reusing an epoch could pair frames from different process lifetimes.
inline score::Result<uint64_t> new_epoch()
{
    std::ifstream source("/dev/urandom", std::ios::binary);
    uint64_t epoch{};
    if (!source.read(reinterpret_cast<char*>(&epoch), sizeof(epoch)))
        return score::MakeUnexpected(AppError::io, "cannot read a stream epoch from /dev/urandom");
    return epoch | uint64_t{1};
}
}  // namespace vision
