// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "libs/application/error.h"
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <vector>

namespace vision
{
class PpmOutput
{
  public:
    explicit PpmOutput(const char* path) : path_(path), temporary_(path_)
    {
        temporary_ += ".tmp";
    }

    score::Result<void> check() const
    {
        std::ofstream probe(temporary_, std::ios::binary | std::ios::trunc);
        if (!probe)
            return score::MakeUnexpected(AppError::io, "cannot open viewer output");
        probe.close();
        std::error_code ec;
        std::filesystem::remove(temporary_, ec);
        if (!probe || ec)
            return score::MakeUnexpected(AppError::io, "cannot clean up viewer output probe");
        return {};
    }

    score::Result<void> present(unsigned width, unsigned height, const std::vector<uint8_t>& rgb) const
    {
        std::ofstream out(temporary_, std::ios::binary | std::ios::trunc);
        if (!out)
            return score::MakeUnexpected(AppError::io, "cannot open viewer output");
        out << "P6\n" << width << " " << height << "\n255\n";
        out.write(reinterpret_cast<const char*>(rgb.data()), rgb.size());
        out.close();
        std::error_code ec;
        if (out)
            std::filesystem::rename(temporary_, path_, ec);
        if (!out || ec)
        {
            std::filesystem::remove(temporary_, ec);
            return score::MakeUnexpected(AppError::io, out ? "cannot replace viewer output" : "render write");
        }
        return {};
    }

    void clear() const
    {
        std::error_code ec;
        std::filesystem::remove(path_, ec);
    }

  private:
    std::filesystem::path path_, temporary_;
};
}  // namespace vision
