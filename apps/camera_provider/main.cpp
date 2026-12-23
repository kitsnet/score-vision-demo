// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#ifdef VISION_MULTIMEDIA
#include "apps/camera_provider/imx708.h"
#endif
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/epoch.h"
#include "libs/application/error.h"
#include "libs/application/frame_time.h"
#include "libs/application/parse_unsigned.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include "libs/transport/score_transport.h"
#include <chrono>
#include <cstdlib>
#include <fstream>
#include <memory>
#include <string_view>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
class Recording
{
  public:
    static score::Result<Recording> open(const char* path, const char* width, const char* height)
    {
        const auto w = parse_unsigned(width);
        const auto h = parse_unsigned(height);
        if (!w || !h || !*w || !*h || *w > max_width || *h > max_height || *w % 2 || *h % 2)
            return score::MakeUnexpected(AppError::configuration,
                                         "NV12 dimensions must be positive, even, and at most 1280 × 720");
        Recording recording(path, *w, *h);
        const std::streamoff size = recording.input_.tellg();
        if (size <= 0 || size % recording.frame_->size_bytes != 0 || !recording.input_.seekg(0))
            return score::MakeUnexpected(AppError::io, "expected a readable recording with whole NV12 frames");
        return recording;
    }

    score::Result<const VideoFrame*> next(FrameId id)
    {
        if (input_.peek() == std::char_traits<char>::eof() && input_.eof())
            input_.seekg(0);
        if (!input_.read(reinterpret_cast<char*>(frame_->pixels.data()), frame_->size_bytes))
            return score::MakeUnexpected(AppError::io, "cannot read an NV12 frame from the recording");
        frame_->id = id;
        frame_->capture_ns = now_ns();
        return frame_.get();
    }

  private:
    Recording(const char* path, unsigned width, unsigned height)
        : input_(path, std::ios::binary | std::ios::ate), frame_(std::make_unique<VideoFrame>())
    {
        frame_->width = width;
        frame_->height = height;
        frame_->y_stride = frame_->uv_stride = width;
        frame_->uv_offset = width * height;
        frame_->size_bytes = frame_->uv_offset * 3 / 2;
    }
    std::ifstream input_;
    std::unique_ptr<VideoFrame> frame_;
};

score::Result<void> camera(Recording* recording)
{
    auto camera_service = Publisher<Camera>::offer();
    if (!camera_service)
        return score::Unexpected{camera_service.error()};
    const auto epoch = new_epoch();
    if (!epoch)
        return score::Unexpected{epoch.error()};
    const auto producer_epoch = *epoch;
    uint64_t sequence = 0;
    ApplicationHealth health;
    if (auto ready = health.report_ready("camera_provider"); !ready)
        return ready;
    while (!stop_requested)
    {
        FrameId id{producer_epoch, ++sequence};
        const VideoFrame* replay = nullptr;
        if (recording)
        {
            const auto next = recording->next(id);
            if (!next)
                return score::Unexpected{next.error()};
            replay = *next;
        }
        if (camera_service->send([&](auto& frame) {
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
    return {};
}
#ifdef VISION_MULTIMEDIA
score::Result<void> physical_camera()
{
    auto camera_service = Publisher<Camera>::offer();
    if (!camera_service)
        return score::Unexpected{camera_service.error()};
    Imx708 capture;
    auto latest = std::make_unique<VideoFrame>();
    const auto epoch = new_epoch();
    if (!epoch)
        return score::Unexpected{epoch.error()};
    const auto producer_epoch = *epoch;
    uint64_t sequence = 0, published = 0, drops = 0;
    ApplicationHealth health;
    if (auto ready = health.report_ready("camera_provider"); !ready)
        return ready;
    while (!stop_requested)
    {
        if (capture.take(latest))
        {
            latest->id = {producer_epoch, ++sequence};
            if (fresh(latest->capture_ns, now_ns(), 250'000'000) && camera_service->send([&](auto& frame) {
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
    return {};
}
#endif
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() -> score::Result<void> {
            if (const auto* backend = std::getenv("VISION_CAMERA_BACKEND"))
            {
#ifdef VISION_MULTIMEDIA
                if (std::string_view(backend) == "imx708" && argc == 2)
                    return physical_camera();
#else
                (void)backend;
#endif
                return score::MakeUnexpected(AppError::configuration,
                                             "IMX708 requires a multimedia build and no recording arguments");
            }
            if (argc != 5)
                return camera(nullptr);
            auto recording = Recording::open(argv[2], argv[3], argv[4]);
            if (!recording)
                return score::Unexpected{recording.error()};
            return camera(&*recording);
        },
        "[recording.nv12 width height]",
        3);
}
