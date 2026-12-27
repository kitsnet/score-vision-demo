# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise the State Manager's four requests on one attended Pi 5 boot."""

from pathlib import Path
import re
import time

from tests.lifecycle import ESTIMATOR, ROLES, SUPERVISION_ACTIVE, configured_recovery_delay
from tests.qnx.pi5_recovery import (
    RecoveryLines,
    check_stream,
    frames,
    inject_fault,
    latest,
    matched_publications,
    numbered,
    pose_baseline,
    raw_between,
    recovered_samples,
    verify_camera_samples,
)
from tests.support.diagnostics import diagnostic

REQUESTS = 4


def history(console, log):
    # Startup and each recovery contribute six rows. Exhaustion adds three.
    # Ask for one extra so an unexpected request or restart cannot be hidden.
    limit = 6 * (REQUESTS + 1) + 3 + 1
    rows = numbered(
        console.shell(
            "grep -nE 'RUN_TARGET|RECOVERY_REQUEST|RECOVERY_EXHAUSTED|terminated while ready|terminated after being stopped|"
            f"Alive Supervision|alive supervision failed| START pose_estimator ' {log} | head -n {limit}"
        )
    )
    assert len(rows) < limit and all(a[0] < b[0] for a, b in zip(rows, rows[1:])), rows
    return rows


def wait_for_outcome(console, log, baseline, exhausted):
    expected = "RECOVERY_EXHAUSTED" if exhausted else "RUN_TARGET FullVision request"
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        time.sleep(1)
        rows = numbered(console.shell(f"grep -nE 'RUN_TARGET FullVision request|RECOVERY_EXHAUSTED' {log} | tail -n 1"))
        if rows and rows[0][0] > baseline:
            assert diagnostic(rows[0][1]) == ("VSM", expected), rows
            return rows[0][0]
    raise TimeoutError(f"no new {expected} after line {baseline}")


def check_exit(rows, previous, baseline, pid):
    assert rows[: len(previous)] == previous, "Lifecycle history changed during the trial"
    events = rows[len(previous) :]
    assert len(events) >= 2 and previous[-1][0] < baseline < events[0][0], events
    assert re.search(
        rf"Component: {ESTIMATOR} pid: {pid} terminated while ready \(unexpected\), wait status: 9\b", events[0][1]
    ), events
    assert diagnostic(events[1][1]) == ("VSM", "RUN_TARGET fallback_run_target recovery"), events
    return events


def check_replacement(events, attempt, replacement, full):
    assert len(events) == 6, events
    exit_line, fallback, request, start, *active = events
    assert diagnostic(request[1]) == ("VSM", f"RECOVERY_REQUEST FullVision {attempt}"), events
    assert diagnostic(start[1]) == ("POSE", f"START {ESTIMATOR} {replacement}"), events
    # The activation callback and the first OK record come from different processes.
    assert [n for n, line in active if diagnostic(line) == ("VSM", "RUN_TARGET FullVision request")] == [full], active
    assert [role for _, line in active for role in SUPERVISION_ACTIVE.findall(line)] == [ESTIMATOR], active
    return RecoveryLines(exit_line[0], fallback[0], request[0], full)


