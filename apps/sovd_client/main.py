# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Read vision pipeline status from an OpenSOVD development gateway."""

import argparse
from http.client import HTTPException
from ipaddress import IPv4Address
import json
import sys
import time

from apps.sovd_client.http_client import read_status


def identifier(value):
    if isinstance(value, str) and value.isascii() and value.isdecimal() and 0 < int(value) < 2**64:
        return int(value)
    raise ValueError("invalid pipeline identifier")


def metric(value, limit=2**64):
    if type(value) is int and 0 <= value < limit:
        return value
    raise ValueError("invalid pipeline metric")


def describe(result, epochs):
    """Keep the last observed epochs across outages, never the old sample data."""
    if result["id"] != "pipeline.status":
        raise ValueError("unexpected resource")
    camera, pose = result["data"]["camera"], result["data"]["pose"]
    if camera is None:
        if pose is not None:
            raise ValueError("pose without camera")
        return "NO SAMPLES", epochs

    camera_epoch = identifier(camera["epoch"])
    frame = identifier(camera["sequence"])
    camera_age = metric(camera["age_ms"], 1000)
    line = f"camera {frame:>7}  {camera_age:>3} ms"
    estimator_epoch = epochs[1]
    if pose is None:
        line = f"CAMERA ONLY  {line}"
    else:
        estimator_epoch = identifier(pose["estimator_epoch"])
        source = identifier(pose["sequence"])
        age = metric(pose["age_ms"], 1000)
        duration = metric(pose["inference_us"]) / 1000
        if source > frame:
            raise ValueError("pose ahead of camera")
        line = f"LIVE         {line}  |  pose {source:>7}  {age:>3} ms  |  inference {duration:.2f} ms"

    current = (camera_epoch, estimator_epoch)
    for name, previous, new in zip(("camera", "estimator"), epochs, current):
        if previous is not None and new != previous:
            line += f"  |  {name} restarted"
    return line, current


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--host", type=IPv4Address, default="127.0.0.1", help="gateway IPv4 address (default 127.0.0.1)"
    )
    parser.add_argument("--port", type=int, default=8080, help="gateway TCP port (default 8080)")
    parser.add_argument("--watch", action="store_true", help="poll every half second and retry on disconnect")
    parser.add_argument("--json", action="store_true", help="print the complete OpenSOVD resource, one per line")
    args = parser.parse_args()
    if not 1 <= args.port <= 65535:
        parser.error("port must be in 1..65535")

    epochs = (None, None)
    while True:
        try:
            result = read_status(str(args.host), args.port)
            line, epochs = describe(result, epochs)
        except (OSError, HTTPException, ValueError, KeyError, TypeError) as error:
            print(f"{time.strftime('%H:%M:%S')}  READ FAILED  {error}", file=sys.stderr)
            if not args.watch:
                return 1
        else:
            print(json.dumps(result) if args.json else time.strftime("%H:%M:%S  ") + line, flush=True)
            if not args.watch:
                return 0
        time.sleep(0.5)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyboardInterrupt, BrokenPipeError):
        pass
