// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/camera_provider/imx708.h"
#include "libs/application/multimedia_worker.h"
#include "libs/image/nv12_downscale.h"
#include <camera/camera_api.h>
#include <camera/camera_config.h>
#include <camera/camera_extended.h>
#include <array>
#include <cmath>
#include <limits>
#include <mutex>
#include <string_view>

namespace vision
{
namespace
{
constexpr camera_res_t capture_size{1536, 864};
constexpr double capture_rate = 30.0;
constexpr uint64_t frame_period_us = 1'000'000 / 30;
constexpr uint64_t capture_timeout_ns = 2'000'000'000;

bool check(camera_error_t result, const char* operation)
{
    if (result == CAMERA_EOK)
        return true;
    score::mw::log::LogWarn("DIAG") << "IMX708" << std::string_view(operation) << "error" << result;
    return false;
}

Nv12View view_of(const camera_buffer_t& buffer)
{
    if (buffer.frametype != CAMERA_FRAMETYPE_NV12)
        return {};
    const auto& layout = buffer.framedesc.nv12;
    if (layout.width != capture_size.width || layout.height != capture_size.height || layout.uv_offset < 0 ||
        layout.uv_stride < 0)
        return {};

    // Camera API framesize describes the structure, not the mapped pixels.
    // The pinned ABI provides the image span through the final pixel via its layout.
    const auto uv_offset = static_cast<uint64_t>(layout.uv_offset);
    const auto uv_stride = static_cast<uint64_t>(layout.uv_stride);
    const auto uv_rows = layout.height / 2 - 1;
    constexpr auto max_span = uint64_t(std::numeric_limits<std::ptrdiff_t>::max());
    if (uv_offset > max_span - layout.width || uv_stride > (max_span - uv_offset - layout.width) / uv_rows)
        return {};
    return {buffer.framebuf,
            static_cast<std::size_t>(uv_offset + uv_stride * uv_rows + layout.width),
            layout.width,
            layout.height,
            layout.stride,
            static_cast<std::size_t>(uv_stride),
            static_cast<std::size_t>(uv_offset)};
}
}  // namespace

struct Imx708::Capture
{
    std::unique_ptr<VideoFrame> pending = std::make_unique<VideoFrame>();
    std::mutex mutex;
    bool available = false;
    int64_t last_camera_us = 0;
    uint64_t last_capture_ns = 0;
    std::array<std::size_t, 3> geometry{};
    bool geometry_changed = false;
    std::atomic<bool> accepting{false}, disconnected{false};
    std::atomic<int> drop_key{-1};
    std::atomic<uint64_t> last_frame_ns{0};
    std::atomic<uint64_t> received{0}, invalid{0}, discarded{0}, gaps{0}, timestamp_fallback{0}, driver_drops{0};

    camera_handle_t handle = CAMERA_HANDLE_INVALID;
    bool started = false;
    unsigned failed_closes = 0;
    uint64_t next_attempt = 0;
    uint64_t last_published = 0, last_publish_drops = 0;
    MultimediaStats stats;
    MultimediaWorker worker{[this] {
                                poll();
                            },
                            [this] {
                                if (!close())
                                    std::_Exit(EXIT_FAILURE);
                            }};

