// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

// Keep two generations of complete console records on the volatile filesystem.
#include <cstdio>
#include <iostream>
#include <string>

namespace
{

constexpr std::size_t kMaxLogBytes = 8 * 1024 * 1024;
constexpr char kLog[] = "lifecycle.log";
constexpr char kPreviousLog[] = "lifecycle.log.1";

int LogError()
{
    std::perror("lifecycle log");
    return 1;
}

}  // namespace

int main()
{
    auto* log = std::fopen(kLog, "w");
    if (log == nullptr)
    {
        return LogError();
    }

    std::size_t bytes_written = 0;
    for (std::string line; std::getline(std::cin, line);)
    {
        constexpr char kTruncated[] = " [record truncated]";
        if (line.size() >= kMaxLogBytes)
        {
            line.resize(kMaxLogBytes - sizeof(kTruncated));
            line += kTruncated;
        }
        line += '\n';
        if (bytes_written + line.size() > kMaxLogBytes)
        {
            if (std::fclose(log) != 0 || std::rename(kLog, kPreviousLog) != 0)
            {
                return LogError();
            }
            log = std::fopen(kLog, "w");
            if (log == nullptr)
            {
                return LogError();
            }
            bytes_written = 0;
        }
        if (std::fwrite(line.data(), 1, line.size(), log) != line.size() || std::fflush(log) != 0)
        {
            return LogError();
        }
        bytes_written += line.size();
    }
    if (std::cin.bad())
    {
        return LogError();
    }
    return std::fclose(log) == 0 ? 0 : LogError();
}
