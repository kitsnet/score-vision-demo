// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include <cstdint>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <vector>

namespace vision
{
class PpmOutput
{
  public:
    explicit PpmOutput(const char* path) : path_(path), temporary_(path_)
    {
        temporary_ += ".tmp";
        {
            std::ofstream probe(temporary_, std::ios::binary | std::ios::trunc);
            if (!probe)
                throw std::runtime_error("cannot open viewer output: " + temporary_.string());
        }
        std::filesystem::remove(temporary_);
    }

    void present(unsigned width, unsigned height, const std::vector<uint8_t>& rgb) const
    {
        std::ofstream out(temporary_, std::ios::binary | std::ios::trunc);
        out << "P6\n" << width << " " << height << "\n255\n";
        out.write(reinterpret_cast<const char*>(rgb.data()), rgb.size());
        out.close();
        if (!out)
            throw std::runtime_error("render write");
        std::filesystem::rename(temporary_, path_);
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
