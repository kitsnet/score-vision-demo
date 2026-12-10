// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include <screen/screen.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <cerrno>
#include <chrono>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <thread>

namespace
{
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;

constexpr int kSize[] = {640, 480};
constexpr int kFormat = SCREEN_FORMAT_RGBA8888;
constexpr int kBytesPerPixel = 4;
constexpr std::array<std::array<std::uint8_t, kBytesPerPixel>, 8> kColors{{
    {255, 255, 255, 255},
    {255, 255, 0, 255},
    {0, 255, 255, 255},
    {0, 255, 0, 255},
    {255, 0, 255, 255},
    {255, 0, 0, 255},
    {0, 0, 255, 255},
    {0, 0, 0, 255},
}};

bool Check(int result, const char* operation)
{
    if (result == 0)
    {
        return true;
    }
    std::fprintf(stderr, "SCREEN_PROBE %s: %s\n", operation, std::strerror(errno));
    return false;
}

struct Window
{
    screen_context_t context{};
    screen_window_t handle{};

    ~Window()
    {
        if (handle)
        {
            screen_destroy_window(handle);
        }
        if (context)
        {
            screen_destroy_context(context);
        }
    }

    bool Create()
    {
        const int usage = SCREEN_USAGE_WRITE;
        const int visible = 1;
        return Check(screen_create_context(&context, SCREEN_APPLICATION_CONTEXT), "create context") &&
               Check(screen_create_window(&handle, context), "create window") &&
               Check(screen_set_window_property_iv(handle, SCREEN_PROPERTY_USAGE, &usage), "set CPU usage") &&
               Check(screen_set_window_property_iv(handle, SCREEN_PROPERTY_FORMAT, &kFormat), "set RGBA8888") &&
               Check(screen_set_window_property_iv(handle, SCREEN_PROPERTY_SIZE, kSize), "set window size") &&
               Check(screen_set_window_property_iv(handle, SCREEN_PROPERTY_BUFFER_SIZE, kSize), "set buffer size") &&
               Check(screen_create_window_buffers(handle, 3), "allocate Screen buffers") &&
               Check(screen_set_window_property_iv(handle, SCREEN_PROPERTY_VISIBLE, &visible), "show window");
    }
};

bool Paint(screen_buffer_t buffer, int phase)
{
    int format = 0;
    int stride = 0;
    int size[2]{};
    void* pointer = nullptr;
    if (!Check(screen_get_buffer_property_iv(buffer, SCREEN_PROPERTY_FORMAT, &format), "read format") ||
        !Check(screen_get_buffer_property_iv(buffer, SCREEN_PROPERTY_STRIDE, &stride), "read stride") ||
        !Check(screen_get_buffer_property_iv(buffer, SCREEN_PROPERTY_BUFFER_SIZE, size), "read dimensions") ||
        !Check(screen_get_buffer_property_pv(buffer, SCREEN_PROPERTY_POINTER, &pointer), "map CPU buffer"))
    {
        return false;
    }
    if (format != kFormat || size[0] != kSize[0] || size[1] != kSize[1] || stride < kSize[0] * kBytesPerPixel ||
        stride % kBytesPerPixel != 0 || !pointer)
    {
        std::fprintf(
            stderr, "SCREEN_PROBE invalid buffer format=%d size=%dx%d stride=%d\n", format, size[0], size[1], stride);
        return false;
    }
    if (phase == 0)
    {
        std::printf("SCREEN_PROBE format=RGBA8888 size=%dx%d stride=%d\n", size[0], size[1], stride);
    }
    std::array<std::uint8_t, kSize[0] * kBytesPerPixel> row;
    for (int x = 0; x < kSize[0]; ++x)
    {
        const auto& color = kColors[((x + phase) % kSize[0]) / (kSize[0] / kColors.size())];
        std::copy(color.begin(), color.end(), row.begin() + x * kBytesPerPixel);
    }
    auto* pixels = static_cast<std::uint8_t*>(pointer);
    for (int y = 0; y < kSize[1]; ++y)
    {
        std::memcpy(pixels + static_cast<std::size_t>(y) * stride, row.data(), row.size());
    }
    return true;
}

bool Present(screen_window_t window)
{
    const auto deadline = Clock::now() + 10s;
    Clock::duration longest_post{};
    int frames = 0;
    int busy = 0;
    while (Clock::now() < deadline)
    {
        screen_buffer_t buffer{};
        if (screen_dequeue_window_render_buffer(&buffer, window, SCREEN_DONT_BLOCK) != 0)
        {
            if (errno != EAGAIN && errno != EWOULDBLOCK)
            {
                return Check(-1, "dequeue buffer");
            }
            ++busy;
            std::this_thread::sleep_for(2ms);
            continue;
        }
        if (!Paint(buffer, frames * 4))
        {
            return false;
        }
        const auto before = Clock::now();
        if (!Check(screen_post_window(window, buffer, 0, nullptr, SCREEN_DONT_BLOCK), "post without waiting"))
        {
            return false;
        }
        longest_post = std::max(longest_post, Clock::now() - before);
        ++frames;
        std::this_thread::sleep_until(before + 16ms);
    }
    std::printf("SCREEN_PROBE posts=%d busy_dequeues=%d max_post_us=%lld\n",
                frames,
                busy,
                static_cast<long long>(std::chrono::duration_cast<std::chrono::microseconds>(longest_post).count()));
    // Flag service stalls while allowing ordinary scheduling and IPC latency.
    return frames > 1 && longest_post < 100ms;
}
}  // namespace

int main()
{
    std::printf("SCREEN_PROBE uid=%u gid=%u\n", static_cast<unsigned>(geteuid()), static_cast<unsigned>(getegid()));
    if (geteuid() == 0)
    {
        std::fputs("SCREEN_PROBE requires unprivileged viewer credentials\n", stderr);
        return 1;
    }
    Window window;
    if (!window.Create() || !Present(window.handle))
    {
        return 1;
    }
    std::puts("SCREEN_PROBE PASS");
}
