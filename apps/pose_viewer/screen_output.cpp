// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/screen_output.h"
#include "apps/pose_viewer/render.h"
#include "apps/pose_viewer/screen_pixels.h"
#include "apps/pose_viewer/status_hud.h"
#include "interfaces/types.h"
#include "libs/application/multimedia_worker.h"
#include <screen/screen.h>
#include <algorithm>
#include <array>
#include <cerrno>
#include <mutex>
#include <optional>

namespace vision
{
namespace
{
constexpr int pixel_format = SCREEN_FORMAT_RGBA8888;
constexpr uint64_t retry_ns = 1'000'000'000;

struct Image
{
    std::vector<uint8_t> rgb;
    unsigned width{}, height{};
    uint64_t capture_ns{};
    FrameId frame{};
    std::optional<PoseFrame> pose;
};

struct Display
{
    screen_display_t handle{};
    std::array<int, 2> size{};
};

Display window_display(screen_context_t context, screen_window_t window)
{
    void* handle = nullptr;
    if (screen_get_window_property_pv(window, SCREEN_PROPERTY_DISPLAY, &handle) != 0)
        return {};
    if (!handle)
    {
        // Screen returns null when the window uses the first (default) display.
        std::array<void*, 16> displays{};
        int count = 0;
        if (screen_get_context_property_iv(context, SCREEN_PROPERTY_DISPLAY_COUNT, &count) != 0 || count <= 0 ||
            count > static_cast<int>(displays.size()) ||
            screen_get_context_property_pv(context, SCREEN_PROPERTY_DISPLAYS, displays.data()) != 0)
            return {};
        handle = displays.front();
    }
    Display display{static_cast<screen_display_t>(handle)};
    int attached = 0;
    if (screen_get_display_property_iv(display.handle, SCREEN_PROPERTY_ATTACHED, &attached) != 0 || !attached ||
        screen_get_display_property_iv(display.handle, SCREEN_PROPERTY_SIZE, display.size.data()) != 0 ||
        display.size[0] <= 0 || display.size[1] <= 0)
        return {};
    return display;
}

bool fit_window(screen_window_t window, const Display& display, const Image& image)
{
    const int64_t width = display.size[0], height = display.size[1];
    const int size[] = {static_cast<int>(std::min(width, height * image.width / image.height)),
                        static_cast<int>(std::min(height, width * image.height / image.width))};
    const int position[] = {(display.size[0] - size[0]) / 2, (display.size[1] - size[1]) / 2};
    return size[0] > 0 && size[1] > 0 && screen_set_window_property_iv(window, SCREEN_PROPERTY_SIZE, size) == 0 &&
           screen_set_window_property_iv(window, SCREEN_PROPERTY_POSITION, position) == 0;
}

bool paint(screen_buffer_t buffer, const Image& image)
{
    int format = 0, stride = 0;
    int size[2]{};
    void* pointer = nullptr;
    if (screen_get_buffer_property_iv(buffer, SCREEN_PROPERTY_FORMAT, &format) != 0 || format != pixel_format ||
        screen_get_buffer_property_iv(buffer, SCREEN_PROPERTY_BUFFER_SIZE, size) != 0 ||
        size[0] != static_cast<int>(image.width) || size[1] != static_cast<int>(image.height) ||
        screen_get_buffer_property_iv(buffer, SCREEN_PROPERTY_STRIDE, &stride) != 0 || stride < size[0] * 4 ||
        screen_get_buffer_property_pv(buffer, SCREEN_PROPERTY_POINTER, &pointer) != 0 || !pointer)
        return false;
    auto* pixels = static_cast<uint8_t*>(pointer);
    for (int y = 0; y < size[1]; ++y)
    {
        const auto row = static_cast<std::size_t>(y);
        pack_screen_rgba8888_row(image.rgb.data() + row * image.width * 3, pixels + row * stride, image.width);
    }
    return true;
}
}  // namespace

struct ScreenOutput::Presentation
{
    std::mutex mutex;
    Image pending, image;
    screen_context_t context{};
    screen_window_t window{};
    Display display{};
    unsigned buffer_width{}, buffer_height{};
    uint64_t visible_capture_ns{}, next_attempt{}, next_display_check{};
    uint64_t rendered = 0, replaced = 0;
    const uint64_t pose_age_ns;
    StatusHud* const hud;
    bool output_failed = false;
    std::atomic<uint64_t> posted{0}, busy{0}, unavailable{0};
    MultimediaStats stats;
    MultimediaWorker worker{[this] {
                                poll();
                            },
                            [this] {
                                close();
                            }};

    Presentation(uint64_t age_ns, StatusHud* status_hud) : pose_age_ns(age_ns), hud(status_hud) {}

    void close()
    {
        if (window)
            screen_destroy_window(window);
        if (context)
            screen_destroy_context(context);
        window = {};
        context = {};
        visible_capture_ns = 0;
    }

