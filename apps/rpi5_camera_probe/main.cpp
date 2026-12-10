// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include <camera/camera_api.h>
#include <camera/camera_config.h>
#include <camera/camera_extended.h>
#include <unistd.h>

#include <algorithm>
#include <array>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <mutex>
#include <optional>
#include <thread>

namespace
{
using namespace std::chrono_literals;
constexpr camera_res_t kRequestedSize{640, 480};
constexpr double kRequestedRate = 30.0;
constexpr unsigned kMaxModes = 128;

bool Check(camera_error_t result, const char* operation)
{
    if (result == CAMERA_EOK)
    {
        return true;
    }
    std::fprintf(stderr, "CAMERA_PROBE %s failed error=%d\n", operation, result);
    return false;
}

const char* FormatName(camera_frametype_t format)
{
    switch (format)
    {
        case CAMERA_FRAMETYPE_NV12:
            return "NV12";
        case CAMERA_FRAMETYPE_NV21:
            return "NV21";
        case CAMERA_FRAMETYPE_RGB8888:
            return "RGB8888";
        case CAMERA_FRAMETYPE_BGR8888:
            return "BGR8888";
        case CAMERA_FRAMETYPE_RGB888:
            return "RGB888";
        case CAMERA_FRAMETYPE_YCBYCR:
            return "YCbYCr";
        case CAMERA_FRAMETYPE_CBYCRY:
            return "CbYCrY";
        case CAMERA_FRAMETYPE_BAYER:
            return "Bayer";
        default:
            return "CameraAPI";
    }
}

struct Rates
{
    std::array<double, kMaxModes> values{};
    unsigned count{};
    bool range{};

    bool Report(camera_handle_t camera, camera_frametype_t format, camera_res_t size)
    {
        const auto result =
            camera_get_specified_vf_framerates(camera, format, size, values.size(), &count, values.data(), &range);
        if (!Check(result, "query rates") || count == 0 || count > values.size() || (range && count != 2))
        {
            return false;
        }
        std::printf("CAMERA_PROBE format=%s(%d) size=%ux%u fps_%s=",
                    FormatName(format),
                    format,
                    size.width,
                    size.height,
                    range ? "max_min" : "discrete");
        for (unsigned index = 0; index < count; ++index)
        {
            std::printf("%s%.3f", index == 0 ? "" : ",", values[index]);
        }
        std::putchar('\n');
        return true;
    }

    bool Supports(double rate) const
    {
        if (range)
        {
            return values[1] <= rate && rate <= values[0];
        }
        return std::any_of(values.begin(), values.begin() + count, [rate](double value) {
            return std::abs(value - rate) < 0.001;
        });
    }
};

bool InRange(unsigned value, unsigned min, unsigned max, unsigned step)
{
    return min <= value && value <= max && (step == 0 || (value - min) % step == 0);
}

bool Enumerate(camera_handle_t camera, bool& requested_supported)
{
    std::array<camera_frametype_t, CAMERA_FRAMETYPE_NUMFRAMETYPES> formats{};
    unsigned count = 0;
    if (!Check(camera_get_supported_vf_frame_types(camera, formats.size(), &count, formats.data()), "query formats") ||
        count == 0 || count > formats.size())
    {
        return false;
    }

    for (unsigned index = 0; index < count; ++index)
    {
        const auto format = formats[index];
        camera_resolution_range_t range{};
        const auto result = camera_get_specified_vf_resolution_range(camera, format, &range);
        if (result == CAMERA_EOK)
        {
            std::printf("CAMERA_PROBE format=%s(%d) width=%u..%u step=%u height=%u..%u step=%u\n",
                        FormatName(format),
                        format,
                        range.width_min,
                        range.width_max,
                        range.width_step_size,
                        range.height_min,
                        range.height_max,
                        range.height_step_size);
            Rates rates;
            if (!rates.Report(camera, format, {range.width_max, range.height_max}))
            {
                return false;
            }
            if (format == CAMERA_FRAMETYPE_NV12 &&
                InRange(kRequestedSize.width, range.width_min, range.width_max, range.width_step_size) &&
                InRange(kRequestedSize.height, range.height_min, range.height_max, range.height_step_size))
            {
                if (!rates.Report(camera, format, kRequestedSize))
                {
                    return false;
                }
                requested_supported = rates.Supports(kRequestedRate);
            }
            continue;
        }
        if (result != CAMERA_EOPNOTSUPP)
        {
            return Check(result, "query resolution range");
        }

        std::array<camera_res_t, kMaxModes> sizes{};
        unsigned size_count = 0;
        if (!Check(camera_get_specified_vf_resolutions(camera, format, sizes.size(), &size_count, sizes.data()),
                   "query resolutions") ||
            size_count == 0 || size_count > sizes.size())
        {
            return false;
        }
        for (unsigned size_index = 0; size_index < size_count; ++size_index)
        {
            const auto size = sizes[size_index];
            Rates rates;
            if (!rates.Report(camera, format, size))
            {
                return false;
            }
            if (format == CAMERA_FRAMETYPE_NV12 && size.width == kRequestedSize.width &&
                size.height == kRequestedSize.height)
            {
                requested_supported = rates.Supports(kRequestedRate);
            }
        }
    }
    return true;
}

struct Capture
{
    std::mutex mutex;
    std::uint64_t received{};
    std::uint64_t invalid{};
    std::uint64_t regressions{};
    std::uint64_t gap_estimate{};
    std::uint64_t metadata_bytes_max{};
    std::int64_t first_us{};
    std::int64_t last_us{};
    camera_frame_nv12_t layout{};
    std::uint32_t width{};
    std::uint32_t height{};
    double rate{};
    bool layout_changed{};
    bool disconnected{};
    std::optional<camera_eventkey_t> drop_key;

