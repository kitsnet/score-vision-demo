// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/movenet.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <memory>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
// Development fault injection. Only the owner of the managed working directory
// can create this process-instance marker. The processing thread stops before inference.
void stall_if_requested(const std::string& marker, FrameId frame)
{
    if (marker.empty() || access(marker.c_str(), F_OK) != 0)
        return;

    score::mw::log::LogWarn("DIAG") << "ESTIMATOR_STALL" << getpid() << frame.epoch << frame.sequence << now_ns();
    while (!stop_requested)
        std::this_thread::sleep_for(25ms);
}

void estimator(MoveNet* model)
{
    Subscriber<Camera> camera_service;
    Publisher<Pose> pose_service;
    const auto estimator_epoch = new_epoch();
    auto latest = std::make_unique<VideoFrame>();
    FrameId last_processed{};
    const auto stall_marker = lifecycle_managed() ? ".fault-stall-estimator." + std::to_string(getpid()) + '.' +
                                                        std::to_string(estimator_epoch)
                                                  : std::string{};
    ApplicationHealth health("pose_estimator");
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
            stall_if_requested(stall_marker, latest->id);
            if (stop_requested)
                break;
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
                    score::mw::log::LogDebug("INFR")
                        << "INFERENCE" << pose.id.epoch << pose.id.sequence << "people=" << pose.count
                        << "capture_to_pose_ms=" << (pose.end_ns - pose.capture_ns) / 1'000'000.0;
            }
        }
        health.report_progress();
        std::this_thread::sleep_for(10ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() {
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
                score::mw::log::LogInfo("INFR") << "MOVENET long_edge=" << long_edge;
            }
            estimator(model ? &*model : nullptr);
        },
        "[model.tflite]");
}
