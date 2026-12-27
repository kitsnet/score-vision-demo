# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Inject verified faults and check vision recovery on a Pi 5."""

import re
import time
from typing import NamedTuple

from deploy.qnx.rpi5.summarize_movenet import parse_records
from deploy.qnx.rpi5.tryboot.movenet import SERVICES
from tests.lifecycle import CAMERA, ESTIMATOR, ROLES, STATE_MANAGER, SUPERVISION_KILL, VIEWER
from tests.support.diagnostics import diagnostic
from tests.support.frames import FrameRecord, frame_records


class RecoveryLines(NamedTuple):
    """Absolute lifecycle.log line numbers shared by the independent UART samples."""

    exit: int
    fallback: int
    request: int
    full: int


def numbered(output):
    # grep -n line numbers let us compare independently bounded UART samples.
    return [(int(n), line) for n, line in re.findall(r"^([0-9]+):(.+)$", output, re.M)]


def frames(output):
    return [(n, event, frame) for n, line in numbered(output) for event, frame in frame_records(*diagnostic(line))]


def supervision_interval(rows, target, pid, baseline, exit_line):
    """Match the four empty reporting windows of the deployed Alive configuration."""
    cycles = []
    for n, line in rows:
        if "Alive Supervision" in line and "switched to OK" not in line:
            match = re.search(
                rf"Alive Supervision \( {target} \) (switched to FAILED|next cycle FAILED|switched to EXPIRED)"
                r"\s*, due to 0 reported alive indication\(s\) \(expected >= 1 \). Failed supervision cycles: (\d+) / 3\b",
                line,
            )
            assert match, line
            cycles.append((n, match[1], int(match[2])))
    assert [(state, count) for _, state, count in cycles] == [
        ("switched to FAILED", 1),
        ("next cycle FAILED", 2),
        ("next cycle FAILED", 3),
        ("switched to EXPIRED", 4),
    ], cycles
    stops = [(n, SUPERVISION_KILL.findall(line)) for n, line in rows if "alive supervision failed" in line]
    assert len(stops) == 1 and stops[0][1] == [(target, str(pid))], stops
    first, expired = cycles[0][0], cycles[-1][0]
    assert baseline < first < expired < stops[0][0] < exit_line, (cycles, stops, exit_line)
    return first, expired


def transitions(output, pids, target, fault, baseline):
    pid = pids[target]
    rows = numbered(output)
    assert len(rows) < 20, "truncated recovery log"
    log = "\n".join(line for _, line in rows)
    assert re.findall(r"RUN_TARGET (\w+) (\w+)", log) == [
        ("FullVision", "initial"),
        ("fallback_run_target", "recovery"),
        ("FullVision", "request"),
    ], log
    assert re.findall(r"RECOVERY_REQUEST (\w+) (\d+)", log) == [("FullVision", "1")], log
    assert re.findall(
        r"Component: (\w+) pid: (\d+) terminated while ready \(unexpected\), wait status: (\d+)", log
    ) == [(target, str(pid), "9")], log
    expected_stops = [(ESTIMATOR, str(pids[ESTIMATOR]))] if target != ESTIMATOR else []
    assert (
        re.findall(r"Component: (\w+) pid: (\d+) terminated after being stopped \(expected\)", log) == expected_stops
    ), log
    assert all(a[0] < b[0] for a, b in zip(rows, rows[1:])), rows
    for role in ROLES:
        states = re.findall(rf"Alive Supervision \( {role} \) switched to (\w+)", log)
        expected = ["OK"]
        if role in (target, ESTIMATOR):
            if role == target and fault != "SIGKILL":
                expected.extend(["FAILED", "EXPIRED"])
            expected.append("OK")
        assert states == expected, (role, states)

    def position(marker):
        return next(n for n, line in rows if marker in line)

    fallback = position("RUN_TARGET fallback_run_target recovery")
    request = position("RECOVERY_REQUEST FullVision")
    full = position("RUN_TARGET FullVision request")
    exit_line = position("terminated while ready (unexpected)")
    assert position("RUN_TARGET FullVision initial") < exit_line < fallback < request < full, log
    alive = [n for n, line in rows if f"Alive Supervision ( {ESTIMATOR} ) switched to OK" in line]
    assert len(alive) == 2 and alive[0] < baseline < exit_line and request < alive[1], log
    if target != ESTIMATOR:
        stopped = position("terminated after being stopped (expected)")
        target_ok = [n for n, line in rows if f"Alive Supervision ( {target} ) switched to OK" in line]
        assert exit_line < stopped < fallback, log
        assert target_ok[0] < baseline and exit_line < target_ok[1] < request, log
    interval = None
    if fault != "SIGKILL":
        interval = supervision_interval(rows, target, pid, baseline, exit_line)
    else:
        assert "alive supervision failed" not in log and "next cycle FAILED" not in log, log
    stalls = [(n, line) for n, line in rows if " ESTIMATOR_STALL " in line]
    assert len(stalls) == (1 if fault == "loop stall" else 0), stalls
    return interval, RecoveryLines(exit_line, fallback, request, full), stalls


