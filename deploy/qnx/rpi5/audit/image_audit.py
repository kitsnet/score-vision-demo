# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Checks on the inventory and regular files extracted from a Pi 5 IFS."""

import posixpath
import re
import struct
import subprocess


def run(*args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{args[0]} exited with status {result.returncode}\n{result.stderr}")
    return result.stdout


class PackedImage:
    """Resolve links in the IFS namespace, never against the host filesystem."""

    def __init__(self, root, entries):
        self.root = root
        self.entries = set(entries)
        # dumpifs -V puts the link target in column 8 and file digest in column 9.
        self.links = {path: row[7] for path, row in entries.items() if row[7]}
        self.files = {path for path, row in entries.items() if not row[7] and len(row) > 8}
        self.scripts = set()
        self.elf_files = set()
        for path in self.files:
            with self.file(path).open("rb") as file:
                header = file.read(4)
                if header.startswith(b"#!"):
                    self.scripts.add(path)
                elif header == b"\x7fELF":
                    self.elf_files.add(path)
        self.executables = {path for path in self.elf_files | self.scripts if int(entries[path][2], 8) & 0o111}

    def file(self, path):
        if path not in self.files:
            raise ValueError(f"{path}: missing regular file in image")
        return self.root / path.lstrip("/")

    def resolve(self, path):
        seen = set()
        while path in self.links:
            if path in seen:
                raise ValueError(f"Symbolic link loop at {path}")
            seen.add(path)
            path = posixpath.normpath(posixpath.join(posixpath.dirname(path), self.links[path]))
        return path if path in self.entries else None


def check_bootstrap_signature(file):
    data = file.read_bytes()
    if len(data) < 64 or data[:6] != b"\x7fELF\x02\x01":
        raise ValueError(f"{file}: expected a little-endian ELF64 bootstrap")
    entry, table_offset = struct.unpack_from("<QQ", data, 24)
    entry_size, count = struct.unpack_from("<HH", data, 54)
    program_header = struct.Struct("<IIQQQQQQ")
    if entry_size != program_header.size or table_offset + count * entry_size > len(data):
        raise ValueError(f"{file}: invalid bootstrap program header table")

    # The AArch64 BSP reads its 16-byte ifs_bootstrap_head before e_entry.
    signature_address = entry - 16
    for index in range(count):
        kind, _, offset, vaddr, _, size, _, _ = program_header.unpack_from(data, table_offset + index * entry_size)
        relative = signature_address - vaddr
        if kind == 1 and 0 <= relative <= size - 16:  # PT_LOAD
            signature_offset = offset + relative
            if data[signature_offset : signature_offset + 4] == b"DHSB":
                return
    raise ValueError(f"{file}: missing bootstrap signature before the ELF entry point")


def check_authorization_probe(image, required):
    path = "/opt/score-vision/tests/authorization_probe"
    probes = {entry for entry in image.entries if posixpath.basename(entry) == "authorization_probe"}
    if probes != ({path} if required else set()) or (required and path not in image.elf_files & image.executables):
        raise ValueError(f"Unexpected authorization probe configuration: {sorted(probes)}")


def check_sovd(image, required):
    """Keep local diagnostics and its test client confined to the opt-in IFS."""
    root = "/opt/score-vision/lifecycle"
    roles = ("vision_diagnostics", "sovd_gateway")
    binaries = {f"{root}/bin/{role}" for role in roles} | {"/proc/boot/curl"}
    launcher = f"{root}/bin/start-sovd"
    configs = {f"{root}/etc/{prefix}{role}.json" for role in roles for prefix in ("", "logging/")}
    paths = binaries | configs | {launcher}
    if not required:
        if paths & image.entries:
            raise ValueError(f"Unexpected SOVD files: {sorted(paths & image.entries)}")
        return set()
    for path in sorted(configs):
        image.file(path)
    if launcher not in image.scripts & image.executables or not binaries <= image.elf_files & image.executables:
        raise ValueError("Missing executable SOVD launcher, applications or client")
    return binaries | {"/proc/boot/libcurl.so.12", "/proc/boot/libcares.so.8", "/proc/boot/libssl.so.3"}


def check_policy(image, policy, collection_policy=None, collection_config=None):
    """Check both policy paths, including the baseline passed to secpolgenerate."""
    if (collection_policy is None) != (collection_config is None):
        raise ValueError("Collection requires both a baseline and a configuration")
    if image.file("/proc/boot/secpol.bin").read_bytes() != policy.read_bytes():
        raise ValueError("Packed secpol.bin differs from the compiled policy")
    collection_files = {
        "/proc/boot/secpolgenerate",
        "/proc/boot/secpol-collection.bin",
        "/proc/boot/libsecpol-gen.so.1",
        "/lib/dll/secpol-preload.so",
        "/etc/secpolgenerate-rpi5.cfg",
    }
    if collection_policy:
        for path in sorted(collection_files):
            image.file(path)
        if image.file("/proc/boot/secpol-collection.bin").read_bytes() != collection_policy.read_bytes():
            raise ValueError("Packed secpol-collection.bin differs from the compiled baseline")
        if image.file("/etc/secpolgenerate-rpi5.cfg").read_bytes() != collection_config.read_bytes():
            raise ValueError("Packed collector configuration differs from the selected service configuration")
    else:
        unexpected = sorted(collection_files & image.entries)
        if unexpected:
            raise ValueError(f"Policy collection input in an enforced image: {unexpected}")


def check_hailo(image, hailo, collection, movenet):
    """Check the selected variant even if an entire group of inputs is absent."""
    live = hailo == "live"
    if live and movenet:
        raise ValueError("Live Hailo and MoveNet cannot both be selected")
    if hailo == "probe" and not collection:
        raise ValueError("The Hailo probe requires a diagnostic image")

    # Both estimators install under the same name.
    estimator = image.file("/opt/score-vision/lifecycle/bin/pose_estimator").read_bytes()
    launch = image.file("/opt/score-vision/lifecycle/etc/launch_manager_config.bin").read_bytes()
    if (b"--hailo" in launch) != live or (b"vision-hailo\0" in estimator) != live:
        raise ValueError(f"Hailo launch argument or estimator client disagrees with variant {hailo}")

    for path, expected in (
        ("/bin/hailo_worker", live),
        ("/bin/hailo_supervisor", live),
        ("/bin/hailo_probe", collection and hailo != "none"),
        ("/sbin/hailo8-qnx-pcie-driver", hailo != "none"),
        ("/lib/libhailort.so.4.14.0", hailo != "none"),
    ):
        if expected and path not in image.elf_files:
            raise ValueError(f"{path}: expected a Hailo ELF")
        if not expected and path in image.entries:
            raise ValueError(f"{path}: unexpected Hailo input")
    for path in ("/etc/yolov8s_pose.hef", "/lib/firmware/hailo/hailo8_fw.bin"):
        if hailo != "none":
            image.file(path)
        elif path in image.entries:
            raise ValueError(f"{path}: unexpected Hailo input")


def check_tflite_exports(readelf, library):
    # mkifs keeps the loader's dynamic segment and strips section headers.
    symbols = run(readelf, "--wide", "--use-dynamic", "--syms", library)
    exports = set()
    for line in symbols.splitlines():
        fields = line.split()
        if len(fields) >= 8 and fields[3:6] == ["FUNC", "GLOBAL", "DEFAULT"] and fields[6] != "UND":
            exports.add(fields[7].partition("@")[0])
    for symbol in ("TfLiteModelCreateFromFile", "TfLiteInterpreterCreate", "TfLiteInterpreterInvoke"):
        if symbol not in exports:
            raise ValueError(f"{library}: expected exported {symbol}")


def check_multimedia(image, multimedia, readelf, movenet, extra_elf):
    errors = []
    report = []
    boot = image.file("/proc/boot/startup-script").read_bytes()
    (library_paths,) = set(re.findall(rb"(?:^|\x00)LD_LIBRARY_PATH=([^\x00]+)\x00", boot))
    library_dirs = library_paths.decode("ascii").split(":")
    runtime = {
        path.removeprefix("runtime")
        for package in multimedia["packages"]
        for path in package["files"].values()
        if path.startswith("runtime/")
    }
    runtime.update(
        (
            "/usr/bin/rpi5_screen_probe",
            "/usr/bin/rpi5_camera_probe",
            "/usr/bin/rpi5-probe",
            "/proc/boot/start-multimedia.sh",
            "/sbin/i2c-dwc-rpi5",
            "/etc/config/sensor/sensor-rpi5.conf",
        )
    )
    managed_libraries = {
        "/opt/score-vision/lifecycle/bin/camera_provider": "libcamapi.so.1",
        "/opt/score-vision/lifecycle/bin/pose_viewer": "libscreen.so.1",
    }
    if not extra_elf <= image.elf_files:
        raise ValueError(f"Missing ELF files: {sorted(extra_elf - image.elf_files)}")
    runtime.update(extra_elf)
    runtime.update(managed_libraries)
    tflite = "/usr/lib/libtensorflowlite_c.so"
    model = "/opt/score-vision/lifecycle/etc/movenet-multipose.tflite"
    if movenet:
        runtime.update(
            (
                tflite,
                model,
                "/opt/score-vision/lifecycle/licenses/tensorflow-LICENSE.txt",
                "/opt/score-vision/lifecycle/licenses/movenet-APACHE-2.0.txt",
            )
        )
        if tflite not in image.elf_files:
            raise ValueError(f"{tflite}: expected an ELF library")
        check_tflite_exports(readelf, image.file(tflite))
    elif tflite in image.entries or model in image.entries:
        raise ValueError("Unexpected MoveNet files in an image without MoveNet")
    report.append("Multimedia files and AArch64 ELF dependencies")
    for path in sorted(runtime):
        file = image.file(path)
        report.append(f"  {path}")
        if path in image.elf_files:
            elf = run(readelf, "-h", "-d", file)
            if not re.search(r"Machine:\s+AArch64", elf):
                errors.append(f"{path}: expected an AArch64 ELF")
            needed = re.findall(r"NEEDED.*\[(.*?)\]", elf)
            if path in managed_libraries and managed_libraries[path] not in needed:
                errors.append(f"{path}: expected link to {managed_libraries[path]}")
            for library in needed:
                if not any(
                    image.resolve(posixpath.join(directory, library)) in image.files for directory in library_dirs
                ):
                    errors.append(f"{path}: missing runtime library {library}")
    if errors:
        raise ValueError("\n".join(sorted(errors)))
    return report
