# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Compare local or host OpenSOVD reads with the Pi's MoveNet records over UART."""

from contextlib import contextmanager
from ipaddress import IPv4Address
import json
from pathlib import Path
import re
import shlex
import time
from typing import NamedTuple

from apps.sovd_client.http_client import read_status
from tests.lifecycle import ESTIMATOR
from tests.qnx.guest_target import check_users
from tests.qnx.pi5_recovery import frames, pose_baseline, verify_recovery
from tests.qnx.sovd_client import curl_command
from tests.support.sovd import RESOURCE, pipeline_status

BIN = "/opt/score-vision/lifecycle/bin"
SOCKET = Path("/var/score-vision/diagnostics/private/vision.sock")
PUBLISHER = "vision_diagnostics"
GATEWAY = "sovd_gateway"


class Reading(NamedTuple):
    camera: int
    frame: int
    estimator: int
    pose: int


def process(console, role, identity):
    output = console.shell(f"pidin -F '%a %48_ %n' | grep '/{role} *$' | head -n 2")
    rows = re.findall(rf"^ *([1-9]\d*) +(\w+) +/?{BIN[1:]}/{role} *$", output, re.M)
    assert len(rows) == 1 and rows[0][1] == identity["security_type"], (role, output)
    pid = int(rows[0][0])
    assert pid > 1
    check_users(pid, identity, console.shell(f"pidin -p {pid} users"))
    return pid


def ethernet_address(console):
    output = console.shell("ifconfig cgem0")
    addresses = re.findall(r"^\s*inet +([0-9.]+) +netmask ", output, re.M)
    if len(addresses) != 1:
        raise ValueError("expected one cgem0 IPv4 address")
    address = IPv4Address(addresses[0])
    if address.is_loopback or address.is_unspecified or address.is_multicast:
        raise ValueError("expected a unicast Ethernet address")
    return str(address)


@contextmanager
def running(console, role, identity, host=None):
    mode = "gateway" if role == GATEWAY else "diagnostics"
    if host:
        mode = f"http {host}"
    log = f"/var/score-vision/{role}.log"
    console.shell(f"{BIN}/start-sovd {mode} </dev/null >{log} 2>&1 & {role}_job=$!")
    console.shell(f"waitfor {log} 3 && sleep 1")
    pid = process(console, role, identity)
    try:
        # The launcher may fork before the service has discovered its providers.
        deadline = time.monotonic() + 6
        expected = 1 if role == GATEWAY else 2
        while time.monotonic() < deadline:
            output = console.shell(f"grep ' SUBSCRIBED ' {log} | head -n 3")
            if len(re.findall(rf" SUBSCRIBED \w+ {pid}\b", output)) == expected:
                break
            time.sleep(0.2)
        else:
            raise TimeoutError(f"{role} did not subscribe: {output}")
        yield pid
    finally:
        # Match the live type and executable again immediately before TERM.
        console.shell(
            f"pidin -p {pid} -F '%a %48_ %n' | grep -Eq '^[ ]*{pid} +{identity['security_type']} +/?{BIN[1:]}/{role} *$' "
            f'&& kill -TERM {pid} && wait "${role}_job"'
        )


def local_status(console, scenario):
    identity = scenario.identities[GATEWAY]
    credentials = f"{identity['uid']}:{identity['gid']}"
    command = shlex.join(["on", "-T", identity["security_type"], "-u", credentials, *curl_command(SOCKET, RESOURCE)])
    # Keep tty echo and job notifications out of the JSON body.
    output = console.shell(r"printf '\nSOVD_%s\n' BEGIN && " + command + " && echo")
    match = re.search(r"^SOVD_BEGIN\n(.*?)\n200\n", output, re.M | re.S)
    assert match, output
    return json.loads(match[1])


def reading(console, scenario, host=None):
    status = read_status(host, 8080) if host else local_status(console, scenario)
    camera, pose = pipeline_status(status)
    assert camera and pose, (camera, pose)
    if host:
        print("Host HTTP 200", json.dumps(status["data"]), flush=True)
    epoch, sequence = int(camera["epoch"]), int(camera["sequence"])
    estimator, source = int(pose["estimator_epoch"]), int(pose["sequence"])
    assert min(epoch, sequence, estimator, source) > 0
    records = frames(
        console.shell(
            f"grep -nE ' FRAME {epoch} {sequence} 0( |$)| POSE {epoch} {source} {estimator}( |$)' {scenario.log} | head -n 3"
        )
    )
    assert sorted((event, frame) for _, event, frame in records) == [
        ("FRAME", (epoch, sequence, 0)),
        ("POSE", (epoch, source, estimator)),
    ], records
    return Reading(epoch, sequence, estimator, source)


def verify_sovd(console, manager, initial, inspect, fault, *, http=False):
    baseline = pose_baseline(console, initial.log)[2]
    console.shell("test ! -e /var/score-vision/diagnostics && waitfor /dev/socket 5")
    host = ethernet_address(console) if http else None
    identities = initial.identities
    with (
        running(console, PUBLISHER, identities[PUBLISHER]) as publisher,
        running(console, GATEWAY, identities[GATEWAY], host) as gateway,
    ):
        if not host:
            console.shell(f"waitfor {SOCKET} 5")
        first = reading(console, initial, host)
        assert first.camera == baseline.camera_epoch and first.estimator == baseline.estimator_epoch
        assert first.pose > baseline.sequence
        current = inspect(previous=initial)
        transport = "Host HTTP over cgem0" if host else "Local SOVD"
        result = f"{transport}, publisher {publisher}, gateway {gateway}"
        if fault:
            evidence = verify_recovery(console, manager, current, "movenet-headless", *fault)
            current = inspect(previous=current, replaced=(ESTIMATOR,))
            result += f"\nEstimator SIGKILL, {evidence}"
        else:
            time.sleep(1)
        second = reading(console, current, host)
        assert second.camera == first.camera and (second.estimator != first.estimator) == bool(fault), (first, second)
        assert second.frame > first.frame and second.pose > first.pose, (first, second)
        for role, pid, services in ((PUBLISHER, publisher, ["Camera", "Pose"]), (GATEWAY, gateway, ["PipelineStatus"])):
            assert process(console, role, identities[role]) == pid
            output = console.shell(f"grep ' SUBSCRIBED ' /var/score-vision/{role}.log | head -n 3")
            assert sorted(re.findall(r" SUBSCRIBED (\w+) (\d+)", output)) == [(s, str(pid)) for s in services], output
    console.shell(f"test ! -e {SOCKET.parent}")
    stopped = pose_baseline(console, current.log)[2]
    inspect(previous=current)
    final = pose_baseline(console, current.log)[2]
    assert (final.camera_epoch, final.estimator_epoch) == (second.camera, second.estimator)
    assert final.sequence > stopped.sequence >= second.pose
    return (
        result
        + f"\nSOVD camera {first.frame} to {second.frame}, pose {first.pose} to {second.pose}, continued to {final.sequence}"
    )