def verify_stall(console, log, pid, baseline, stall, first_failure):
    """Match the blocked camera frame and the last publication by the original estimator."""
    baseline_line, _, before = baseline
    stall_line, line = stall
    app, payload = diagnostic(line)
    match = re.fullmatch(rf"ESTIMATOR_STALL {pid} {before.camera_epoch} (\d+) ([1-9]\d*)", payload)
    assert app == "POSE" and match, line
    sequence = int(match[1])
    assert baseline_line < stall_line < first_failure, stall

    # Read a positive witness, so a failed grep cannot masquerade as silence.
    last = frames(console.shell(f"grep -nE ' POSE [0-9]+ [0-9]+ {before.estimator_epoch}( |$)' {log} | tail -n 1"))
    assert len(last) == 1, last
    n, event, frame = last[0]
    assert baseline_line <= n < stall_line and event == "POSE", last
    assert (frame.camera_epoch, frame.estimator_epoch) == (before.camera_epoch, before.estimator_epoch), last
    assert before.sequence <= frame.sequence < sequence, last
    return sequence


def check_stream(before, raw, after, views, inference, *, camera_restarted):
    assert len(raw) == len(after) == len(views) == 2, (raw, after, views)
    epoch = after[0].estimator_epoch
    assert epoch > 0 and epoch != before.estimator_epoch, "stale estimator epoch"
    camera_epoch = raw[0].camera_epoch
    assert camera_epoch > 0 and (camera_epoch != before.camera_epoch) == camera_restarted, "wrong camera epoch"
    assert all(f.camera_epoch == camera_epoch for f in [*raw, *after, *views]), "mixed camera epochs"
    if not camera_restarted:
        assert before.sequence < raw[0].sequence, raw
    assert all(f.estimator_epoch == 0 for f in raw), raw
    assert 0 < raw[0].sequence < raw[1].sequence < after[0].sequence < after[1].sequence, (raw, after)
    assert all(f.estimator_epoch == epoch for f in after), after
    assert raw[1].sequence < views[0].sequence < views[1].sequence, views
    assert all(f.estimator_epoch in (0, epoch) for f in views), views
    if inference is None:
        assert all(f.estimator_epoch == epoch for f in views), "synthetic overlays did not resume"
    else:
        assert len(inference) == 2, inference
        for estimator, camera, seq, people, capture, start, _, _, _, published in inference:
            assert (estimator, camera) == (epoch, camera_epoch) and people >= 0, inference
            assert seq > raw[1].sequence and 0 < capture <= start < published, inference
        assert inference[0][2] < inference[1][2], inference
        assert any(f.estimator_epoch == epoch for f in views) or all(row[3] == 0 for row in inference), views
    source = f"{before.camera_epoch} -> {camera_epoch}" if camera_restarted else str(camera_epoch)
    return (
        f"fallback raw {raw[0].sequence} to {raw[1].sequence}, FullVision, camera epoch {source}, "
        f"estimator epoch {before.estimator_epoch} -> {epoch}, poses {after[0].sequence} to {after[1].sequence}, "
        f"viewer {views[0].sequence} to {views[1].sequence} "
        + ("(overlay)" if any(f.estimator_epoch for f in views) else "(raw, zero people)")
    )


