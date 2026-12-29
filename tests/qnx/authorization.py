# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Exercise deployment authorization with a test-only QNX probe."""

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
    def __init__(self, guest, identities, executable, *, packaged=False):
        self.guest = guest
        self.identities = identities
        self.binary = executable if packaged else PROBE_DIR / "authorization_probe"
        self.logging_config = PROBE_DIR / "logging.json"
        guest.command(f"mkdir -m 755 {PROBE_DIR}")
        if not packaged:
            guest.sftp.put(str(executable), str(self.binary))
            guest.command(f"chmod 555 {self.binary}")
        guest.write(self.logging_config, json.dumps({"appId": "AUTH", "logMode": "kConsole", "logLevel": "kWarn"}))

    def command(self, role, operation, argument, service="-", *, security_type=None):
        identity = self.identities[role].copy()
        if security_type is not None:
            identity["security_type"] = security_type
        uid, gid, probe_type = (identity[field] for field in ("uid", "gid", "security_type"))
        argv = [str(self.binary), str(uid), str(gid), operation, str(argument), str(service), probe_type]
        return self.guest.identity_command(argv, identity), (
            f"PROBE_CREDENTIALS {uid} {gid} 0",
            f"PROBE_SECURITY_TYPE {probe_type}",
        )

    def run(self, role, operation, argument, service="-", *, status=0, evidence=(), security_type=None):
        argv, credentials = self.command(role, operation, argument, service, security_type=security_type)
        command = f"cd /var/score-vision && MW_LOG_CONFIG_FILE={self.logging_config} {shlex.join(argv)} 2>&1"
        result, output, errors = self.guest.command_result(command)
        log = output + errors
        assert result == status, (argv, result, log)
        assert all(line in log.splitlines() for line in credentials), log
        for line in evidence:
            assert line.search(log) if isinstance(line, re.Pattern) else line in log, log
        print(f"PASS: {role} {operation} {argument} {service}, status {result}\n{log.strip()}", flush=True)

    def security_policy(self, phase, role="camera_provider"):
        development = "vision_development_t"
        unrelated_path = "/dev/vision-secpol-probe"
        self.run(
            role,
            "attach",
            unrelated_path,
            security_type=development,
            evidence=(f"SECPOL_RESULT attach {unrelated_path} OK",),
        )
        self.run(
            role,
            "attach",
            unrelated_path,
            status=3,
            evidence=(re.compile(r"SECPOL_RESULT attach .* (Operation not permitted|Permission denied)"),),
        )
        self.run(
            role,
            "transition",
            development,
            status=3,
            evidence=(f"SECPOL_RESULT transition {development} Operation not permitted",),
        )

        argv, credentials = self.command(role, "channel-server", "-", security_type=development)
        log = PROBE_DIR / f"channel-server-{phase}.log"
        ready = re.compile(r"^PROBE_CHANNEL (\d+) (\d+)$", re.MULTILINE)
        with self.running_probe(argv, credentials, log, ready) as endpoint:
            pid, chid = map(int, endpoint.groups())
            self.run(
                role, "connect", pid, chid, security_type=development, evidence=(f"SECPOL_RESULT connect {pid} OK",)
            )
            self.run(
                role,
                "connect",
                pid,
                chid,
                status=3,
                evidence=(re.compile(rf"SECPOL_RESULT connect {pid} (Operation not permitted|Permission denied)"),),
            )

    def logging_endpoints(self):
        for role, path in (
            ("camera_provider", "/mw_com/message_passing/logging.datarouter_recv"),
            ("datarouter", "/mw_com/message_passing/LoLa_vision_probe"),
        ):
            self.run(
                role,
                "attach",
                path,
                status=3,
                evidence=(re.compile(r"SECPOL_RESULT attach .* (Operation not permitted|Permission denied)"),),
            )

    def filesystem(self, scenario, manager_pid):
        viewer = "pose_viewer"
        self.run(viewer, "create", scenario.output.with_name("probe.tmp"), evidence=("UNIX_ALLOWED create",))
        self.run(viewer, "signal", scenario.latest_pids()[viewer], evidence=("UNIX_ALLOWED signal",))
        for role in self.identities:
            if role in ("vision_diagnostics", "sovd_gateway"):
                continue  # Only present in the separate SOVD image.
            for path in (
                ETC / "launch_manager_config.bin",
                ETC / "logging" / f"{role}.json",
                scenario.directory / "launch_manager.pid",
            ):
                self.run(role, "write", path, status=3, evidence=("UNIX_ERROR write",))
            if role != "datarouter":
                self.run(role, "write", ETC / f"{role}.json", status=3, evidence=("UNIX_ERROR write",))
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
        for service, role in (
            ("Camera", "vision_state_manager"),
            ("Pose", "camera_provider"),
            ("Status", "pose_estimator"),
        ):
            self.run(
                role,
                "receive",
                ETC / "pose_viewer.json",
                service,
                status=3,
                evidence=(f"DISCOVERED {service}", CANNOT_OPEN_SHM, f"PROXY_REJECTED {service}"),
            )
        self.run("pose_viewer", "receive", ETC / "pose_viewer.json", "Status", evidence=("RECEIVED Status",))

    @contextmanager
    def running_probe(self, argv, credentials, log, ready):
        process = self.guest.start(argv, log, env={"MW_LOG_CONFIG_FILE": str(self.logging_config)})
        pid = None
        try:
            deadline = time.monotonic() + 15
            while time.monotonic() < deadline:
                output = (self.guest.read(log) or b"").decode(errors="replace")
                record = ready.search(output)
                if record:
                    pid = int(record[1])
                    assert all(line in output for line in credentials), output
                    yield record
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

    @contextmanager
    def offer(self, role, manifest, service):
        argv, credentials = self.command(role, "offer", manifest, service)
        log = PROBE_DIR / f"{service}-{role}.log"
        ready = re.compile(rf"^OFFERED {service} (\d+)$", re.MULTILINE)
        with self.running_probe(argv, credentials, log, ready):
            print(f"Observed {role} offer of isolated {service} as {credentials}", flush=True)
            yield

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
