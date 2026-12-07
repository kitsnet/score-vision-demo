// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/matcher.h"
#include "apps/pose_viewer/ppm_output.h"
#include "apps/pose_viewer/render.h"
#ifdef VISION_MULTIMEDIA
#include "apps/pose_viewer/screen_output.h"
#endif
#include "interfaces/types.h"
#include "libs/application/application.h"
#include "libs/application/frame_time.h"
#include "libs/transport/score_transport.h"
#include "score/mw/log/logging.h"
#include <array>
#include <chrono>
#include <cstdlib>
#include <optional>
#include <stdexcept>
#include <string_view>
#include <thread>
#include <vector>

using namespace vision;
using namespace std::chrono_literals;

namespace
{
void viewer(const char* output, bool screen_enabled, bool live_fallback)
{
    Subscriber<Camera> camera_service;
    Subscriber<Pose> pose_service;
    Matcher matcher;
    std::vector<uint8_t> rgb;
    rgb.reserve(max_width * max_height * 3);
    std::optional<PpmOutput> ppm;
    if (output)
        ppm.emplace(output);
#ifdef VISION_MULTIMEDIA
    std::optional<ScreenOutput> screen;
    if (screen_enabled)
        screen.emplace();
#else
    if (screen_enabled)
        throw std::runtime_error("Screen requires a multimedia build");
#endif
    const auto receive_frame = [&](const VideoFrame& frame) {
        if (fresh(frame.capture_ns, now_ns()))
            matcher.add_frame(frame);
    };
    FrameId last_rendered{};
    std::array<uint64_t, 3> history{};
    uint64_t past_playhead = 0;
    auto history_report = now_ns() + 5'000'000'000;
    const auto receive_pose = [&](const PoseFrame& pose) {
        if (live_fallback)
        {
            ++history[static_cast<std::size_t>(matcher.retention(pose.id))];
            if (pose.count && pose.id.epoch == last_rendered.epoch && pose.id.sequence <= last_rendered.sequence)
                ++past_playhead;
        }
        matcher.add_pose(pose);
    };
    // Initiate discovery before reporting readiness. Missing services can be discovered on later polls.
    camera_service.poll(receive_frame);
    pose_service.poll(receive_pose);
    ApplicationHealth health("pose_viewer");
    uint64_t last_estimator_epoch = 0;
    uint64_t overlay_until = 0;
    bool offline = false;
    while (!stop_requested)
    {
        camera_service.poll(receive_frame);
        pose_service.poll(receive_pose);
        const auto now = now_ns();
        if (live_fallback && now >= history_report)
        {
            score::mw::log::LogInfo("DIAG") << "VIEW_HISTORY retained evicted unavailable past_playhead" << history[0]
                                            << history[1] << history[2] << past_playhead;
            history = {};
            past_playhead = 0;
            history_report = now + 5'000'000'000;
        }
        auto latest = matcher.latest();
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
            matcher.clear();
            last_rendered = {};
            last_estimator_epoch = 0;
            overlay_until = 0;
        }
        else
        {
            offline = false;
            const bool holding_overlay = latest->id.epoch == last_rendered.epoch && now < overlay_until;
            auto [frame, pose] =
                live_fallback ? matcher.playback(now, last_rendered, holding_overlay) : matcher.match(now);
            if (!frame && !live_fallback)
                frame = latest;
            const auto estimator_epoch = pose ? pose->estimator_epoch : 0;
            if (frame && (frame->id != last_rendered || estimator_epoch != last_estimator_epoch))
            {
                render(*frame, pose, rgb);
                if (ppm)
                    ppm->present(frame->width, frame->height, rgb);
#ifdef VISION_MULTIMEDIA
                if (screen)
                    screen->submit(*frame, estimator_epoch, rgb);
#endif
                log_frame(pose ? "OVERLAY" : "RAW", frame->id, estimator_epoch);
                last_rendered = frame->id;
                last_estimator_epoch = estimator_epoch;
                overlay_until = live_fallback && pose ? now + Matcher::overlay_hold_ns : 0;
            }
        }
#ifdef VISION_MULTIMEDIA
        if (screen)
            screen->report_stats();
        if (!screen || screen->healthy())
#endif
            health.report_progress();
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
            const auto* fallback = std::getenv("VISION_VIEWER_LIVE_FALLBACK");
            const bool live_fallback = fallback && std::string_view(fallback) == "1";
            viewer(argc > 2 ? argv[2] : (screen_enabled ? nullptr : "latest.ppm"), screen_enabled, live_fallback);
        },
        "[output.ppm]");
}
