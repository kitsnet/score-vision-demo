"""Exercise deployment authorization with an externally staged QNX probe."""

from contextlib import contextmanager
import json
from pathlib import Path
import re
import shlex
import signal
import time

ETC = Path("/opt/score-vision/lifecycle/etc")
PROBE_DIR = Path("/tmp_discovery/vision-authorization")
# Dedicated deterministic service IDs outside the managed and standalone ranges.
ISOLATED_SERVICES = {"Camera": 50004, "Pose": 50005}
CANNOT_OPEN_SHM = re.compile(r"Could not open Shared Memory [^\n]*[Pp]ermission denied")


class Authorization:
    def __init__(self, guest, identities, executable):
        self.guest = guest
        self.identities = identities
        self.binary = PROBE_DIR / "authorization_probe"
        guest.command(f"mkdir -m 755 {PROBE_DIR}")
        guest.sftp.put(str(executable), str(self.binary))
        guest.command(f"chmod 555 {self.binary}")

    def command(self, role, operation, argument, service="-"):
        identity = self.identities[role]
        uid, gid = identity["uid"], identity["gid"]
        argv = [str(self.binary), str(uid), str(gid), operation, str(argument), service]
        return self.guest.identity_command(argv, identity), f"PROBE_CREDENTIALS {uid} {gid} 0"

    def run(self, role, operation, argument, service="-", *, status=0, evidence=()):
        argv, credentials = self.command(role, operation, argument, service)
        command = f"cd /var/score-vision && {shlex.join(argv)} 2>&1"
        result, output, errors = self.guest.command_result(command)
        log = output + errors
        assert result == status, (argv, result, log)
        assert credentials in log, log
        for line in evidence:
            assert line.search(log) if isinstance(line, re.Pattern) else line in log, log
        print(f"PASS: {role} {operation} {argument} {service}, status {result}\n{log.strip()}", flush=True)

    def filesystem(self, scenario, manager_pid):
        viewer = "pose_viewer"
        self.run(viewer, "create", scenario.output.with_name("probe.tmp"), evidence=("UNIX_ALLOWED create",))
        self.run(viewer, "signal", scenario.latest_pids()[viewer], evidence=("UNIX_ALLOWED signal",))
        for role in self.identities:
            for path in (
                ETC / "launch_manager_config.bin",
                ETC / f"{role}.json",
                scenario.directory / "launch_manager.pid",
            ):
                self.run(role, "write", path, status=3, evidence=("UNIX_ERROR write",))
            binary = role if role != "vision_control" else "vision_state_manager"
            self.run(role, "write", ETC.parent / "bin" / binary, status=3, evidence=("UNIX_ERROR write",))
            self.run(
                role, "create", scenario.directory / "launch_manager.exit", status=3, evidence=("UNIX_ERROR create",)
            )
            self.run(role, "signal", manager_pid, status=3, evidence=("UNIX_ERROR signal",))
        for role in ("camera_provider", "pose_estimator"):
            self.run(role, "write", scenario.output, status=3, evidence=("UNIX_ERROR write",))
            self.run(role, "unlink", scenario.output, status=3, evidence=("UNIX_ERROR unlink",))
            self.run(role, "signal", scenario.latest_pids()[viewer], status=3, evidence=("UNIX_ERROR signal",))

    def control(self):
        manifest = ETC / "vision_control.json"
        self.run("vision_control", "control", manifest, "read", evidence=("CONTROL_ACTIVE FullVision",))
        for target in ("RawVision", "FullVision", "Off"):
            self.run(
                "camera_provider",
                "control",
                manifest,
                target,
                status=3,
                evidence=(CANNOT_OPEN_SHM, "CONTROL_PROXY_REJECTED"),
            )
        self.run("vision_control", "control", manifest, "read", evidence=("CONTROL_ACTIVE FullVision",))

    def consumer(self):
        for service, role in (("Camera", "vision_state_manager"), ("Pose", "camera_provider")):
            self.run(
                role,
                "receive",
                ETC / "pose_viewer.json",
                service,
                status=3,
                evidence=(f"DISCOVERED {service}", CANNOT_OPEN_SHM, f"PROXY_REJECTED {service}"),
            )

    @contextmanager
    def offer(self, role, manifest, service):
        argv, credentials = self.command(role, "offer", manifest, service)
        log = PROBE_DIR / f"{service}-{role}.log"
        process = self.guest.start(argv, log)
        pid = None
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                output = (self.guest.read(log) or b"").decode(errors="replace")
                offered = re.search(rf"^OFFERED {service} (\d+)$", output, re.MULTILINE)
                if offered:
                    pid = int(offered[1])
                    assert credentials in output, output
                    print(f"Observed {role} offer of isolated {service} as {credentials}", flush=True)
                    yield
                    return
                assert process.poll() is None, output
                time.sleep(0.1)
            raise AssertionError(output)
        finally:
            if pid is not None:
                self.guest.send_signal(pid, signal.SIGTERM)
                assert process.wait(timeout=10) == 0, self.guest.read(log)
            elif process.poll() is None:
                process.send_signal(signal.SIGKILL)
                process.wait(timeout=5)

    def provider(self):
        for service, authorized, unauthorized in (
            ("Camera", "camera_provider", "pose_estimator"),
            ("Pose", "pose_estimator", "camera_provider"),
        ):
            service_id = ISOLATED_SERVICES[service]
            path = f"/tmp_discovery/mw_com_lola/service_discovery/{service_id}"
            self.guest.command(f"mkdir -m 755 {path} && mkdir -m 777 {path}/1")
            data = json.loads(self.guest.read(ETC / "pose_viewer.json"))
            specifier = f"Vision/{service}"
            data["serviceInstances"] = [
                entry for entry in data["serviceInstances"] if entry["instanceSpecifier"] == specifier
            ]
            data["global"]["applicationID"] = service_id
            for entry in data["serviceTypes"]:
                if entry["serviceTypeName"] == f"/{specifier}":
                    entry["bindings"][0]["serviceId"] = service_id
            manifest = PROBE_DIR / f"{service}.json"
            self.guest.write(manifest, json.dumps(data))
            with self.offer(authorized, manifest, service):
                self.run("pose_viewer", "receive", manifest, service, evidence=(f"RECEIVED {service}",))
            # The pinned binding does not authorize OfferService against allowedProvider.
            # A trusted proxy must reject the foreign owner even when opening the object's ACL succeeds.
            with self.offer(unauthorized, manifest, service):
                self.run(
                    "pose_viewer",
                    "receive",
                    manifest,
                    service,
                    status=3,
                    evidence=(
                        f"DISCOVERED {service}",
                        "does not exist in allowedProviders",
                        f"PROXY_REJECTED {service}",
                    ),
                )
