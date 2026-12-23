// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once
#include "apps/pose_estimator/hailo_ipc.h"
#include "apps/pose_estimator/hailo_stats.h"
#include "libs/application/error.h"
#include "libs/application/frame_time.h"
#include "score/mw/log/logging.h"
#include <sys/dispatch.h>
#include <sys/neutrino.h>
#include <cerrno>
#include <cstddef>

namespace vision
{
class HailoClient
{
  public:
    ~HailoClient()
    {
        if (connection_ >= 0)
            name_close(connection_);
    }
    score::Result<InferenceTiming> estimate(VideoFrame& frame, PoseFrame& pose)
    {
        if (now_ns() < retry_)
            return score::MakeUnexpected(AppError::unavailable);
        if (connection_ < 0)
        {
            connection_ = name_open(hailo::endpoint, _NAME_FLAG_COF_NOEVENT);
            if (connection_ < 0)
                return unavailable(errno, pose.start_ns);
            score::mw::log::LogInfo("INFR") << "HAILO_CONNECTED";
        }
        // One frame in flight. Send only the populated NV12 bytes.
        uint16_t opcode = hailo::infer;
        iov_t parts[2], reply;
        hailo::Result result{};
        SETIOV(&parts[0], &opcode, sizeof(opcode));
        SETIOV(&parts[1], &frame, offsetof(VideoFrame, pixels) + frame.size_bytes);
        SETIOV(&reply, &result, sizeof(result));
        const uint64_t timeout = 750'000'000;
        if (TimerTimeout(CLOCK_MONOTONIC, _NTO_TIMEOUT_SEND | _NTO_TIMEOUT_REPLY, nullptr, &timeout, nullptr) < 0)
            return unavailable(errno, pose.start_ns);
        const auto size = MsgSendv(connection_, parts, 2, &reply, 1);
        if (size < 0)
            return unavailable(errno, pose.start_ns);
        if (size != sizeof(result) || result.pose.id != frame.id || result.pose.count > pose.people.size() ||
            !result.timing.finished_ns)
            return unavailable(EPROTO, pose.start_ns);
        if (retry_)
        {
            score::mw::log::LogInfo("INFR") << "HAILO_RESUMED";
            retry_ = 0;
            log_after_ = 0;
        }
        pose.count = result.pose.count;
        pose.people = result.pose.people;
        if (const auto report = stats_.completed(now_ns(), pose.count))
        {
            const auto invoke_us = (result.timing.inferred_ns - result.timing.preprocessed_ns) / 1000;
            score::mw::log::LogInfo("INFR") << "HAILO_STATS frames people elapsed_ms invoke_us" << report->frames
                                            << report->people << report->elapsed_ms << invoke_us;
        }
        return result.timing;
    }

  private:
    score::Unexpected unavailable(int error, uint64_t started)
    {
        const auto now = now_ns();
        if (now >= log_after_)
        {
            score::mw::log::LogWarn("INFR") << "HAILO_UNAVAILABLE" << error << "elapsed_us" << (now - started) / 1000;
            log_after_ = now + 5'000'000'000;
        }
        // A timeout leaves the connection usable. Avoid reopening a stalled
        // endpoint and queuing disconnect pulses for each retry.
        if (connection_ >= 0 && error != ETIMEDOUT)
        {
            name_close(connection_);
            connection_ = -1;
        }
        retry_ = now + 250'000'000;
        return score::MakeUnexpected(AppError::unavailable);
    }
    hailo::Stats stats_{now_ns()};
    int connection_{-1};
    uint64_t retry_{}, log_after_{};
};
}  // namespace vision
