// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/estimator.h"
#include "apps/pose_estimator/hailo_client.h"
#include "libs/application/application.h"
#include "score/mw/log/logging.h"
#include <string_view>

int main(int argc, char** argv)
{
    if (argc != 3 || std::string_view(argv[2]) != "--hailo")
    {
        score::mw::log::LogError("INIT") << "usage: pose_estimator <manifest> --hailo";
        return 2;
    }
    return vision::run_application(
        argc,
        argv,
        []() {
            vision::HailoClient client;
            return vision::estimator(&client, "HAILO_FIRST_NS", "HAILO_FRAME_NS");
        },
        "--hailo");
}
