// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0

#include "apps/sovd_gateway/reading.h"
#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"

namespace vision
{
struct PipelineClient
{
    Subscriber<PipelineStatus> status;
    PipelineSnapshot latest;
};

extern "C" PipelineClient* pipeline_open(const char* manifest) noexcept
{
    init_transport(manifest);
    return new PipelineClient{};
}

extern "C" Snapshot pipeline_poll(PipelineClient* client) noexcept
{
    client->status.poll([&](const PipelineSnapshot& sample) {
        client->latest = sample;
    });
    return reading(client->latest, now_ns());
}

extern "C" void pipeline_close(PipelineClient* client) noexcept
{
    delete client;
}
}  // namespace vision