def verify_raw_video(console, log, before, exhausted, delay):
    def sample():
        rows = frames(latest(console, log, "(RAW|OVERLAY)"))
        assert len(rows) == 2 and exhausted < rows[0][0] < rows[1][0], rows
        assert all(
            event == "RAW" and f.camera_epoch == before.camera_epoch and f.estimator_epoch == 0 for _, event, f in rows
        ), rows
        return [f for _, _, f in rows]

    early = sample()
    # As in LifecycleScenario.observe_exhaustion, allow a full recovery
    # timer plus one second for evaluation and scheduling.
    time.sleep(delay + 1)
    late = sample()
    # A frozen viewer could leave a newer pair in the log partway through
    # that wait. Require another advance after the timer has elapsed.
    time.sleep(0.5)
    final = sample()
    video = early + late + final
    sequences = [before.sequence, *(f.sequence for f in video)]
    assert all(a < b for a, b in zip(sequences, sequences[1:])), video
    for n, _, frame in matched_publications(console, log, video, []):
        assert n > exhausted, (n, frame)
    # An empty reply cannot establish that inference stopped.
    last = numbered(console.shell(f"grep -nE 'RECOVERY_EXHAUSTED| (POSE|MOVENET_FRAME_NS) [0-9]' {log} | tail -n 1"))
    assert len(last) == 1 and last[0][0] == exhausted and diagnostic(last[0][1]) == ("VSM", "RECOVERY_EXHAUSTED"), last
    return (
        f"raw {early[0].sequence} to {early[1].sequence}, "
        f"after {delay + 1:g}s raw {late[0].sequence} to {final[-1].sequence}"
    )


def verify_budget(console, manager, current, profile, inspect):
    delay = configured_recovery_delay(Path("deploy/lifecycle/launch_manager_config.json"))
    log = current.log
    previous = history(console, log)
    startup = [diagnostic(line) for _, line in previous]
    assert len(previous) == 6 and ("VSM", "RUN_TARGET FullVision initial") in startup, previous
    assert ("POSE", f"START {ESTIMATOR} {current.latest_pids()[ESTIMATOR]}") in startup, previous
    assert {role for _, line in previous for role in SUPERVISION_ACTIVE.findall(line)} == ROLES, previous

    summaries = []
    epochs = set()
    last_pose = None
    for attempt in range(1, REQUESTS + 2):
        pid = current.latest_pids()[ESTIMATOR]
        baseline, _, before = pose_baseline(console, log)
        assert baseline > previous[-1][0], "no fresh pose before injection"
        if last_pose is not None:
            assert (
                before.camera_epoch == last_pose.camera_epoch and before.estimator_epoch == last_pose.estimator_epoch
            ), before
            assert before.sequence >= last_pose.sequence, before
        epochs.add(before.estimator_epoch)
        inject_fault(console, manager, current, profile, ESTIMATOR, "SIGKILL", before)
        exhausted = attempt > REQUESTS
        outcome = wait_for_outcome(console, log, baseline, exhausted)
        console.shell(f"! kill -0 {pid} 2>/dev/null")
        if exhausted:
            progress = verify_raw_video(console, log, before, outcome, delay)
            inspect(previous=current, exhausted=True)
            events = check_exit(history(console, log), previous, baseline, pid)
            assert (
                len(events) == 3
                and events[2][0] == outcome
                and diagnostic(events[2][1]) == ("VSM", "RECOVERY_EXHAUSTED")
            ), events
            summaries.append(
                f"Estimator SIGKILL {pid}, RECOVERY_EXHAUSTED after {REQUESTS} requests, {progress}, no estimator"
            )
            break

        time.sleep(3)  # Allow the new estimator to report Alive and publish.
        current = inspect(previous=current, replaced=(ESTIMATOR,))
        replacement = current.latest_pids()[ESTIMATOR]
        rows = history(console, log)
        events = check_exit(rows, previous, baseline, pid)
        recovery = check_replacement(events, attempt, replacement, outcome)
        raw = raw_between(console, log, recovery.fallback, recovery.request)
        after, views, inference = recovered_samples(console, log, profile, recovery)
        evidence = check_stream(before, raw, after, views, inference, camera_restarted=False)
        last_pose = after[-1]
        assert last_pose.estimator_epoch not in epochs, "reused estimator epoch"
        verify_camera_samples(console, log, raw, views, inference, recovery)
        summaries.append(f"Request {attempt}/{REQUESTS}, estimator SIGKILL {pid} -> {replacement}, {evidence}")
        print(f"Verified recovery {attempt}/{REQUESTS}, estimator PID {replacement}", flush=True)
        previous = rows
    return "\n".join(summaries)
