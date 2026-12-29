# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Shared standalone OpenSOVD scenario for local Linux and a fresh QNX guest."""

import json
import signal
import stat

from generate_manifests import SERVICE_TEMPLATE
from tests.restart import RestartScenario

RESOURCE = "/sovd/v1/apps/vision/data/pipeline.status"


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
    log = directory / "observer.log"
    socket = directory / "private/vision.sock"
    logging = demo.logging_path("vision_diagnostics")
    target.write(logging, (runfiles / "apps/vision_diagnostics/logging.json").read_text())
    observer = target.start(
        [str(executables["vision_diagnostics"]), str(demo.configs["vision_diagnostics"]), str(socket.parent)],
        log,
        env={"MW_LOG_CONFIG_FILE": str(logging)},
    )
    demo.processes["vision_diagnostics"] = observer
    try:
        demo.wait_for(lambda: stat.S_ISSOCK(file_mode(socket)), "local socket created before any provider starts")
        assert stat.S_IMODE(file_mode(socket.parent)) == 0o700
        check_pipeline(demo, lambda path, method: request(socket, path, method))
        observer.send_signal(signal.SIGTERM)
        exit_code = observer.wait(timeout=5)
        assert exit_code == 0, exit_code
        del demo.processes["vision_diagnostics"]
        assert not file_mode(socket.parent)
        lines = demo.lines(log)
        for service in ("Camera", "Pose"):
            assert sum(line.rstrip().endswith(f" SUBSCRIBED {service} {observer.pid}") for line in lines) == 1, lines
        before = len(demo.viewer_records("OVERLAY"))
        demo.wait_for(lambda: demo.overlay_after(before), "vision continues after diagnostics exits")
    finally:
        if observer.poll() is None:
            observer.send_signal(signal.SIGKILL)
            observer.wait(timeout=5)
        demo.close()
        print("\n".join(demo.lines(log)))


def check_pipeline(demo, request):
    def get(path):
        code, content = request(path, "GET")
        assert code == 200, (code, content)
        return json.loads(content)

    def status():
        result = get(RESOURCE)
        assert result["id"] == "pipeline.status"
        data = result["data"]
        assert set(data) == {"camera", "pose"}
        camera, pose = data["camera"], data["pose"]
        if camera is not None:
            assert set(camera) == {"epoch", "sequence", "age_ms"}
            assert isinstance(camera["epoch"], str) and isinstance(camera["sequence"], str)
            assert 0 <= camera["age_ms"] < 1000
        if pose is not None:
            assert camera is not None
            assert set(pose) == {"estimator_epoch", "sequence", "age_ms", "inference_us"}
            assert isinstance(pose["estimator_epoch"], str) and isinstance(pose["sequence"], str)
            assert int(pose["sequence"]) <= int(camera["sequence"])
            assert 0 <= pose["age_ms"] < 1000
            assert pose["inference_us"] > 0
        return camera, pose

    # Separate connections also check that the listener rearms after the first accept.
    assert [app["id"] for app in get("/sovd/v1/apps")["items"]] == ["vision"]
    assert status() == (None, None)
    schema = get(RESOURCE + "?include-schema=true")["schema"]
    assert set(schema["properties"]["data"]["properties"]) == {"camera", "pose"}
    code, content = request(RESOURCE, "PUT")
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
