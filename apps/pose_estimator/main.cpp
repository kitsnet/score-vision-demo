// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_estimator/estimator.h"
#include "apps/pose_estimator/movenet.h"
#include <charconv>
#include <cstdlib>
#include <optional>
#include <stdexcept>
#include <string_view>

using namespace vision;

namespace
{
unsigned unsigned_setting(const char* name, unsigned fallback)
{
    const auto* setting = std::getenv(name);
    if (!setting)
        return fallback;
    const std::string_view value(setting);
    unsigned result{};
    const auto end = value.data() + value.size();
    const auto parsed = std::from_chars(value.data(), end, result);
    if (parsed.ec != std::errc{} || parsed.ptr != end)
        throw std::invalid_argument(std::string(name) + " must be an unsigned integer");
    return result;
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() {
            std::optional<MoveNet> model;
            if (argc == 3)
            {
                const auto* library = std::getenv("VISION_TFLITE_LIBRARY");
                const auto long_edge = unsigned_setting("VISION_MOVENET_LONG_EDGE", MoveNet::default_long_edge);
                const auto threads = unsigned_setting("VISION_MOVENET_THREADS", MoveNet::default_threads);
                const auto start = now_ns();
                model.emplace(library ? library : "libtensorflowlite_c.so", argv[2], long_edge, threads);
                score::mw::log::LogInfo("INFR")
                    << "MOVENET_LOAD_NS" << getpid() << long_edge << threads << now_ns() - start;
            }
            estimator(model ? &*model : nullptr, "MOVENET_FIRST_NS", "MOVENET_FRAME_NS");
        },
        "[model.tflite]");
}