def verify_camera_outage(console, log, baseline, expired, recovery, first_raw):
    """Bracket the viewer's clear with actual output from the two camera epochs."""
    start, _, before = baseline
    # Ignore any startup clear. The viewer can time out before the first
    # empty Alive window. grep -n after tail numbers lines from one.
    markers = numbered(console.shell(f"tail -n +{start} {log} | grep -nE ' CAMERA_OFFLINE( |$)' | head -n 2"))
    assert len(markers) == 1 and diagnostic(markers[0][1]) == ("VIEW", "CAMERA_OFFLINE"), markers
    offline = start + markers[0][0] - 1
    assert start < offline < expired, (start, offline, expired)

    last = frames(console.shell(f"grep -nE ' (RAW|OVERLAY) {before.camera_epoch} ' {log} | tail -n 1"))
    assert len(last) == 1, last
    n, event, old = last[0]
    assert start < n < offline and old.camera_epoch == before.camera_epoch and old.sequence > 0, last
    assert (event, old.estimator_epoch) in (("RAW", 0), ("OVERLAY", before.estimator_epoch)), last

    resumed = frames(console.shell(f"tail -n +{offline} {log} | grep -nE ' (RAW|OVERLAY) [0-9]' | head -n 1"))
    assert len(resumed) == 1, resumed
    offset, event, new = resumed[0]
    assert recovery.exit < offline + offset - 1 < recovery.request and event == "RAW", resumed
    assert new.camera_epoch == first_raw.camera_epoch and new.estimator_epoch == 0, resumed
    assert 0 < new.sequence <= first_raw.sequence, resumed
    return f"viewer CAMERA_OFFLINE after frame {old.sequence} before Alive expiry, resumed on frame {new.sequence}, "


def verify_viewer_outage(console, log, before, interval, recovery, first_raw):
    """Check that the producers keep working while the viewer is suspended."""
    first, expired = interval
    # The known exit must be the first match. An empty reply cannot prove
    # that both the render loop and any Screen worker stopped logging.
    boundary = numbered(
        console.shell(
            f"tail -n +{first} {log} | grep -nE ' (RAW|OVERLAY|SCREEN_POST_NS) |terminated while ready' | head -n 1"
        )
    )
    assert len(boundary) == 1 and first + boundary[0][0] - 1 == recovery.exit, boundary
    assert "terminated while ready (unexpected)" in boundary[0][1], boundary

    # Take the last two poses before expiry and look up their exact source
    # frames. Both publications must fall inside the missed Alive windows.
    poses = frames(console.shell(f"head -n {expired} {log} | grep -n ' POSE [0-9]' | tail -n 2"))
    assert len(poses) == 2 and first < poses[0][0] < poses[1][0] < expired, poses
    camera = before.camera_epoch
    assert all(
        event == "POSE" and f.camera_epoch == camera and f.estimator_epoch == before.estimator_epoch
        for _, event, f in poses
    ), poses
    a, b = (f.sequence for _, _, f in poses)
    assert before.sequence < a < b < first_raw.sequence, poses
    video = frames(console.shell(f"grep -nE ' FRAME {camera} ({a}|{b}) 0( |$)' {log} | head -n 3"))
    assert len(video) == 2 and first < video[0][0] < video[1][0] < expired, video
    assert [(event, f) for _, event, f in video] == [("FRAME", FrameRecord(camera, seq, 0)) for seq in (a, b)], video
    return f"viewer output paused, matched frames and poses {a} to {b} before Alive expiry, "


def matched_publications(console, log, video, poses):
    """Look up each distinct source frame and pose, including overlapping samples."""
    camera = video[0].camera_epoch
    sequences = {f.sequence for f in [*video, *poses]}
    expected = {("FRAME", FrameRecord(camera, seq, 0)) for seq in sequences}
    expected.update(("POSE", pose) for pose in poses)
    video_ids = "|".join(map(str, sorted(sequences)))
    pose_ids = "|".join(str(pose.sequence) for pose in poses)
    sources = f"FRAME {camera} ({video_ids}) 0"
    if poses:
        sources += f"|POSE {camera} ({pose_ids}) {poses[0].estimator_epoch}"
    pattern = f" ({sources})( |$)"
    output = console.shell(f"grep -nE '{pattern}' {log} | head -n {len(expected) + 1}")
    records = frames(output)
    assert len(records) == len(expected) and {(event, f) for _, event, f in records} == expected, (expected, records)
    return records


def verify_pipeline_progress(console, log, before, interval, first_raw, *, live):
    """All three vision processes must make progress while the State Manager is stopped."""
    first, expired = interval

    def samples(pattern, allowed):
        rows = frames(console.shell(f"head -n {expired} {log} | grep -nE ' {pattern} [0-9]' | tail -n 2"))
        assert len(rows) == 2 and first < rows[0][0] < rows[1][0] < expired, rows
        assert all(
            f.camera_epoch == before.camera_epoch and (event, f.estimator_epoch) in allowed for _, event, f in rows
        ), rows
        pair = [f for _, _, f in rows]
        assert before.sequence < pair[0].sequence < pair[1].sequence < first_raw.sequence, pair
        return pair

    overlays = {("OVERLAY", before.estimator_epoch)}
    if live:
        views = samples("(RAW|OVERLAY)", overlays | {("RAW", 0)})
        poses = samples("POSE", {("POSE", before.estimator_epoch)})
    else:
        views = poses = samples("OVERLAY", overlays)
    for n, event, frame in matched_publications(console, log, views, poses):
        assert first < n < expired, (n, event, frame)
    return (
        f"viewer {views[0].sequence} to {views[1].sequence}, "
        f"matched frames and poses {poses[0].sequence} to {poses[1].sequence} before Alive expiry, "
    )


