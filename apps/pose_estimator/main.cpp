// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/movenet.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include "libs/transport/transport.h"
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <iostream>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
void estimator(const char* config, MoveNet* model)
{
    Subscriber<Camera> camera_service(config);
    Publisher<Pose> pose_service(config);
    const auto estimator_epoch = new_epoch();
    auto latest = std::make_unique<VideoFrame>();
    FrameId last_processed{};
    report_ready("pose_estimator");
    while (!stop_requested)
    {
        bool received = false;
        camera_service.poll([&](const auto& frame) {
            if (valid(frame) && fresh(frame.capture_ns, now_ns()))
            {
                *latest = frame;
                received = true;
            }
        });
        if (received && latest->id != last_processed)
        {
            last_processed = latest->id;
            PoseFrame pose{};
            if (model)
            {
                pose.id = latest->id;
                pose.capture_ns = latest->capture_ns;
                pose.estimator_epoch = estimator_epoch;
                pose.start_ns = now_ns();
                model->estimate(*latest, pose);
            }
            else
            {
                pose = make_dummy_pose(*latest, estimator_epoch);
                std::this_thread::sleep_for(65ms);
            }
            pose.end_ns = now_ns();
            if (pose_service.send([&](auto& sample) {
                    sample = pose;
                }))
            {
                log_frame("POSE", pose.id, estimator_epoch);
                if (model)
                    std::cout << "INFERENCE " << pose.id.epoch << ' ' << pose.id.sequence << " people=" << pose.count
                              << " capture_to_pose_ms=" << (pose.end_ns - pose.capture_ns) / 1'000'000.0 << std::endl;
            }
        }
        std::this_thread::sleep_for(10ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&](const char* config) {
            std::optional<MoveNet> model;
            if (argc == 3)
            {
                const auto* library = std::getenv("VISION_TFLITE_LIBRARY");
                auto long_edge = MoveNet::default_long_edge;
                if (const auto* setting = std::getenv("VISION_MOVENET_LONG_EDGE"))
                {
                    const std::string_view value(setting);
                    const auto end = value.data() + value.size();
                    const auto parsed = std::from_chars(value.data(), end, long_edge);
                    if (parsed.ec != std::errc{} || parsed.ptr != end)
                        throw std::invalid_argument("VISION_MOVENET_LONG_EDGE must be an unsigned integer");
                }
                model.emplace(library ? library : "libtensorflowlite_c.so", argv[2], long_edge);
                std::cout << "MOVENET long_edge=" << long_edge << std::endl;
            }
            estimator(config, model ? &*model : nullptr);
        },
        "[model.tflite]");
}
