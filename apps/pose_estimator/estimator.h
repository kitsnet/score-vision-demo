// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "apps/pose_estimator/inference_timing.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/epoch.h"
#include "libs/application/error.h"
#include "libs/application/frame_time.h"
#include "libs/synthetic_scene/synthetic_scene.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <unistd.h>
#include <chrono>
#include <memory>
#include <string>
#include <thread>

namespace vision
{
// Development fault injection. Only the owner of the managed working directory
// can create this process-instance marker. The processing thread stops before inference.
inline void stall_if_requested(const std::string& marker, FrameId frame)
{
    using namespace std::chrono_literals;
    if (marker.empty() || access(marker.c_str(), F_OK) != 0)
        return;

    score::mw::log::LogWarn("DIAG") << "ESTIMATOR_STALL" << getpid() << frame.epoch << frame.sequence << now_ns();
    while (!stop_requested)
        std::this_thread::sleep_for(25ms);
}

template <class Model, size_t N, size_t M>
score::Result<void> estimator(Model* model, const char (&first_label)[N], const char (&frame_label)[M])
{
    using namespace std::chrono_literals;
    Subscriber<Camera> camera_service;
    auto pose_service = Publisher<Pose>::offer();
    if (!pose_service)
        return score::Unexpected{pose_service.error()};
    const auto epoch = new_epoch();
    if (!epoch)
        return score::Unexpected{epoch.error()};
    const auto estimator_epoch = *epoch;
    auto latest = std::make_unique<VideoFrame>();
    FrameId last_processed{};
    bool first_inference = true;
    const auto stall_marker = lifecycle_managed() ? ".fault-stall-estimator." + std::to_string(getpid()) + '.' +
                                                        std::to_string(estimator_epoch)
                                                  : std::string{};
    ApplicationHealth health;
    if (auto ready = health.report_ready("pose_estimator"); !ready)
        return ready;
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
                const auto result = model->estimate(*latest, pose);
                if (!result)
                {
                    if (result.error() != AppError::unavailable)
                        return score::Unexpected{result.error()};
                    health.report_progress();
                    std::this_thread::sleep_for(10ms);
                    continue;
                }
                timing = *result;
                pose.end_ns = timing.finished_ns;
            }
            else
            {
                pose = make_dummy_pose(*latest, estimator_epoch);
                std::this_thread::sleep_for(65ms);
                pose.end_ns = now_ns();
            }
            const bool published = pose_service->send([&](auto& sample) {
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
    return {};
}
}  // namespace vision