    static void Frame(camera_handle_t, camera_buffer_t* buffer, void* context)
    {
        auto& self = *static_cast<Capture*>(context);
        const std::lock_guard<std::mutex> lock(self.mutex);
        if (!buffer || buffer->frametype != CAMERA_FRAMETYPE_NV12 || !buffer->framebuf)
        {
            ++self.invalid;
            return;
        }
        const auto& layout = buffer->framedesc.nv12;
        if (layout.width != self.width || layout.height != self.height || layout.stride < layout.width ||
            layout.uv_stride < layout.width ||
            layout.uv_offset < static_cast<std::int64_t>(layout.stride) * (layout.height - 1) + layout.width)
        {
            ++self.invalid;
            return;
        }
        const auto timestamp = buffer->frametimestamp;
        if (self.received == 0)
        {
            self.first_us = timestamp;
            self.layout = layout;
        }
        else
        {
            self.layout_changed |= layout.stride != self.layout.stride || layout.uv_stride != self.layout.uv_stride ||
                                   layout.uv_offset != self.layout.uv_offset;
            if (timestamp <= self.last_us)
            {
                ++self.regressions;
            }
            else
            {
                const auto intervals = std::llround((timestamp - self.last_us) * self.rate / 1'000'000.0);
                if (intervals > 1)
                {
                    self.gap_estimate += static_cast<std::uint64_t>(intervals - 1);
                }
            }
        }
        self.last_us = timestamp;
        self.metadata_bytes_max = std::max(self.metadata_bytes_max, buffer->framemetasize);
        ++self.received;
        // The API owns the buffer. Retain the descriptor and timestamps only.
    }

    static void Status(camera_handle_t, camera_devstatus_t status, std::uint16_t extra, void* context)
    {
        auto& self = *static_cast<Capture*>(context);
        const std::lock_guard<std::mutex> lock(self.mutex);
        if (status == CAMERA_STATUS_FRAME_DROPPED)
        {
            self.drop_key = extra;
        }
        self.disconnected |= status == CAMERA_STATUS_DISCONNECTED;
    }

