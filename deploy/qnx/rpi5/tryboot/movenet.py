# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Observe the managed IMX708 pipeline and stop its QNX services in dependency order."""

import re
import time

from deploy.qnx.rpi5.summarize_movenet import parse_records

SERVICES = (
    ("rpi5_sensor_t", "usr/bin/sensor"),
    ("rpi5_i2c4_run_t", "sbin/i2c-dwc-rpi5"),
    ("rpi5_i2c6_run_t", "sbin/i2c-dwc-rpi5"),
    ("rpi5_screen_t", "sbin/screen"),
    ("rpi5_drm_t", "sbin/drm-rpi5"),
)


def observe(console):
    report = console.shell("cd /var/score-vision")
    samples = []
    for index in range(2):
        if index:
            time.sleep(15)
        # Read only one line per stream. Long UART bursts interfere with scheduling.
        sample = console.shell(
            """for event in ' FRAME ' ' MOVENET_FRAME_NS ' ' (RAW|OVERLAY) ' ' SCREEN_POST_NS '; do """
            'grep -E "$event" lifecycle.log | tail -n 1; done'
        )
        samples.append(sample)
        report += sample
    report += console.shell(
        "grep -E 'IMX708_(STARTED|LAYOUT|STATS)|MOVENET_(LOAD|FIRST)_NS|SCREEN_(READY|STATS)' lifecycle.log | tail -n 24"
    )
    return report, samples


def check(report, samples, headless):
    if not re.search(r"IMX708_STARTED \d+ 1536 864 30(?:\.0+)?\s", report) or not re.search(
        r"IMX708_LAYOUT y_stride uv_stride uv_offset \d+ \d+ \d+", report
    ):
        raise ValueError("missing IMX708 capture mode or NV12 layout")
    records = parse_records(report.splitlines())
    loads = records["MOVENET_LOAD_NS"]
    first = records["MOVENET_FIRST_NS"]
    if len(loads) != 1 or loads[0][1:3] != [192, 1] or len(first) != 1:
        raise ValueError("expected one MoveNet load at 192 pixels, one thread and a first inference")
    screen = re.search(r"SCREEN_READY display_w display_h buffer_w buffer_h ([1-9]\d*) ([1-9]\d*) 768 432\b", report)
    if not headless and not screen:
        raise ValueError("Screen did not open an attached display with 768x432 buffers")

    progress = []
    posts = []
    camera = None
    counts = []
    for sample in samples:
        data = parse_records(sample.splitlines())
        frames = data["MOVENET_FRAME_NS"]
        if len(frames) != 1 or not frames[0][9]:
            raise ValueError("missing successful MoveNet publication")
        estimator, source, sequence, people, capture, start, _, _, _, published = frames[0]
        if not (
            estimator == first[0][0]
            and source > 0
            and estimator > 0
            and people >= 0
            and 0 < capture <= start < published
        ):
            raise ValueError("invalid inference timing or estimator epoch")
        if camera is not None and camera != source:
            raise ValueError("camera epoch changed")
        camera = source
        counts.append(people)
        frame = re.search(r"CAM DIAG .*? FRAME (\d+) (\d+) ", sample)
        view = re.search(r"VIEW DIAG .*? (RAW|OVERLAY) (\d+) (\d+) (\d+)", sample)
        if (
            not frame
            or not view
            or int(frame[1]) != source
            or int(view[2]) != source
            or int(view[4]) != (estimator if view[1] == "OVERLAY" else 0)
        ):
            raise ValueError("missing camera or viewer progress in the MoveNet stream")
        progress.append((int(frame[2]), sequence, int(view[3]), capture, published))
        rows = data["SCREEN_POST_NS"]
        if len(rows) == 1:
            epoch, seq, pose, captured, posted, _ = rows[0]
            if epoch == source and pose in (0, estimator) and 0 < captured <= posted:
                posts.append((seq, posted))
    if len(progress) != 2:
        raise ValueError("expected two progress samples")
    initial, final = progress
    if any(b <= a for a, b in zip(initial, final)):
        raise ValueError("camera, inference or viewer stalled")
    display = "no confirmed Screen progress"
    if screen and len(posts) == 2 and all(b > a for a, b in zip(*posts)):
        display = f"Screen {screen[1]}x{screen[2]} posts {posts[0][0]} to {posts[1][0]}"
    elif not headless:
        raise ValueError("Screen posts missing or stalled")
    if headless:
        display += " (headless, HDMI unverified)"
    return (
        f"IMX708 {initial[0]} to {final[0]}, MoveNet {initial[1]} to {final[1]}, "
        f"viewer {initial[2]} to {final[2]}, people in samples {counts}, {display}"
    )


def processes(console):
    output = console.shell("pidin -F '%a %48_ %n' | grep rpi5_")
    rows = re.findall(r"^\s*([1-9]\d*)\s+(rpi5_\w+)\s+/?(\S+)", output, re.M)
    if not rows:
        raise RuntimeError("no board process types in pidin output")
    return rows


def stop(console):
    # Require exactly one instance of each expected runtime type and executable.
    for service, path in SERVICES:
        matches = [(pid, name) for pid, role, name in processes(console) if role == service]
        if len(matches) != 1 or matches[0][1] != path:
            raise RuntimeError(f"expected one {service} running {path}, got {matches}")
        pid = matches[0][0]
        console.shell(
            f"kill -TERM {pid} && (n=0; while kill -0 {pid} 2>/dev/null; do "
            'test "$n" -lt 15 || exit 1; sleep 1; n=$((n+1)); done)',
            20,
        )
    if any(role in dict(SERVICES) for _, role, _ in processes(console)):
        raise RuntimeError("multimedia service still running")
    console.shell(
        "test ! -e /dev/sensor && test ! -e /dev/i2c4 && test ! -e /dev/i2c6 && "
        "test ! -e /dev/screen/command && test ! -e /dev/dri/card0 && test ! -e /dev/dri/card1"
    )
    print("Sensor, I2C4, I2C6, Screen and DRM stopped", flush=True)
