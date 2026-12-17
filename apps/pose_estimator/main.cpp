// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/movenet.h"
#ifdef VISION_HAILO_CLIENT
#include "apps/pose_estimator/hailo_client.h"
#endif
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
unsigned unsigned_setting(const char* name, unsigned fallback)
{
    const auto* setting = std::getenv(name);
    if (!setting)
        return fallback;
    const std::string_view value(setting);
    unsigned result{};
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, result);
    if (parsed.ec != std::errc{} || parsed.ptr != end)
        throw std::invalid_argument(std::string(name) + " must be an unsigned integer");
    return result;
}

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

template <class Model, size_t N, size_t M>
void estimator(Model* model, const char (&first_label)[N], const char (&frame_label)[M])
{
    Subscriber<Camera> camera_service;
    Publisher<Pose> pose_service;
    const auto estimator_epoch = new_epoch();
    auto latest = std::make_unique<VideoFrame>();
    FrameId last_processed{};
    bool first_inference = true;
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
            InferenceTiming timing{};
            if (model)
            {
                pose.id = latest->id;
                pose.capture_ns = latest->capture_ns;
                pose.estimator_epoch = estimator_epoch;
                pose.start_ns = now_ns();
                timing = model->estimate(*latest, pose);
                if (!timing.finished_ns)
                {
                    health.report_progress();
                    std::this_thread::sleep_for(10ms);
                    continue;
                }
                pose.end_ns = timing.finished_ns;
            }
            else
            {
                pose = make_dummy_pose(*latest, estimator_epoch);
                std::this_thread::sleep_for(65ms);
                pose.end_ns = now_ns();
            }
            const bool published = pose_service.send([&](auto& sample) {
                sample = pose;
            });
            const auto published_ns = model && published ? now_ns() : 0;
            if (published)
                log_frame("POSE", pose.id, estimator_epoch);
            if (model)
            {
                const auto preprocess = timing.preprocessed_ns - pose.start_ns;
                const auto invoke = timing.inferred_ns - timing.preprocessed_ns;
                const auto postprocess = timing.finished_ns - timing.inferred_ns;
                if (first_inference)
                {
                    score::mw::log::LogInfo("INFR")
                        << first_label << estimator_epoch << preprocess << invoke << postprocess;
                    first_inference = false;
                }
                score::mw::log::LogDebug("INFR")
                    << frame_label << estimator_epoch << pose.id.epoch << pose.id.sequence << pose.count
                    << pose.capture_ns << pose.start_ns << preprocess << invoke << postprocess << published_ns;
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
#ifdef VISION_HAILO_CLIENT
            if (argc == 3 && std::string_view(argv[2]) == "--hailo")
            {
                HailoClient client;
                estimator(&client, "HAILO_FIRST_NS", "HAILO_FRAME_NS");
                return;
            }
#endif
            std::optional<MoveNet> model;
            if (argc == 3)
            {
                const auto* library = std::getenv("VISION_TFLITE_LIBRARY");
                const auto long_edge = unsigned_setting("VISION_MOVENET_LONG_EDGE", MoveNet::default_long_edge);
                const auto threads = unsigned_setting("VISION_MOVENET_THREADS", MoveNet::default_threads);
                const auto start = now_ns();
                model.emplace(library ? library : "libtensorflowlite_c.so", argv[2], long_edge, threads);
                score::mw::log::LogInfo("INFR")
                    << "MOVENET_LOAD_NS" << getpid() << long_edge << threads << now_ns() - start;
            }
            estimator(model ? &*model : nullptr, "MOVENET_FIRST_NS", "MOVENET_FRAME_NS");
        },
        "[model.tflite]");
}
