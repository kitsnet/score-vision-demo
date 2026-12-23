// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

// Keep two generations of complete console records on the volatile filesystem.
#include <cstdio>
#include <iostream>
#include <string>
#include <string_view>

namespace
{

struct Log
{
    const char* path;
    const char* previous;
    std::size_t limit;
};

constexpr Log lifecycle{"lifecycle.log", "lifecycle.log.1", 8 * 1024 * 1024};
constexpr Log hailo{"hailo.log", "hailo.log.1", 256 * 1024};

int LogError(const Log& config)
{
    std::perror(config.path);
    return 1;
}

}  // namespace

int main(int argc, char** argv)
{
    if (argc != 1 && (argc != 2 || std::string_view(argv[1]) != "--hailo"))
        return 1;
    const auto& config = argc == 1 ? lifecycle : hailo;
    auto* log = std::fopen(config.path, "w");
    if (log == nullptr)
    {
        return LogError(config);
    }

    std::size_t bytes_written = 0;
    for (std::string line; std::getline(std::cin, line);)
    {
        constexpr char kTruncated[] = " [record truncated]";
        if (line.size() >= config.limit)
        {
            line.resize(config.limit - sizeof(kTruncated));
            line += kTruncated;
        }
        line += '\n';
        if (bytes_written + line.size() > config.limit)
        {
            if (std::fclose(log) != 0 || std::rename(config.path, config.previous) != 0)
            {
                return LogError(config);
            }
            log = std::fopen(config.path, "w");
            if (log == nullptr)
            {
                return LogError(config);
            }
            bytes_written = 0;
        }
        if (std::fwrite(line.data(), 1, line.size(), log) != line.size() || std::fflush(log) != 0)
        {
            return LogError(config);
        }
        bytes_written += line.size();
    }
    if (std::cin.bad())
    {
        return LogError(config);
    }
    return std::fclose(log) == 0 ? 0 : LogError(config);
}
