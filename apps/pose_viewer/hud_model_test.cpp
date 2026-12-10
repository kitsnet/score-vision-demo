// Copyright 2026 Nikita Belenkiy and contributors
// SPDX-License-Identifier: Apache-2.0
#include "apps/pose_viewer/hud_model.h"
#include <cassert>
#include <string_view>

using namespace vision;

int main()
{
    constexpr uint64_t second = 1'000'000'000;
    PoseFrame empty{};
    empty.id = {1, 1};
    empty.estimator_epoch = 1;
    empty.capture_ns = 1;
    empty.start_ns = 2;
    empty.end_ns = 3;
    assert(is_pose_result(empty, second));
    assert(!is_pose_result(PoseFrame{}, second));
    assert(!is_pose_result(empty, 2));
    HudModel hud(true);
    assert(!hud.status_current(second));
    assert(hud.availability(second, 0, false) == PoseAvailability::no_results);
    assert(hud.availability(second, second, false) == PoseAvailability::no_people);
    assert(hud.availability(second, second, true) == PoseAvailability::detected);
    assert(hud.availability(2 * second, second, false) == PoseAvailability::no_results);
    hud.measure(second, 1, 1);
    const auto rates = hud.measure(2 * second, 31, 26);
    assert(rates.video == 30.0 && rates.pose == 25.0);
    const auto later = hud.measure(4 * second, 91, 26);
    assert(later.video == 30.0 && later.pose == 0.0);

    hud.update_status({4 * second, 0, 0, VisionTarget::raw, RecoveryPhase::idle, RecoveryReason::none});
    assert(hud.availability(4 * second, 4 * second, false) == PoseAvailability::unavailable);
    assert(std::string_view(hud.text(4 * second, 0, false).rows[3].data()) == "LAST: --");

    hud.update_status({5 * second, 0, 0, VisionTarget::raw, RecoveryPhase::waiting, RecoveryReason::unexpected_exit});
    auto panel = hud.text(5 * second, 0, false);
    assert(std::string_view(panel.rows[1].data()) == "RAWVISION / RECOVERY WAIT");
    assert(std::string_view(panel.rows[3].data()) == "LAST: UNEXPECTED PROCESS EXIT");
    hud.update_status({8 * second, 1, 0, VisionTarget::raw, RecoveryPhase::restoring, RecoveryReason::unexpected_exit});
    assert(hud.availability(8 * second, 0, false) == PoseAvailability::starting);
    hud.update_status({9 * second, 1, 3050, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::unexpected_exit});
    panel = hud.text(9 * second, 9 * second, false);
    assert(panel.pose_current);
    assert(std::string_view(panel.rows[1].data()) == "FULLVISION");
    assert(std::string_view(panel.rows[2].data()) == "ESTIMATOR: NO PEOPLE");
    assert(std::string_view(panel.rows[3].data()) == "LAST: UNEXPECTED PROCESS EXIT");
    assert(std::string_view(panel.rows[4].data()) == "3.05 S   RECOVERY REQUESTS 1");
    assert(!hud.status_current(11 * second));

    hud.update_status({12 * second, 1, 0, VisionTarget::raw, RecoveryPhase::waiting, RecoveryReason::alive_failure});
    hud.update_status({11 * second, 1, 3050, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::unexpected_exit});
    panel = hud.text(12 * second, 0, false);
    assert(std::string_view(panel.rows[3].data()) == "LAST: ALIVE SUPERVISION FAILURE");
    assert(std::string_view(panel.rows[4].data()) == "-- S   RECOVERY REQUESTS 1");
    hud.update_status({15 * second, 2, 3020, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::alive_failure});
    hud.update_status({16 * second, 0, 0, VisionTarget::full, RecoveryPhase::idle, RecoveryReason::none});
    panel = hud.text(16 * second, 0, false);
    assert(std::string_view(panel.rows[3].data()) == "LAST: ALIVE SUPERVISION FAILURE");
    assert(std::string_view(panel.rows[4].data()) == "3.02 S   RECOVERY REQUESTS 2");
}
