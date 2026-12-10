// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#ifdef VISION_MULTIMEDIA
#include "apps/camera_provider/imx708.h"
#endif
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include "libs/transport/score_transport.h"
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <memory>
#include <stdexcept>
#include <string_view>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
unsigned dimension(const char* argument, unsigned maximum)
{
    const auto end = argument + std::strlen(argument);
    unsigned value{};
    const auto result = std::from_chars(argument, end, value);
    if (result.ec != std::errc{} || result.ptr != end || value == 0 || value > maximum || value % 2 != 0)
        throw std::runtime_error("NV12 dimensions must be positive, even, and at most 1280 × 720");
    return value;
}

class Recording
{
  public:
    Recording(const char* path, const char* width, const char* height)
        : input_(path, std::ios::binary | std::ios::ate), frame_(std::make_unique<VideoFrame>())
    {
        frame_->width = dimension(width, max_width);
        frame_->height = dimension(height, max_height);
        frame_->y_stride = frame_->uv_stride = frame_->width;
        frame_->uv_offset = frame_->width * frame_->height;
        frame_->size_bytes = frame_->uv_offset * 3 / 2;
        const std::streamoff size = input_.tellg();
        if (size <= 0 || size % frame_->size_bytes != 0)
            throw std::runtime_error("expected a readable recording with whole NV12 frames");
        input_.seekg(0);
    }

    const VideoFrame& next(FrameId id)
    {
        if (input_.peek() == std::char_traits<char>::eof() && input_.eof())
            input_.seekg(0);
        if (!input_.read(reinterpret_cast<char*>(frame_->pixels.data()), frame_->size_bytes))
            throw std::runtime_error("cannot read an NV12 frame from the recording");
        frame_->id = id;
        frame_->capture_ns = now_ns();
        return *frame_;
    }

  private:
    std::ifstream input_;
    std::unique_ptr<VideoFrame> frame_;
};

void camera(Recording* recording)
{
    Publisher<Camera> camera_service;
    const auto producer_epoch = new_epoch();
    uint64_t sequence = 0;
    ApplicationHealth health("camera_provider");
    while (!stop_requested)
    {
        FrameId id{producer_epoch, ++sequence};
        const auto* replay = recording ? &recording->next(id) : nullptr;
        if (camera_service.send([&](auto& frame) {
                if (replay)
                    frame = *replay;
                else
                    fill_synthetic_frame(frame, id);
            }))
            log_frame("FRAME", id);
        else
            log_frame("DROP", id);
        health.report_progress();
        std::this_thread::sleep_for(33ms);
    }
}
#ifdef VISION_MULTIMEDIA
void physical_camera()
{
    Publisher<Camera> camera_service;
    Imx708 capture;
    auto latest = std::make_unique<VideoFrame>();
    const auto producer_epoch = new_epoch();
    uint64_t sequence = 0, published = 0, drops = 0;
    ApplicationHealth health("camera_provider");
    while (!stop_requested)
    {
        if (capture.take(latest))
        {
            latest->id = {producer_epoch, ++sequence};
            if (fresh(latest->capture_ns, now_ns(), 250'000'000) && camera_service.send([&](auto& frame) {
                    frame = *latest;
                }))
            {
                ++published;
                log_frame("FRAME", latest->id);
            }
            else
            {
                ++drops;
                log_frame("DROP", latest->id);
            }
        }
        capture.report_stats(published, drops);
        if (capture.healthy())
            health.report_progress();
        std::this_thread::sleep_for(4ms);
    }
}
#endif
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() {
            if (const auto* backend = std::getenv("VISION_CAMERA_BACKEND"))
            {
#ifdef VISION_MULTIMEDIA
                if (std::string_view(backend) == "imx708" && argc == 2)
                {
                    physical_camera();
                    return;
                }
#else
                (void)backend;
#endif
                throw std::runtime_error("IMX708 requires a multimedia build and no recording arguments");
            }
            std::unique_ptr<Recording> recording;
            if (argc == 5)
                recording = std::make_unique<Recording>(argv[2], argv[3], argv[4]);
            camera(recording.get());
        },
        "[recording.nv12 width height]",
        3);
}
