// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/estimator.h"
#include "apps/pose_estimator/movenet.h"
#include "libs/application/error.h"
#include "libs/application/parse_unsigned.h"
#include <cstdlib>
#include <optional>

using namespace vision;

namespace
{
std::optional<unsigned> unsigned_setting(const char* name, unsigned fallback)
{
    const auto* setting = std::getenv(name);
    return setting ? parse_unsigned(setting) : std::optional<unsigned>{fallback};
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() -> score::Result<void> {
            if (argc != 3)
                return estimator<MoveNet>(nullptr, "MOVENET_FIRST_NS", "MOVENET_FRAME_NS");
            const auto* library = std::getenv("VISION_TFLITE_LIBRARY");
            const auto long_edge = unsigned_setting("VISION_MOVENET_LONG_EDGE", MoveNet::default_long_edge);
            if (!long_edge)
                return score::MakeUnexpected(AppError::configuration,
                                             "VISION_MOVENET_LONG_EDGE must be an unsigned integer");
            const auto threads = unsigned_setting("VISION_MOVENET_THREADS", MoveNet::default_threads);
            if (!threads)
                return score::MakeUnexpected(AppError::configuration,
                                             "VISION_MOVENET_THREADS must be an unsigned integer");
            const auto start = now_ns();
            auto model = MoveNet::load(library ? library : "libtensorflowlite_c.so", argv[2], *long_edge, *threads);
            if (!model)
                return score::Unexpected{model.error()};
            score::mw::log::LogInfo("INFR")
                << "MOVENET_LOAD_NS" << getpid() << *long_edge << *threads << now_ns() - start;
            return estimator(&*model, "MOVENET_FIRST_NS", "MOVENET_FRAME_NS");
        },
        "[model.tflite]");
}
