// SPDX-License-Identifier: Apache-2.0
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include "libs/transport/transport.h"
#include <charconv>
#include <chrono>
#include <cstring>
#include <fstream>
#include <memory>
#include <stdexcept>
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

void camera(const char* config, Recording* recording)
{
    Publisher<Camera> camera_service(config);
    const auto producer_epoch = new_epoch();
    uint64_t sequence = 0;
    report_ready("camera_provider");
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
        std::this_thread::sleep_for(33ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&](const char* config) {
            std::unique_ptr<Recording> recording;
            if (argc == 5)
                recording = std::make_unique<Recording>(argv[2], argv[3], argv[4]);
            camera(config, recording.get());
        },
        "[recording.nv12 width height]",
        3);
}
