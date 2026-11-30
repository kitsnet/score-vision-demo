// SPDX-License-Identifier: Apache-2.0
#include "application.h"
#include "synthetic_scene.h"
#include <chrono>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
void estimator(const char* config)
{
    Subscriber<Camera> camera_service(config);
    Publisher<Pose> pose_service(config);
    const auto estimator_epoch = new_epoch();
    auto latest = std::make_unique<VideoFrame>();
    FrameId last_processed{};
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
            auto pose = make_dummy_pose(*latest, estimator_epoch);
            std::this_thread::sleep_for(65ms);
            pose.end_ns = now_ns();
            if (pose_service.send([&](auto& sample) {
                    sample = pose;
                }))
                log_frame("POSE", pose.id, estimator_epoch);
        }
        std::this_thread::sleep_for(10ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(argc, argv, estimator);
}
