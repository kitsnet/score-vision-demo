// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "apps/vision_diagnostics/snapshot.h"
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"
#include "score/result/result.h"
#include <chrono>
#include <thread>

namespace
{
using namespace vision;
using namespace std::chrono_literals;

score::Result<void> observe()
{
    auto status = Publisher<PipelineStatus>::offer();
    if (!status)
        return score::Unexpected{status.error()};
    Subscriber<Camera> camera;
    Subscriber<Pose> pose;
    Pipeline pipeline;
    auto receive = [&](const auto& sample) {
        pipeline.observe(sample, now_ns());
    };
    while (!stop_requested)
    {
        camera.poll(receive);
        pose.poll(receive);
        // Both upstream samples have been released. A missed send is superseded on the next poll.
        status->send([&](auto& sample) {
            sample = pipeline.read(now_ns());
        });
        std::this_thread::sleep_for(20ms);
    }
    return {};
}
}  // namespace

int main(int argc, char** argv)
{
    return vision::run_application(argc, argv, observe);
}