    bool Report(std::uint64_t drops) const
    {
        const double fps = received > 1 && last_us > first_us ? (received - 1) * 1'000'000.0 / (last_us - first_us) : 0;
        // Camera API framesize is sizeof(camera_buffer_t). The descriptor
        // provides the minimum span through the final pixel of the UV plane.
        const auto bytes = received ? layout.uv_offset + layout.uv_stride * (height / 2 - 1) + width : 0;
        std::printf(
            "CAMERA_PROBE delivered=%llu actual_fps=%.3f first_us=%lld last_us=%lld reported_drops=%llu "
            "cadence_gap_estimate=%llu invalid=%llu timestamp_regressions=%llu disconnected=%d\n",
            static_cast<unsigned long long>(received),
            fps,
            static_cast<long long>(first_us),
            static_cast<long long>(last_us),
            static_cast<unsigned long long>(drops),
            static_cast<unsigned long long>(gap_estimate),
            static_cast<unsigned long long>(invalid),
            static_cast<unsigned long long>(regressions),
            disconnected);
        std::printf(
            "CAMERA_PROBE y_stride=%u uv_stride=%lld uv_offset=%lld image_span_bytes=%lld "
            "metadata_bytes_max=%llu layout_changed=%d\n",
            layout.stride,
            static_cast<long long>(layout.uv_stride),
            static_cast<long long>(layout.uv_offset),
            static_cast<long long>(bytes),
            static_cast<unsigned long long>(metadata_bytes_max),
            layout_changed);
        return fps > 0 && invalid == 0 && regressions == 0 && !disconnected;
    }
};

bool CaptureFrames(camera_handle_t handle, bool requested, std::chrono::seconds duration, Capture& capture)
{
    if (!Check(camera_set_vf_property(handle, CAMERA_IMGPROP_CREATEWINDOW, 0), "disable viewfinder window"))
    {
        return false;
    }
    if (requested && !Check(camera_set_vf_property(handle,
                                                   CAMERA_IMGPROP_FORMAT,
                                                   CAMERA_FRAMETYPE_NV12,
                                                   CAMERA_IMGPROP_WIDTH,
                                                   kRequestedSize.width,
                                                   CAMERA_IMGPROP_HEIGHT,
                                                   kRequestedSize.height,
                                                   CAMERA_IMGPROP_FRAMERATE,
                                                   kRequestedRate),
                            "request 640x480 NV12 30 fps"))
    {
        return false;
    }
    camera_frametype_t format{};
    if (!Check(camera_get_vf_property(handle,
                                      CAMERA_IMGPROP_FORMAT,
                                      &format,
                                      CAMERA_IMGPROP_WIDTH,
                                      &capture.width,
                                      CAMERA_IMGPROP_HEIGHT,
                                      &capture.height,
                                      CAMERA_IMGPROP_FRAMERATE,
                                      &capture.rate),
               "read selected mode") ||
        format != CAMERA_FRAMETYPE_NV12 || capture.width == 0 || capture.height < 2 || capture.width % 2 != 0 ||
        capture.height % 2 != 0 || !std::isfinite(capture.rate) || capture.rate <= 0 ||
        (requested && (capture.width != kRequestedSize.width || capture.height != kRequestedSize.height ||
                       std::abs(capture.rate - kRequestedRate) > 0.001)))
    {
        std::fprintf(stderr,
                     "CAMERA_PROBE unexpected mode format=%d size=%ux%u fps=%.3f\n",
                     format,
                     capture.width,
                     capture.height,
                     capture.rate);
        return false;
    }
    std::printf("CAMERA_PROBE capture=NV12 size=%ux%u nominal_fps=%.3f\n", capture.width, capture.height, capture.rate);
    if (!Check(camera_start_viewfinder(handle, Capture::Frame, Capture::Status, &capture), "start viewfinder"))
    {
        return false;
    }

    std::uint64_t drops = 0;
    bool stats_ok = true;
    const auto deadline = std::chrono::steady_clock::now() + duration;
    do
    {
        std::this_thread::sleep_for(100ms);
        std::optional<camera_eventkey_t> key;
        {
            const std::lock_guard<std::mutex> lock(capture.mutex);
            key.swap(capture.drop_key);
        }
        if (key)
        {
            std::uint64_t count = 0;
            stats_ok &= Check(camera_get_frame_stats_property(handle, *key, CAMERA_FRAME_STATS_DROPPED_COUNT, &count),
                              "read drop counter");
            drops += count;
        }
    } while (std::chrono::steady_clock::now() < deadline);

    const bool stopped = Check(camera_stop_viewfinder(handle), "stop viewfinder");
    const std::lock_guard<std::mutex> lock(capture.mutex);
    return capture.Report(drops) && stopped && stats_ok;
}

bool Probe(camera_unit_t unit)
{
    // Keep callback state alive through camera_close, including on errors.
    Capture first;
    Capture reopened;
    camera_handle_t handle{};
    constexpr auto access = CAMERA_MODE_RO | CAMERA_MODE_PWRITE;
    if (!Check(camera_open(unit, access, &handle), "open"))
    {
        return false;
    }
    bool requested = false;
    const bool enumerated = Enumerate(handle, requested);
    std::printf("CAMERA_PROBE unit=%d requested_640x480_nv12_30=%s\n",
                unit,
                requested ? "supported" : (enumerated ? "unavailable_using_default" : "query_failed"));
    const bool captured = enumerated && CaptureFrames(handle, requested, 5s, first);
    if (!Check(camera_close(handle), "close") || !Check(camera_open(unit, access, &handle), "reopen"))
    {
        return false;
    }
    std::printf("CAMERA_PROBE unit=%d reopened\n", unit);
    const bool restarted = captured && CaptureFrames(handle, requested, 2s, reopened);
    return Check(camera_close(handle), "close reopened camera") && restarted;
}
}  // namespace

int main()
{
    std::printf("CAMERA_PROBE uid=%u gid=%u\n", static_cast<unsigned>(geteuid()), static_cast<unsigned>(getegid()));
    if (geteuid() == 0)
    {
        std::fputs("CAMERA_PROBE requires unprivileged camera credentials\n", stderr);
        return 1;
    }
    std::array<camera_unit_t, CAMERA_UNIT_NUM_UNITS> units{};
    unsigned count = 0;
    if (!Check(camera_get_supported_cameras(units.size(), &count, units.data()), "enumerate units") || count == 0 ||
        count > units.size())
    {
        std::fputs("CAMERA_PROBE no accessible IMX708 units\n", stderr);
        return 1;
    }

    bool passed = true;
    for (unsigned index = 0; index < count; ++index)
    {
        std::printf("CAMERA_PROBE IMX708 unit=%d\n", units[index]);
        passed &= Probe(units[index]);
    }
    if (passed)
    {
        std::puts("CAMERA_PROBE PASS");
    }
    return passed ? 0 : 1;
}
