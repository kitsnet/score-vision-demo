// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/matcher.h"
#include "apps/pose_viewer/render.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <chrono>
#include <filesystem>
#include <fstream>
#include <stdexcept>
#include <thread>
#include <vector>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
void viewer(const char* output)
{
    Subscriber<Camera> camera_service;
    Subscriber<Pose> pose_service;
    Matcher matcher;
    std::vector<uint8_t> rgb;
    rgb.reserve(max_width * max_height * 3);
    const std::filesystem::path output_path(output);
    auto temporary = output_path;
    temporary += ".tmp";
    {
        std::ofstream probe(temporary, std::ios::binary | std::ios::trunc);
        if (!probe)
            throw std::runtime_error("cannot open viewer output: " + temporary.string());
    }
    std::filesystem::remove(temporary);
    const auto receive_frame = [&](const VideoFrame& frame) {
        if (fresh(frame.capture_ns, now_ns()))
            matcher.add_frame(frame);
    };
    const auto receive_pose = [&](const PoseFrame& pose) {
        matcher.add_pose(pose);
    };
    // Initiate discovery before reporting readiness. Missing services can be discovered on later polls.
    camera_service.poll(receive_frame);
    pose_service.poll(receive_pose);
    ApplicationHealth health("pose_viewer");
    FrameId last_rendered{};
    uint64_t last_estimator_epoch = 0;
    bool offline = false;
    while (!stop_requested)
    {
        camera_service.poll(receive_frame);
        pose_service.poll(receive_pose);
        const auto now = now_ns();
        auto latest = matcher.latest();
        if (!latest || !fresh(latest->capture_ns, now))
        {
            if (!offline)
            {
                std::error_code ec;
                std::filesystem::remove(output_path, ec);
                score::mw::log::LogInfo("DIAG") << "CAMERA_OFFLINE";
                offline = true;
            }
            matcher.clear();
            last_rendered = {};
            last_estimator_epoch = 0;
        }
        else
        {
            offline = false;
            auto [frame, pose] = matcher.match(now);
            if (!frame)
                frame = latest;
            auto estimator_epoch = pose ? pose->estimator_epoch : 0;
            if (frame->id != last_rendered || estimator_epoch != last_estimator_epoch)
            {
                render(*frame, pose, output_path, rgb);
                log_frame(pose ? "OVERLAY" : "RAW", frame->id, estimator_epoch);
                last_rendered = frame->id;
                last_estimator_epoch = estimator_epoch;
            }
        }
        health.report_progress();
        std::this_thread::sleep_for(12ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() {
            viewer(argc > 2 ? argv[2] : "latest.ppm");
        },
        "[output.ppm]");
}
