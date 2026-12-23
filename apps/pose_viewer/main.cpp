// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/ppm_output.h"
#include "apps/pose_viewer/presentation.h"
#include "apps/pose_viewer/render.h"
#include "apps/pose_viewer/status_hud.h"
#include "apps/pose_viewer/viewer_settings.h"
#ifdef VISION_MULTIMEDIA
#include "apps/pose_viewer/screen_output.h"
#endif
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/error.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <chrono>
#include <cstdlib>
#include <optional>
#include <thread>
#include <vector>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
score::Result<void> viewer(const ViewerSettings& settings)
{
    Subscriber<Camera> camera_service;
    Subscriber<Pose> pose_service;
    Presentation presentation(settings.live_pose_age_ns);
    const auto pose_age_ns = settings.live_pose_age_ns.value_or(0);
    std::vector<uint8_t> rgb;
    rgb.reserve(max_width * max_height * 3);
    std::optional<PpmOutput> ppm;
    if (settings.output)
    {
        ppm.emplace(settings.output);
        if (auto checked = ppm->check(); !checked)
            return checked;
    }
    std::optional<StatusHud> hud;
    if (settings.hud)
        hud.emplace(lifecycle_managed());
    auto* overlay = hud ? &*hud : nullptr;
#ifdef VISION_MULTIMEDIA
    std::optional<ScreenOutput> screen;
    std::vector<uint8_t> ppm_rgb;
    if (settings.screen)
        screen.emplace(pose_age_ns, overlay);
#else
    if (settings.screen)
        return score::MakeUnexpected(AppError::configuration, "Screen requires a multimedia build");
#endif
    const auto receive_frame = [&](const VideoFrame& frame) {
        presentation.add_frame(frame, now_ns());
    };
    const auto receive_pose = [&](const PoseFrame& pose) {
        const auto now = (settings.live_pose_age_ns || overlay) ? now_ns() : 0;
        if (overlay)
            overlay->observe_pose(pose, now);
        presentation.add_pose(pose, now);
    };
    // Initiate discovery before reporting readiness. Missing services can be discovered on later polls.
    camera_service.poll(receive_frame);
    pose_service.poll(receive_pose);
    ApplicationHealth health;
    if (auto ready = health.report_ready("pose_viewer"); !ready)
        return ready;
    while (!stop_requested)
    {
        const auto loop_start = std::chrono::steady_clock::now();
        camera_service.poll(receive_frame);
        pose_service.poll(receive_pose);
        const auto [clear, frame, pose] = presentation.next(now_ns());
        if (clear)
        {
            if (ppm)
                ppm->clear();
#ifdef VISION_MULTIMEDIA
            if (screen)
                screen->clear();
#endif
            score::mw::log::LogInfo("DIAG") << "CAMERA_OFFLINE";
        }
        if (frame)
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
                if (pose && (!settings.live_pose_age_ns || fresh(pose->capture_ns, now_ns(), pose_age_ns)))
                    render_pose(frame->width, frame->height, *pose, *ppm_pixels);
                if (overlay)
                    overlay->draw(frame->width, frame->height, *ppm_pixels);
                if (auto written = ppm->present(frame->width, frame->height, *ppm_pixels); !written)
                    return written;
                if (overlay && !settings.screen)
                    overlay->presented();
            }
            log_frame(pose ? "OVERLAY" : "RAW", frame->id, pose ? pose->estimator_epoch : 0);
        }
#ifdef VISION_MULTIMEDIA
        if (screen)
            screen->report_stats();
        if (!screen || screen->healthy())
#endif
            health.report_progress();
        if (settings.live_pose_age_ns)
            std::this_thread::sleep_until(loop_start + 4ms);
        else
            std::this_thread::sleep_for(12ms);
    }
    return {};
}
}  // namespace

int main(int argc, char** argv)
{
    return run_application(
        argc,
        argv,
        [&]() -> score::Result<void> {
            const auto settings = viewer_settings(argc > 2 ? argv[2] : nullptr,
                                                  std::getenv("VISION_VIEWER_BACKEND"),
                                                  std::getenv("VISION_VIEWER_MODE"),
                                                  std::getenv("VISION_VIEWER_HUD"),
                                                  std::getenv("VISION_VIEWER_MAX_POSE_AGE_MS"));
            if (!settings)
                return score::Unexpected{settings.error()};
            return viewer(*settings);
        },
        "[output.ppm]");
}
