// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "apps/vision_diagnostics/snapshot.h"
#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"

namespace vision
{
struct Observer
{
    Subscriber<Camera> camera;
    Subscriber<Pose> pose;
    Pipeline pipeline;
};

extern "C" Observer* vision_open(const char* manifest) noexcept
{
    init_transport(manifest);
    return new Observer{};
}

extern "C" Snapshot vision_poll(Observer* observer) noexcept
{
    auto receive = [&](const auto& sample) {
        observer->pipeline.observe(sample, now_ns());
    };
    observer->camera.poll(receive);
    observer->pose.poll(receive);
    return observer->pipeline.read(now_ns());
}

extern "C" void vision_close(Observer* observer) noexcept
{
    delete observer;
}
}  // namespace vision
