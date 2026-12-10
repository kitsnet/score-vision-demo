// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#pragma once

#include "interfaces/types.h"
#include "libs/application/frame_time.h"
#include <array>
#include <cstdio>

namespace vision
{
enum class PoseAvailability
{
    unavailable,
    starting,
    no_results,
    no_people,
    detected,
};

struct HudRates
{
    double video{}, pose{};
};

inline bool is_pose_result(const PoseFrame& pose, uint64_t now)
{
    return pose.id.epoch && pose.id.sequence && pose.estimator_epoch && pose.count <= pose.people.size() &&
           pose.capture_ns && pose.capture_ns <= pose.start_ns && pose.start_ns <= pose.end_ns && pose.end_ns <= now;
}

class HudModel
{
  public:
    explicit HudModel(bool managed) : managed_(managed) {}

    void update_status(const VisionStatus& sample)
    {
        if (sample.published_ns <= status_.published_ns)
            return;
        status_ = sample;
        if (status_.last_reason != RecoveryReason::none)
            history_ = status_;
    }

    HudRates measure(uint64_t now, uint64_t video_posts, uint64_t pose_results)
    {
        if (!sampled_at_)
        {
            sampled_at_ = now;
            previous_video_ = video_posts;
            previous_pose_ = pose_results;
        }
        else if (now - sampled_at_ >= 1'000'000'000)
        {
            const double seconds = (now - sampled_at_) / 1e9;
            rates_ = {(video_posts - previous_video_) / seconds, (pose_results - previous_pose_) / seconds};
            sampled_at_ = now;
            previous_video_ = video_posts;
            previous_pose_ = pose_results;
        }
        return rates_;
    }

    bool status_current(uint64_t now) const
    {
        return fresh(status_.published_ns, now, 1'500'000'000);
    }

    PoseAvailability availability(uint64_t now, uint64_t result_ns, bool has_people) const
    {
        if (status_current(now) && status_.target == VisionTarget::raw)
            return status_.phase == RecoveryPhase::restoring ? PoseAvailability::starting
                                                             : PoseAvailability::unavailable;
        if (!fresh(result_ns, now))
            return PoseAvailability::no_results;
        return has_people ? PoseAvailability::detected : PoseAvailability::no_people;
    }

    struct Text
    {
        static constexpr unsigned columns = 34;
        std::array<std::array<char, columns + 1>, 5> rows{};
        bool pose_current{};
    };

    Text text(uint64_t now, uint64_t result_ns, bool has_people) const
    {
        const auto availability_state = availability(now, result_ns, has_people);
        Text panel{};
        panel.pose_current =
            availability_state == PoseAvailability::no_people || availability_state == PoseAvailability::detected;
        auto& row = panel.rows;
        auto write = [&](unsigned index, const char* format, auto... args) {
            std::snprintf(row[index].data(), row[index].size(), format, args...);
        };
        write(0, "VIDEO %4.1F FPS   POSE %4.1F FPS", rates_.video, rates_.pose);
        const auto current = status_current(now);
        const char* target = managed_ ? "TARGET UNKNOWN" : "STANDALONE";
        if (current && status_.target != VisionTarget::unknown)
            target = status_.target == VisionTarget::full ? "FULLVISION" : "RAWVISION";
        write(1, "%s", target);
        const char* estimator = "NO RECENT RESULTS";
        switch (availability_state)
        {
            case PoseAvailability::unavailable:
                estimator = "UNAVAILABLE";
                break;
            case PoseAvailability::starting:
                estimator = "STARTING";
                break;
            case PoseAvailability::no_people:
                estimator = "NO PEOPLE";
                break;
            case PoseAvailability::detected:
                estimator = "DETECTING";
                break;
            case PoseAvailability::no_results:
                break;
        }
        write(2, "ESTIMATOR: %s", estimator);
        if (current)
        {
            switch (status_.phase)
            {
                case RecoveryPhase::fallback:
                    write(1, "%s / FALLBACK", target);
                    break;
                case RecoveryPhase::waiting:
                    write(1, "%s / RECOVERY WAIT", target);
                    break;
                case RecoveryPhase::restoring:
                    write(1, "%s / RESTORING", target);
                    break;
                case RecoveryPhase::exhausted:
                    write(1, "%s / RECOVERY EXHAUSTED", target);
                    break;
                case RecoveryPhase::idle:
                    break;
            }
        }
        const char* reason = "--";
        switch (history_.last_reason)
        {
            case RecoveryReason::unexpected_exit:
                reason = "UNEXPECTED PROCESS EXIT";
                break;
            case RecoveryReason::alive_failure:
                reason = "ALIVE SUPERVISION FAILURE";
                break;
            case RecoveryReason::unknown:
                reason = "CAUSE UNAVAILABLE";
                break;
            case RecoveryReason::none:
                break;
        }
        write(3, "LAST: %s", reason);
        if (history_.recovery_ms)
            write(4, "%.2F S   RECOVERY REQUESTS %u", history_.recovery_ms / 1000.0, history_.recovery_requests);
        else if (current)
            write(4, "-- S   RECOVERY REQUESTS %u", status_.recovery_requests);
        else
            write(4, "%s", "-- S   RECOVERY REQUESTS --");
        return panel;
    }

  private:
    bool managed_;
    VisionStatus status_{}, history_{};
    uint64_t sampled_at_{}, previous_video_{}, previous_pose_{};
    HudRates rates_{};
};
}  // namespace vision