def verify_camera_samples(console, log, raw, views, inference, recovery):
    """Trace the viewer and inference samples back to their producers."""
    # Exact mode overlays the source frame. Live mode can show an older pose
    # on newer video, and can render raw video for an empty scene.
    poses = views if inference is None else [FrameRecord(row[1], row[2], row[0]) for row in inference]
    for n, event, frame in matched_publications(console, log, [*raw, *views], poses):
        if frame in raw:
            # The camera can publish before the fallback notification.
            assert recovery.exit < n < recovery.request, (n, frame)
        else:
            assert n > recovery.full, (n, event, frame)


def service_pid(console, kind):
    path = dict(SERVICES)[kind]
    output = console.shell(f"pidin -F '%a %48_ %n' | grep {kind} | head -n 2")
    rows = re.findall(rf"^[ \t]*(\d+)[ \t]+{kind}[ \t]+/?(\S+)[ \t]*$", output, re.M)
    assert len(rows) == 1 and rows[0][1] == path and int(rows[0][0]) > 1, output
    return int(rows[0][0])


def verify_imx708(console, log, sensor, baseline, request):
    """Require the same Sensor service and a fresh camera open before FullVision is requested."""
    assert service_pid(console, "rpi5_sensor_t") == sensor, "Sensor service changed"
    capture = numbered(console.shell(f"grep -nE ' IMX708_(STARTED|LAYOUT) |terminated while ready' {log} | head -n 6"))
    assert len(capture) == 5, capture
    first, layout, exit_line, reopened, new_layout = capture
    assert first[0] < layout[0] < baseline < exit_line[0] < reopened[0] < new_layout[0] < request, capture
    assert (
        "Component: camera_provider pid:" in exit_line[1] and "terminated while ready (unexpected)" in exit_line[1]
    ), capture
    app, mode = diagnostic(reopened[1])
    assert (app, mode) == diagnostic(first[1]) and app == "CAM", capture
    assert re.fullmatch(r"IMX708_STARTED \d+ 1536 864 30(?:\.0+)?", mode), mode
    app, geometry = diagnostic(new_layout[1])
    assert (app, geometry) == diagnostic(layout[1]) and app == "CAM", capture
    assert re.fullmatch(r"IMX708_LAYOUT y_stride uv_stride uv_offset [1-9]\d* [1-9]\d* [1-9]\d*", geometry), geometry


def screen_posts(console, log, start, camera, estimator, *, end=None):
    """Sample successful Screen submissions, independently of the viewer's render loop."""
    # Select the first two in fallback, or the latest two in FullVision.
    select = "head" if end is not None else "tail"
    rows = numbered(console.shell(f"tail -n +{start} {log} | grep -n ' SCREEN_POST_NS ' | {select} -n 2"))
    assert len(rows) == 2 and 1 < rows[0][0] < rows[1][0], rows
    if end is not None:
        assert start + rows[1][0] - 1 < end, rows
    posts = []
    posted_poses = {}
    for _, line in rows:
        app, payload = diagnostic(line)
        assert app == "VIEW" and re.fullmatch(r"SCREEN_POST_NS( [0-9]+){6}", payload), line
        source, seq, pose, captured, posted, pose_time = map(int, payload.split()[1:])
        assert source == camera and seq > 0 and 0 < captured <= posted, line
        assert (pose == pose_time == 0) or (pose == estimator != 0 and 0 < pose_time <= posted), line
        posts.append((seq, captured, posted))
        posted_poses[seq] = pose
    assert all(b > a for a, b in zip(*posts)), posts

    # Screen can skip a rendered frame or discard a pose that aged out in
    # the pending slot. Match its own video IDs, independent of log order.
    ids = "|".join(map(str, posted_poses))
    records = frames(console.shell(f"grep -nE ' (FRAME|RAW|OVERLAY) {camera} ({ids}) ' {log} | head -n 5"))
    assert len(records) == 4, records
    for seq, pose in posted_poses.items():
        sample = [(event, f.estimator_epoch) for _, event, f in records if f[:2] == (camera, seq)]
        assert len(sample) == 2 and ("FRAME", 0) in sample, sample
        if pose:
            assert ("OVERLAY", pose) in sample, sample
        else:
            assert ("RAW", 0) in sample or (estimator and ("OVERLAY", estimator) in sample), sample
    return posts


