// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/live_presentation.h"
#include "apps/pose_viewer/matcher.h"
#include "apps/pose_viewer/ppm_output.h"
#include "apps/pose_viewer/render.h"
#include "apps/pose_viewer/status_hud.h"
#ifdef VISION_MULTIMEDIA
#include "apps/pose_viewer/screen_output.h"
#endif
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <charconv>
#include <chrono>
#include <cstdlib>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <thread>
#include <utility>
#include <vector>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
uint64_t live_pose_age()
{
    const auto* setting = std::getenv("VISION_VIEWER_MAX_POSE_AGE_MS");
    if (!setting)
        return LivePresentation::default_pose_age_ns;
    const std::string_view value(setting);
    const auto end = value.data() + value.size();
    unsigned age_ms{};
    const auto parsed = std::from_chars(value.data(), end, age_ms);
    if (parsed.ec != std::errc{} || parsed.ptr != end || age_ms == 0)
        throw std::runtime_error("VISION_VIEWER_MAX_POSE_AGE_MS must be a positive integer");
    return uint64_t(age_ms) * 1'000'000;
}

void viewer(const char* output, bool screen_enabled, bool live, bool hud_enabled)
{
    Subscriber<Camera> camera_service;
    Subscriber<Pose> pose_service;
    Matcher matcher;
    const auto pose_age_ns = live ? live_pose_age() : 0;
    std::optional<LivePresentation> presentation;
    if (live)
        presentation.emplace(pose_age_ns);
    std::vector<uint8_t> rgb;
    rgb.reserve(max_width * max_height * 3);
    std::optional<PpmOutput> ppm;
    if (output)
        ppm.emplace(output);
    std::optional<StatusHud> hud;
    if (hud_enabled)
        hud.emplace(lifecycle_managed());
    auto* overlay = hud ? &*hud : nullptr;
#ifdef VISION_MULTIMEDIA
    std::optional<ScreenOutput> screen;
    std::vector<uint8_t> ppm_rgb;
    if (screen_enabled)
        screen.emplace(pose_age_ns, overlay);
#else
    if (screen_enabled)
        throw std::runtime_error("Screen requires a multimedia build");
#endif
    const auto receive_frame = [&](const VideoFrame& frame) {
        const auto now = now_ns();
        if (presentation)
            presentation->add_frame(frame, now);
        else if (fresh(frame.capture_ns, now))
            matcher.add_frame(frame);
    };
    FrameId last_rendered{};
    const auto receive_pose = [&](const PoseFrame& pose) {
        const auto now = (presentation || overlay) ? now_ns() : 0;
        if (overlay)
            overlay->observe_pose(pose, now);
        if (presentation)
            presentation->add_pose(pose, now);
        else
            matcher.add_pose(pose);
    };
    // Initiate discovery before reporting readiness. Missing services can be discovered on later polls.
    camera_service.poll(receive_frame);
    pose_service.poll(receive_pose);
    ApplicationHealth health("pose_viewer");
    uint64_t last_estimator_epoch = 0;
    bool offline = false;
    while (!stop_requested)
    {
        const auto loop_start = std::chrono::steady_clock::now();
        camera_service.poll(receive_frame);
        pose_service.poll(receive_pose);
        const auto now = now_ns();
        const auto* latest = presentation ? presentation->latest(now) : matcher.latest();
        if (!latest || !fresh(latest->capture_ns, now))
        {
            if (!offline)
            {
                if (ppm)
                    ppm->clear();
#ifdef VISION_MULTIMEDIA
                if (screen)
                    screen->clear();
#endif
                score::mw::log::LogInfo("DIAG") << "CAMERA_OFFLINE";
                offline = true;
            }
            if (presentation)
                presentation->clear();
            else
                matcher.clear();
            last_rendered = {};
            last_estimator_epoch = 0;
        }
        else
        {
            offline = false;
            auto [frame, pose] =
                presentation ? std::make_pair(presentation->next(now, last_rendered), presentation->overlay(now))
                             : matcher.match(now);
            if (!frame && !presentation)
                frame = latest;
            const auto estimator_epoch = pose ? pose->estimator_epoch : 0;
            if (frame && (frame->id != last_rendered || estimator_epoch != last_estimator_epoch))
            {
                render_video(*frame, rgb);
                auto* ppm_pixels = &rgb;
#ifdef VISION_MULTIMEDIA
                if (screen)
                {
                    if (ppm)
                    {
                        ppm_rgb = rgb;
                        ppm_pixels = &ppm_rgb;
                    }
                    screen->submit(*frame, pose, rgb);
                }
#endif
                if (ppm)
                {
                    if (pose && (!presentation || fresh(pose->capture_ns, now_ns(), pose_age_ns)))
                        render_pose(frame->width, frame->height, *pose, *ppm_pixels);
                    if (overlay)
                        overlay->draw(frame->width, frame->height, *ppm_pixels);
                    ppm->present(frame->width, frame->height, *ppm_pixels);
                    if (overlay && !screen_enabled)
                        overlay->presented();
                }
                log_frame(pose ? "OVERLAY" : "RAW", frame->id, estimator_epoch);
                last_rendered = frame->id;
                last_estimator_epoch = estimator_epoch;
            }
        }
#ifdef VISION_MULTIMEDIA
        if (screen)
            screen->report_stats();
        if (!screen || screen->healthy())
#endif
            health.report_progress();
        if (live)
            std::this_thread::sleep_until(loop_start + 4ms);
        else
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
            const auto* backend = std::getenv("VISION_VIEWER_BACKEND");
            const bool screen_enabled = backend && std::string_view(backend) == "screen";
            if (backend && !screen_enabled)
                throw std::runtime_error("VISION_VIEWER_BACKEND must be screen when set");
            const auto* mode = std::getenv("VISION_VIEWER_MODE");
            const std::string_view selection = mode ? mode : (screen_enabled ? "live" : "exact");
            if (selection != "live" && selection != "exact")
                throw std::runtime_error("VISION_VIEWER_MODE must be live or exact");
            const auto* hud = std::getenv("VISION_VIEWER_HUD");
            const bool hud_enabled = hud && std::string_view(hud) == "1";
            if (hud && !hud_enabled && std::string_view(hud) != "0")
                throw std::runtime_error("VISION_VIEWER_HUD must be 0 or 1");
            viewer(argc > 2 ? argv[2] : (screen_enabled ? nullptr : "latest.ppm"),
                   screen_enabled,
                   selection == "live",
                   hud_enabled);
        },
        "[output.ppm]");
}
