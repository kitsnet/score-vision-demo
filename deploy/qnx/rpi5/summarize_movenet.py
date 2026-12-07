"""Summarize MoveNet timing and frame counters from one uninterrupted Pi 5 run."""

import argparse
import json
import math
import re
from collections import Counter
from pathlib import Path
from statistics import median

RECORDS = {
    "MOVENET_LOAD_NS": 4,
    "MOVENET_FIRST_NS": 4,
    "MOVENET_FRAME_NS": 10,
    "SCREEN_POST_NS": 5,
    "VIEW_HISTORY": 4,
    "IMX708_STATS": 10,
    "SCREEN_STATS": 7,
}
PATTERN = re.compile(r"\b(" + "|".join(RECORDS) + r")\s+([^\r\n]+)")


def latency_ms(samples):
    ordered = sorted(samples)
    if not ordered:
        return None
    return {
        "samples": len(ordered),
        "median_ms": median(ordered) / 1e6,
        "p95_ms": ordered[math.ceil(0.95 * len(ordered)) - 1] / 1e6,
    }


def rates(rows, stages):
    elapsed = sum(row[0] for row in rows)
    if not elapsed:
        return None
    return {
        "one_core_percent": 100 * sum(row[1] for row in rows) / elapsed,
        **{name: 1000 * sum(row[index] for row in rows) / elapsed for name, index in stages.items()},
    }


def summarize(lines, warmup):
    records = {name: [] for name in RECORDS}
    for line in lines:
        match = PATTERN.search(line)
        if not match:
            continue
        name, fields = match.groups()
        values = fields.split()[-RECORDS[name] :]
        try:
            if name in ("IMX708_STATS", "SCREEN_STATS"):
                row = [int(values[0]), float(values[1]), *map(int, values[2:])]
            else:
                row = list(map(int, values))
        except (ValueError, IndexError):
            continue
        if len(row) == RECORDS[name]:
            records[name].append(row)

    frames = records["MOVENET_FRAME_NS"]
    if len({row[0] for row in frames}) != 1 or len(frames) <= warmup:
        raise ValueError("Provide one estimator epoch with more frame records than the warm-up count")
    frames.sort(key=lambda row: row[5])
    frames = frames[warmup:]
    first_start = frames[0][5]
    last_end = frames[-1][5] + sum(frames[-1][6:9])
    posts = [row for row in records["SCREEN_POST_NS"] if first_start <= row[-1] <= last_end]
    sequence_regressions = sum(
        previous[0] == current[0] and previous[1] >= current[1] for previous, current in zip(posts, posts[1:])
    )
    loads = [
        {"pid": pid, "long_edge": edge, "threads": threads, "ms": duration / 1e6}
        for pid, edge, threads, duration in records["MOVENET_LOAD_NS"]
    ]
    first = [
        {"estimator_epoch": epoch, "total_ms": (pre + invoke + post) / 1e6, "invoke_ms": invoke / 1e6}
        for epoch, pre, invoke, post in records["MOVENET_FIRST_NS"]
    ]
    history = records["VIEW_HISTORY"]
    return {
        "model_loads": loads,
        "first_inference": first,
        "inferences_per_second": len(frames) * 1e9 / (last_end - first_start),
        "preprocess": latency_ms(row[6] for row in frames),
        "invoke": latency_ms(row[7] for row in frames),
        "postprocess": latency_ms(row[8] for row in frames),
        "capture_to_pose": latency_ms(row[9] - row[4] for row in frames if row[9]),
        "pose_publication_failures": sum(row[9] == 0 for row in frames),
        "detections_by_person_count": dict(sorted(Counter(row[3] for row in frames).items())),
        "capture_to_screen_post": latency_ms(row[4] - row[3] for row in posts),
        "capture_to_raw_post": latency_ms(row[4] - row[3] for row in posts if row[2] == 0),
        "capture_to_overlay_post": latency_ms(row[4] - row[3] for row in posts if row[2] != 0),
        "screen_sequence_regressions": sequence_regressions,
        "viewer_history": dict(zip(("retained", "evicted", "unavailable", "past_playhead"), map(sum, zip(*history))))
        or None,
        "camera": rates(records["IMX708_STATS"], {"received_fps": 2, "published_fps": 8}),
        "viewer": rates(records["SCREEN_STATS"], {"rendered_fps": 2, "posted_fps": 3}),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("log", type=Path)
    parser.add_argument("--warmup", type=int, default=10, help="discard this many initial frame timing samples")
    args = parser.parse_args()
    if args.warmup < 0:
        parser.error("--warmup must be nonnegative")
    try:
        with args.log.open(errors="replace") as log:
            summary = summarize(log, args.warmup)
    except ValueError as error:
        parser.error(str(error))
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