def verify_screen(console, log, screen, baseline, recovery, after):
    """A new viewer must create its own window on the original Screen service."""
    pid, original = screen
    baseline_line, _, before = baseline
    assert service_pid(console, "rpi5_screen_t") == pid, "Screen service changed"
    windows = numbered(console.shell(f"grep -n ' SCREEN_READY ' {log} | head -n 3"))
    assert len(windows) == 2 and windows[0][0] < baseline_line < recovery.exit < windows[1][0] < recovery.request, (
        windows
    )
    app, mode = diagnostic(windows[0][1])
    assert app == "VIEW" and (app, mode) == diagnostic(windows[1][1]), windows
    assert re.fullmatch(r"SCREEN_READY display_w display_h buffer_w buffer_h [1-9]\d* [1-9]\d* 768 432", mode), mode
    camera = before.camera_epoch
    raw = screen_posts(console, log, max(windows[1][0], recovery.fallback), camera, 0, end=recovery.request)
    resumed = screen_posts(console, log, recovery.full, camera, after.estimator_epoch)
    for previous, current in ((original, raw), (raw, resumed)):
        assert all(b > a for a, b in zip(previous[-1], current[0])), (previous, current)
    return (
        f"window reopened on Screen PID {pid}, fallback posts {raw[0][0]} to {raw[1][0]}, "
        f"FullVision posts {resumed[0][0]} to {resumed[1][0]} (HDMI unverified), "
    )


def pose_baseline(console, log):
    baseline = frames(console.shell(f"grep -n ' POSE [0-9]' {log} | tail -n 1"))
    assert len(baseline) == 1 and baseline[0][1] == "POSE", baseline
    before = baseline[0][2]
    assert before.camera_epoch and before.estimator_epoch, before
    return baseline[0]


def inject_fault(console, manager, initial, profile, role, fault, before):
    pids = initial.latest_pids()
    pid = pids[role]
    kind = initial.identities[role]["security_type"]
    # Revalidate the exact child in the same shell command as the fault.
    # Never retry an injection after an ambiguous UART response.
    if not __debug__ or pid <= 1 or manager <= 1 or profile not in ("synthetic", "movenet-headless"):
        raise ValueError("invalid fault target")
    if fault == "loop stall":
        # The hook latches on the next fresh frame. Use noclobber in a subshell
        # and clean up there even if the workstation loses the UART reply.
        marker = initial.directory / f".fault-stall-estimator.{pid}.{before.estimator_epoch}"
        inject = f'(m={marker}; set -C && : >"$m" && {{ sleep 2; rm "$m" && test ! -e "$m"; }})'
    else:
        signal = {"SIGKILL": "KILL", "SIGSTOP": "STOP"}[fault]
        inject = f"kill -{signal} {pid}"
    print(f"Injecting one {fault} into verified {role} {pid}", flush=True)
    console.shell(
        f"pidin -p {pid} -F '%a %e %48_ %n' | grep -Eq '^[ ]*{pid} +{manager} +{kind} +"
        f"/?opt/score-vision/lifecycle/bin/{role} *$' && {inject}"
    )

    if fault != "SIGKILL":
        # Probe existence without resuming or terminating the process.
        console.shell(f"kill -0 {pid}")


def raw_between(console, log, start, end):
    # grep numbers relative to the first line returned by tail.
    outage = console.shell(f"tail -n +{start} {log} | grep -n ' RAW ' | head -n 2")
    return [f for n, event, f in frames(outage) if event == "RAW" and 1 < n <= end - start]


def latest(console, log, pattern):
    return console.shell(f"grep -nE ' {pattern} [0-9]' {log} | tail -n 2")


def recovered_samples(console, log, profile, recovery):
    after = [f for n, event, f in frames(latest(console, log, "POSE")) if event == "POSE" and n > recovery.full]
    views = []
    for n, event, frame in frames(latest(console, log, "(RAW|OVERLAY)")):
        if n > recovery.full:
            assert (event == "RAW" and frame.estimator_epoch == 0) or (
                event == "OVERLAY" and frame.estimator_epoch > 0
            ), frame
            views.append(frame)
    inference = None
    if profile == "movenet-headless":
        lines = [line for n, line in numbered(latest(console, log, "MOVENET_FRAME_NS")) if n > recovery.full]
        inference = parse_records(lines)["MOVENET_FRAME_NS"]
    return after, views, inference