    static void frame(camera_handle_t, camera_buffer_t* buffer, void* context)
    {
        auto& self = *static_cast<Capture*>(context);
        if (!self.accepting)
            return;

        ++self.received;
        const auto arrival = now_ns();
        const std::unique_lock<std::mutex> lock(self.mutex, std::try_to_lock);
        if (!lock.owns_lock())
        {
            ++self.discarded;
            return;
        }
        const auto source = buffer ? view_of(*buffer) : Nv12View{};
        if (!downscale_nv12_half(source, *self.pending))
        {
            ++self.invalid;
            return;
        }

        // The pinned Camera API defaults to CLOCK_MONOTONIC, in microseconds.
        // Validate domain and ordering before using the driver timestamp for LoLa.
        const auto camera_us = buffer->frametimestamp;
        const auto arrival_us = arrival / 1000;
        if (camera_us > self.last_camera_us && uint64_t(camera_us) <= arrival_us &&
            arrival_us - uint64_t(camera_us) < 250'000 && uint64_t(camera_us) * 1000 > self.last_capture_ns)
        {
            if (self.last_camera_us)
            {
                const auto intervals =
                    (uint64_t(camera_us - self.last_camera_us) + frame_period_us / 2) / frame_period_us;
                if (intervals > 1)
                    self.gaps += intervals - 1;
            }
            self.pending->capture_ns = uint64_t(camera_us) * 1000;
            self.last_camera_us = camera_us;
        }
        else
        {
            ++self.timestamp_fallback;
            self.pending->capture_ns = arrival;
        }
        self.last_capture_ns = self.pending->capture_ns;
        const std::array actual{source.y_stride, source.uv_stride, source.uv_offset};
        self.geometry_changed |= actual != self.geometry;
        self.geometry = actual;
        self.last_frame_ns = arrival;
        if (self.available)
            ++self.discarded;
        self.available = true;
        // The callback returns ownership of the vendor buffer to Camera API.
    }

    static void status(camera_handle_t, camera_devstatus_t status, uint16_t extra, void* context)
    {
        auto& self = *static_cast<Capture*>(context);
        if (status == CAMERA_STATUS_FRAME_DROPPED)
            self.drop_key = extra;
        if (status == CAMERA_STATUS_DISCONNECTED)
            self.disconnected = true;
    }

    bool open()
    {
        std::array<camera_unit_t, CAMERA_UNIT_NUM_UNITS> units{};
        unsigned count = 0;
        if (camera_get_supported_cameras(units.size(), &count, units.data()) != CAMERA_EOK || count == 0 ||
            count > units.size())
            return false;
        // The Pi image exposes only IMX708 units. Use the first accessible port.
        if (!check(camera_open(units.front(), CAMERA_MODE_RO | CAMERA_MODE_PWRITE, &handle), "open"))
            return false;
        if (!check(camera_set_vf_property(handle,
                                          CAMERA_IMGPROP_CREATEWINDOW,
                                          0,
                                          CAMERA_IMGPROP_FORMAT,
                                          CAMERA_FRAMETYPE_NV12,
                                          CAMERA_IMGPROP_WIDTH,
                                          capture_size.width,
                                          CAMERA_IMGPROP_HEIGHT,
                                          capture_size.height,
                                          CAMERA_IMGPROP_FRAMERATE,
                                          capture_rate),
                   "request 1536x864 NV12 at 30 fps"))
            return false;

        camera_frametype_t format{};
        unsigned width = 0, height = 0;
        double rate = 0;
        if (!check(camera_get_vf_property(handle,
                                          CAMERA_IMGPROP_FORMAT,
                                          &format,
                                          CAMERA_IMGPROP_WIDTH,
                                          &width,
                                          CAMERA_IMGPROP_HEIGHT,
                                          &height,
                                          CAMERA_IMGPROP_FRAMERATE,
                                          &rate),
                   "read selected mode"))
            return false;
        if (format != CAMERA_FRAMETYPE_NV12 || width != capture_size.width || height != capture_size.height ||
            !std::isfinite(rate) || std::abs(rate - capture_rate) > 0.001)
        {
            score::mw::log::LogWarn("DIAG") << "IMX708_UNEXPECTED_MODE" << format << width << height << rate;
            return false;
        }
        disconnected = false;
        last_frame_ns = now_ns();
        accepting = true;
        started = check(camera_start_viewfinder(handle, frame, status, this), "start viewfinder");
        if (started)
            score::mw::log::LogInfo("DIAG")
                << "IMX708_STARTED" << static_cast<int>(units.front()) << width << height << rate;
        return started;
    }

    bool close()
    {
        accepting = false;
        if (started)
        {
            check(camera_stop_viewfinder(handle), "stop viewfinder");
            started = false;
        }
        if (handle != CAMERA_HANDLE_INVALID)
        {
            const auto result = camera_close(handle);
            // Sensor Framework can invalidate an open handle when it stops.
            if (result == CAMERA_EBADF)
                score::mw::log::LogInfo("DIAG") << "IMX708_HANDLE_INVALID";
            else if (!check(result, "close"))
                return false;
            handle = CAMERA_HANDLE_INVALID;
        }
        const std::lock_guard<std::mutex> lock(mutex);
        available = false;
        last_camera_us = 0;
        last_capture_ns = 0;
        geometry = {};
        geometry_changed = false;
        drop_key = -1;
        return true;
    }

    void poll()
    {
        const auto last_frame = last_frame_ns.load();
        const auto now = now_ns();
        if (started && !disconnected && fresh(last_frame, now, capture_timeout_ns))
        {
            const auto key = drop_key.exchange(-1);
            if (key >= 0)
            {
                uint64_t count = 0;
                if (check(camera_get_frame_stats_property(handle, key, CAMERA_FRAME_STATS_DROPPED_COUNT, &count),
                          "read driver drops"))
                    driver_drops += count;
            }
            return;
        }
        if (now < next_attempt)
            return;
        next_attempt = now + 1'000'000'000;
        if (!close())
        {
            if (++failed_closes == 3)
            {
                // The vendor client may still own callbacks. Reclaim it with a
                // process restart if repeated close attempts cannot free it.
                score::mw::log::LogError("DIAG") << "IMX708_CLOSE_RESTART";
                std::_Exit(EXIT_FAILURE);
            }
            return;
        }
        failed_closes = 0;
        if (!open())
            close();
    }
};

Imx708::Imx708() : capture_(std::make_unique<Capture>()) {}
Imx708::~Imx708() = default;

bool Imx708::take(std::unique_ptr<VideoFrame>& frame)
{
    const std::unique_lock<std::mutex> lock(capture_->mutex, std::try_to_lock);
    if (!lock.owns_lock() || !capture_->available || capture_->disconnected || !capture_->accepting)
        return false;
    frame.swap(capture_->pending);
    capture_->available = false;
    return true;
}

bool Imx708::healthy()
{
    return capture_->worker.healthy();
}

void Imx708::report_stats(uint64_t published, uint64_t publish_drops)
{
    auto& c = *capture_;
    std::array<std::size_t, 3> geometry{};
    {
        const std::unique_lock<std::mutex> lock(c.mutex, std::try_to_lock);
        if (lock.owns_lock() && c.geometry_changed)
        {
            geometry = c.geometry;
            c.geometry_changed = false;
        }
    }
    if (geometry[0])
        score::mw::log::LogInfo("DIAG") << "IMX708_LAYOUT y_stride uv_stride uv_offset" << geometry[0] << geometry[1]
                                        << geometry[2];
    if (c.stats.due())
    {
        score::mw::log::LogInfo("DIAG") << "IMX708_STATS elapsed_ms cpu_ms received invalid discarded cadence_gaps "
                                           "timestamp_fallback driver_drops published publish_drops"
                                        << c.stats.elapsed_ms << c.stats.cpu_ms << c.received.exchange(0)
                                        << c.invalid.exchange(0) << c.discarded.exchange(0) << c.gaps.exchange(0)
                                        << c.timestamp_fallback.exchange(0) << c.driver_drops.exchange(0)
                                        << published - c.last_published << publish_drops - c.last_publish_drops;
        c.last_published = published;
        c.last_publish_drops = publish_drops;
    }
}
}  // namespace vision
