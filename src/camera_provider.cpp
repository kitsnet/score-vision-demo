// SPDX-License-Identifier: Apache-2.0
#include "application.h"
#include "synthetic_scene.h"
#include <chrono>
#include <thread>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
void camera(const char* config)
{
    Publisher<Camera> camera_service(config);
    const auto producer_epoch = new_epoch();
    uint64_t sequence = 0;
    while (!stop_requested)
    {
        FrameId id{producer_epoch, ++sequence};
        if (camera_service.send([&](auto& frame) {
                fill_synthetic_frame(frame, id);
            }))
            log_frame("FRAME", id);
        else
            log_frame("DROP", id);
        std::this_thread::sleep_for(33ms);
    }
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(argc, argv, camera);
}