def verify_recovery(console, manager, initial, profile, role, fault):
    if fault not in {
        CAMERA: ("SIGKILL", "SIGSTOP"),
        ESTIMATOR: ("SIGKILL", "SIGSTOP", "loop stall"),
        VIEWER: ("SIGKILL", "SIGSTOP"),
        STATE_MANAGER: ("SIGSTOP",),
    }.get(role, ()):
        raise ValueError("unsupported fault target")
    pids = initial.latest_pids()
    pid = pids[role]
    log = initial.log
    sensor = service_pid(console, "rpi5_sensor_t") if role == CAMERA and profile == "movenet-headless" else None
    baseline = pose_baseline(console, log)
    before = baseline[2]
    screen = None
    if role == VIEWER and profile == "movenet-headless":
        # A headless startup alone does not require a working Screen window.
        screen = (
            service_pid(console, "rpi5_screen_t"),
            screen_posts(console, log, baseline[0], before.camera_epoch, before.estimator_epoch),
        )

    inject_fault(console, manager, initial, profile, role, fault, before)
    deadline = time.monotonic() + 60
    while time.monotonic() < deadline:
        time.sleep(1)
        if numbered(console.shell(f"grep -n 'RUN_TARGET FullVision request' {log} | head -n 1")):
            break
    else:
        raise TimeoutError("no autonomous return to FullVision")
    time.sleep(3)  # Allow the replacement to enter Alive supervision and publish.
    console.shell(f"! kill -0 {pid} 2>/dev/null")
    if role != ESTIMATOR:
        console.shell(f"! kill -0 {pids[ESTIMATOR]} 2>/dev/null")
    history = console.shell(
        "grep -nE 'RUN_TARGET|RECOVERY_REQUEST|terminated while ready|terminated after being stopped|Alive Supervision|alive supervision failed| ESTIMATOR_STALL ' "
        f"{log} | head -n 20"
    )
    interval, recovery, stalls = transitions(history, pids, role, fault, baseline[0])

    evidence = ""
    if interval and role == ESTIMATOR:
        last_sequence = before.sequence
        if stalls:
            last_sequence = verify_stall(console, log, pid, baseline, stalls[0], interval[0])
            evidence = f"stalled before inference on frame {last_sequence}, "
        stalled = raw_between(console, log, *interval)
        assert len(stalled) == 2 and all(
            f.camera_epoch == before.camera_epoch and f.estimator_epoch == 0 for f in stalled
        ), stalled
        assert last_sequence < stalled[0].sequence < stalled[1].sequence, stalled
        evidence += f"raw {stalled[0].sequence} to {stalled[1].sequence} before Alive expiry, "
    raw = raw_between(console, log, recovery.fallback, recovery.request)
    if interval and role == ESTIMATOR:
        assert raw and stalled[1].sequence < raw[0].sequence, raw

    after, views, inference = recovered_samples(console, log, profile, recovery)
    summary = check_stream(before, raw, after, views, inference, camera_restarted=role == CAMERA)
    if role != ESTIMATOR:
        if role == CAMERA and interval:
            evidence = verify_camera_outage(console, log, baseline, interval[1], recovery, raw[0])
        if role == VIEWER and interval:
            evidence = verify_viewer_outage(console, log, before, interval, recovery, raw[0])
        if role == STATE_MANAGER:
            evidence = verify_pipeline_progress(console, log, before, interval, raw[0], live=inference is not None)
        verify_camera_samples(console, log, raw, views, inference, recovery)
        published = [
            f for n, event, f in frames(latest(console, log, "FRAME")) if event == "FRAME" and n > recovery.full
        ]
        assert len(published) == 2 and all(
            f.camera_epoch == raw[0].camera_epoch and f.estimator_epoch == 0 for f in published
        ), published
        assert raw[1].sequence < published[0].sequence < published[1].sequence, published
        if sensor is not None:
            verify_imx708(console, log, sensor, baseline[0], recovery.request)
            evidence += f"IMX708 reopened on Sensor PID {sensor}, "
        if screen is not None:
            evidence += verify_screen(console, log, screen, baseline, recovery, after[0])
        evidence += f"matched video and pose publications, frames {published[0].sequence} to {published[1].sequence}, "
    return evidence + summary
