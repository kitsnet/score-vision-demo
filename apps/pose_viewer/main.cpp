// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/matcher.h"
#include "apps/pose_viewer/render.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/transport/transport.h"
#include <chrono>
#include <filesystem>
#include <iostream>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
void viewer(const char* config, const char* output)
{
    Subscriber<Camera> camera_service(config);
    Subscriber<Pose> pose_service(config);
    Matcher matcher;
    FrameId last_rendered{};
    uint64_t last_estimator_epoch = 0;
    bool offline = false;
    while (!stop_requested)
    {
        camera_service.poll([&](const auto& frame) {
            if (fresh(frame.capture_ns, now_ns()))
                matcher.add_frame(frame);
        });
        pose_service.poll([&](const auto& pose) {
            matcher.add_pose(pose);
        });
        const auto now = now_ns();
        auto latest = matcher.latest();
        if (!latest || !fresh(latest->capture_ns, now))
        {
            if (!offline)
            {
                std::error_code ec;
                std::filesystem::remove(output, ec);
                std::cout << "CAMERA_OFFLINE" << std::endl;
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
                render(*frame, pose, output);
                log_frame(pose ? "OVERLAY" : "RAW", frame->id, estimator_epoch);
                last_rendered = frame->id;
                last_estimator_epoch = estimator_epoch;
            }
        }
        std::this_thread::sleep_for(12ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&](const char* config) {
            viewer(config, argc > 2 ? argv[2] : "latest.ppm");
        },
        "[output.ppm]");
}
