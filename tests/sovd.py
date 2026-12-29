# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Shared standalone OpenSOVD scenario for local Linux and a fresh QNX guest."""

import json
import signal
import stat

from generate_manifests import SERVICE_TEMPLATE
from tests.restart import RestartScenario
from tests.support.sovd import RESOURCE, pipeline_status


def verify_diagnostics(target, executables, directory, runfiles, service_ids, request, file_mode):
    demo = RestartScenario(
        target,
        executables,
        directory,
        SERVICE_TEMPLATE,
        runfiles / "deploy/lifecycle/standalone_logging",
        service_ids,
        diagnostics=True,
    )
    try:
        check_pipeline(demo, request, file_mode)
    finally:
        demo.close()
        for role in ("vision_diagnostics", "sovd_gateway"):
            for log in demo.logs[role]:
                print("\n".join(demo.lines(log)))


def check_pipeline(demo, request, file_mode):
    def start_gateway(directory):
        socket = directory / "vision.sock"
        demo.start("sovd_gateway", directory)
        demo.wait_for(lambda: stat.S_ISSOCK(file_mode(socket)), "gateway creates a local socket")
        assert stat.S_IMODE(file_mode(directory)) == 0o700
        return socket

    def subscriptions(role, *services):
        lines = demo.lines(demo.logs[role][-1])
        pid = demo.processes[role].pid
        for service in services:
            assert sum(line.rstrip().endswith(f" SUBSCRIBED {service} {pid}") for line in lines) == 1, lines

    def stop(role):
        process = demo.processes[role]
        process.send_signal(signal.SIGTERM)
        exit_code = process.wait(timeout=5)
        assert exit_code == 0, exit_code
        del demo.processes[role]

    socket = start_gateway(demo.directory / "private")

    def get(path):
        code, content = request(socket, path, "GET")
        assert code == 200, (code, content)
        return json.loads(content)

    def status():
        return pipeline_status(get(RESOURCE))

    # Separate connections also check that the listener rearms after the first accept.
    assert [app["id"] for app in get("/sovd/v1/apps")["items"]] == ["vision"]
    assert status() == (None, None)
    schema = get(RESOURCE + "?include-schema=true")["schema"]
    assert set(schema["properties"]["data"]["properties"]) == {"camera", "pose"}
    code, content = request(socket, RESOURCE, "PUT")
    assert code == 405, (code, content)

    def active():
        camera, pose = status()
        return pose and (camera, pose)

    def published(camera, pose):
        epoch = int(camera["epoch"])
        frame = (epoch, int(camera["sequence"]), 0)
        result = (epoch, int(pose["sequence"]), int(pose["estimator_epoch"]))
        return frame in demo.records(demo.logs["camera_provider"][-1], "FRAME") and result in demo.records(
            demo.logs["pose_estimator"][-1], "POSE"
        )

    demo.start("vision_diagnostics")
    demo.start("pose_viewer")
    demo.start("pose_estimator")
    demo.start("camera_provider")
    first = demo.wait_for(active, "live snapshot")
    demo.wait_for(lambda: published(*first), "reported IDs match Camera and Pose publication records")
    demo.wait_for(lambda: demo.overlay_after(0), "viewer receives the same streams alongside diagnostics")
    demo.kill("pose_estimator")

    def camera_only():
        camera, pose = status()
        return camera and not pose and int(camera["sequence"]) > int(first[0]["sequence"])

    demo.wait_for(camera_only, "pose expires while camera advances")
    demo.start("pose_estimator")
    second = demo.wait_for(active, "estimator resumes")
    assert second[0]["epoch"] == first[0]["epoch"]
    assert second[1]["estimator_epoch"] != first[1]["estimator_epoch"]
    demo.wait_for(lambda: published(*second), "replacement estimator IDs match")
    demo.kill("camera_provider")
    demo.wait_for(lambda: status() == (None, None), "camera outage clears both samples")
    demo.start("camera_provider")
    third = demo.wait_for(active, "camera resumes")
    assert third[0]["epoch"] != second[0]["epoch"]
    assert third[1]["estimator_epoch"] == second[1]["estimator_epoch"]
    demo.wait_for(lambda: published(*third), "replacement camera IDs match")
    demo.wait_for(
        lambda: demo.overlay_after(0, lambda frame: frame.camera_epoch == int(third[0]["epoch"])),
        "viewer recovers alongside diagnostics",
    )

    subscriptions("vision_diagnostics", "Camera", "Pose")
    demo.kill("vision_diagnostics")
    demo.wait_for(lambda: status() == (None, None), "gateway expires cached samples without a publisher")
    demo.start("vision_diagnostics")

    def advanced(previous):
        current = active()
        if not current:
            return None
        camera, pose = current
        assert camera["epoch"] == previous[0]["epoch"]
        assert pose["estimator_epoch"] == previous[1]["estimator_epoch"]
        return current if int(pose["sequence"]) > int(previous[1]["sequence"]) else None

    fourth = demo.wait_for(lambda: advanced(third), "existing gateway recovers after diagnostics SIGKILL")
    demo.wait_for(lambda: published(*fourth), "recovered diagnostics match both publishers")
    subscriptions("sovd_gateway", "PipelineStatus")
    demo.kill("sovd_gateway")
    # SIGKILL leaves a socket behind. Never reuse that directory.
    socket = start_gateway(demo.directory / "replacement")
    fifth = demo.wait_for(lambda: advanced(fourth), "replacement gateway receives new PipelineStatus events")
    demo.wait_for(lambda: published(*fifth), "replacement gateway matches both publishers")

    subscriptions("vision_diagnostics", "Camera", "Pose")
    subscriptions("sovd_gateway", "PipelineStatus")
    stop("sovd_gateway")
    assert not file_mode(socket.parent)
    stop("vision_diagnostics")
    before = len(demo.viewer_records("OVERLAY"))
    demo.wait_for(lambda: demo.overlay_after(before), "vision continues after diagnostics exits")