    bool open()
    {
        const int usage = SCREEN_USAGE_WRITE;
        const int hidden = 0;
        const int buffer_size[] = {static_cast<int>(image.width), static_cast<int>(image.height)};
        if (screen_create_context(&context, SCREEN_APPLICATION_CONTEXT) != 0 ||
            screen_create_window(&window, context) != 0)
            return false;
        // Use the display assigned to this application window by Screen.
        display = window_display(context, window);
        if (!display.handle || screen_set_window_property_iv(window, SCREEN_PROPERTY_USAGE, &usage) != 0 ||
            screen_set_window_property_iv(window, SCREEN_PROPERTY_FORMAT, &pixel_format) != 0 ||
            screen_set_window_property_iv(window, SCREEN_PROPERTY_VISIBLE, &hidden) != 0 ||
            screen_set_window_property_iv(window, SCREEN_PROPERTY_BUFFER_SIZE, buffer_size) != 0 ||
            screen_set_window_property_iv(window, SCREEN_PROPERTY_SOURCE_SIZE, buffer_size) != 0 ||
            !fit_window(window, display, image) || screen_create_window_buffers(window, 3) != 0)
            return false;
        buffer_width = image.width;
        buffer_height = image.height;
        next_display_check = now_ns() + retry_ns;
        score::mw::log::LogInfo("DIAG") << "SCREEN_READY display_w display_h buffer_w buffer_h" << display.size[0]
                                        << display.size[1] << buffer_width << buffer_height;
        return true;
    }

    bool present()
    {
        screen_buffer_t buffer{};
        if (screen_dequeue_window_render_buffer(&buffer, window, SCREEN_DONT_BLOCK) != 0)
        {
            if (errno != EAGAIN && errno != EWOULDBLOCK)
                return false;
            ++busy;
            return true;
        }
        const auto* pose =
            image.pose && image.pose->count && (!pose_age_ns || fresh(image.pose->capture_ns, now_ns(), pose_age_ns))
                ? &*image.pose
                : nullptr;
        if (pose)
            render_pose(image.width, image.height, *pose, image.rgb);
        if (hud)
            hud->draw(image.width, image.height, image.rgb);
        if (!paint(buffer, image))
            return false;
        if (!fresh(image.capture_ns, now_ns()))
        {
            ++unavailable;
            return screen_enqueue_render_buffer(buffer) == 0;
        }
        const int visible = 1;
        if ((!visible_capture_ns && screen_set_window_property_iv(window, SCREEN_PROPERTY_VISIBLE, &visible) != 0) ||
            screen_post_window(window, buffer, 0, nullptr, SCREEN_DONT_BLOCK) != 0)
            return false;
        visible_capture_ns = image.capture_ns;
        const auto posted_ns = now_ns();
        ++posted;
        if (hud)
            hud->presented();
        score::mw::log::LogDebug("DIAG") << "SCREEN_POST_NS" << image.frame.epoch << image.frame.sequence
                                         << (pose ? pose->estimator_epoch : 0) << image.capture_ns << posted_ns
                                         << (pose ? pose->capture_ns : 0);
        return true;
    }

    void poll()
    {
        {
            const std::lock_guard<std::mutex> lock(mutex);
            if (pending.capture_ns)
                std::swap(image, pending);
        }
        const auto now = now_ns();
        if (window && now >= next_display_check)
        {
            const auto current = window_display(context, window);
            if (current.handle != display.handle || current.size != display.size)
                close();
            next_display_check = now + retry_ns;
        }
        if (visible_capture_ns && !fresh(visible_capture_ns, now))
        {
            const int hidden = 0;
            if (screen_set_window_property_iv(window, SCREEN_PROPERTY_VISIBLE, &hidden) != 0 ||
                screen_flush_context(context, 0) != 0)
                close();
            visible_capture_ns = 0;
        }

        if (image.capture_ns && !show(now))
            ++unavailable;
        image.capture_ns = 0;
    }

    bool show(uint64_t now)
    {
        if (!fresh(image.capture_ns, now) || now < next_attempt)
            return false;
        if (window && (image.width != buffer_width || image.height != buffer_height))
            close();
        if (window || open())
        {
            if (present())
            {
                output_failed = false;
                return true;
            }
        }
        if (!output_failed)
            score::mw::log::LogWarn("DIAG") << "SCREEN_UNAVAILABLE errno" << errno;
        output_failed = true;
        close();
        next_attempt = now_ns() + retry_ns;
        return false;
    }
};

ScreenOutput::ScreenOutput(uint64_t pose_age_ns, StatusHud* hud)
    : presentation_(std::make_unique<Presentation>(pose_age_ns, hud))
{
}
ScreenOutput::~ScreenOutput() = default;

void ScreenOutput::submit(const VideoFrame& frame, const PoseFrame* pose, std::vector<uint8_t>& rgb)
{
    auto& p = *presentation_;
    {
        const std::lock_guard<std::mutex> lock(p.mutex);
        ++p.rendered;
        if (p.pending.capture_ns)
            ++p.replaced;
        p.pending.rgb.swap(rgb);
        p.pending.width = frame.width;
        p.pending.height = frame.height;
        p.pending.capture_ns = frame.capture_ns;
        p.pending.frame = frame.id;
        if (pose)
            p.pending.pose = *pose;
        else
            p.pending.pose.reset();
    }
    p.worker.wake();
}

void ScreenOutput::clear()
{
    const std::lock_guard<std::mutex> lock(presentation_->mutex);
    if (presentation_->pending.capture_ns)
        ++presentation_->unavailable;
    presentation_->pending.capture_ns = 0;
}

bool ScreenOutput::healthy()
{
    return presentation_->worker.healthy();
}

void ScreenOutput::report_stats()
{
    auto& p = *presentation_;
    if (p.stats.due())
    {
        score::mw::log::LogInfo("DIAG") << "SCREEN_STATS elapsed_ms cpu_ms rendered posted replaced busy unavailable"
                                        << p.stats.elapsed_ms << p.stats.cpu_ms << p.rendered << p.posted.exchange(0)
                                        << p.replaced << p.busy.exchange(0) << p.unavailable.exchange(0);
        p.rendered = p.replaced = 0;
    }
}
}  // namespace vision
