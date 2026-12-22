# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Verify the shell dependency review against the actual Pi 5 IFS."""

import argparse
import csv
import hashlib
import json
import os
import posixpath
import re
import shutil
import struct
import subprocess
import tempfile
from pathlib import Path


def run(*args):
    result = subprocess.run(args, capture_output=True, text=True)
    if result.returncode:
        raise ValueError(f"{args[0]} exited with status {result.returncode}\n{result.stderr}")
    return result.stdout


def commands_in_table(readelf, symbols, table, stride):
    """Read the name pointers from the pinned AArch64 command table."""
    symbol_table = run(readelf, "-Ws", symbols)
    address, size = re.search(rf"^\s*\d+:\s+(\w+)\s+(\d+)\s+OBJECT\s+.*\s{table}$", symbol_table, re.M).groups()
    start, size = int(address, 16), int(size)
    sections = run(readelf, "-WS", symbols)
    address, offset, length = re.search(r"\.rodata\s+PROGBITS\s+(\w+)\s+(\w+)\s+(\w+)", sections).groups()
    address, offset, length = (int(value, 16) for value in (address, offset, length))
    data = symbols.read_bytes()
    relocations = run(readelf, "-Wr", symbols)
    names = set()
    for location, value in re.findall(r"^(\w+)\s+\w+\s+R_AARCH64_RELATIVE\s+(\w+)$", relocations, re.M):
        location, value = int(location, 16), int(value, 16)
        if start <= location < start + size and (location - start) % stride == 0:
            if not address <= value < address + length:
                raise ValueError(f"{symbols}: {table} points outside .rodata")
            index = offset + value - address
            names.add(data[index : data.index(0, index)].decode("ascii").lstrip("*=+"))
    return names


def build_id(readelf, file):
    match = re.search(r"Build ID: ([0-9a-f]+)", run(readelf, "-n", file))
    if not match:
        raise ValueError(f"Missing ELF build ID in {file}")
    return match[1]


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


def audit(root, entries, review, sdk_host, sdk_target, multimedia, policy_collection, movenet=False):
    errors = []
    report = []

    def resolve(path):
        seen = set()
        while path in entries and entries[path][7]:
            if path in seen:
                raise ValueError(f"Symbolic link loop at {path}")
            seen.add(path)
            path = posixpath.normpath(posixpath.join(posixpath.dirname(path), entries[path][7]))
        return path if path in entries else None

    files = {path for path, row in entries.items() if not row[7] and len(row) > 8}
    executables = set()
    scripts = set()
    for path in files:
        with (root / path.lstrip("/")).open("rb") as file:
            header = file.read(4)
            if header.startswith(b"#!"):
                scripts.add(path)
                executables.add(path)
            elif header == b"\x7fELF":
                executables.add(path)

    # These shell inputs have no shebang. The C DHCP client can also source
    # scripts with no shebang through dhcpcd-run-hooks.
    shell_inputs = {"/etc/profile", "/proc/boot/startup-script", review["settings"]}
    scripts.update(shell_inputs)
    scripts.update(path for path in files if path.startswith("/sbin/dhcpcd-hooks/"))
    scripts.update(files & {"/etc/dhcpcd.enter-hook", "/etc/dhcpcd.exit-hook"})
    reviewed = review["scripts"]
    collection_files = {
        "/proc/boot/secpolgenerate",
        "/proc/boot/secpol-collection.bin",
        "/proc/boot/libsecpol-gen.so.1",
        "/lib/dll/secpol-preload.so",
        "/etc/secpolgenerate-rpi5.cfg",
    }
    if policy_collection:
        reviewed = reviewed | review["policy_collection_scripts"]
        for path in sorted(collection_files - files):
            errors.append(f"{path}: missing policy collection input")
    else:
        for path in sorted(collection_files & entries.keys()):
            errors.append(f"{path}: policy collection input in an enforced image")
    for path in sorted(scripts - reviewed.keys() - {review["settings"]}):
        errors.append(f"{path}: shell input needs a dependency review")

    def image_file(path):
        if path not in files:
            raise ValueError(f"{path}: missing regular file in image")
        return root / path.lstrip("/")

    check_bootstrap_signature(image_file("/proc/boot/procnto-smp-instr"))
    report.append("procnto-smp-instr bootstrap signature verified at the ELF entry point")

    # Both variants install as pose_estimator. Check the actual client endpoint
    # in the packed ELF, including on the probe image that still uses MoveNet.
    estimator = image_file("/opt/score-vision/lifecycle/bin/pose_estimator").read_bytes()
    launch = image_file("/opt/score-vision/lifecycle/etc/launch_manager_config.bin").read_bytes()
    hailo_inputs = (
        b"--hailo" in launch,
        b"vision-hailo\0" in estimator,
        "/bin/hailo_worker" in executables,
        "/bin/hailo_supervisor" in executables,
    )
    if any(hailo_inputs) and not all(hailo_inputs):
        errors.append("Hailo launch argument, client, worker and supervisor must be deployed together")

    settings = image_file(review["settings"])
    for line in settings.read_text().splitlines():
        if not re.fullmatch(r"[a-z_]+=(?:[a-zA-Z0-9_:]+|'[0-9 ]+')", line):
            errors.append(f"{review['settings']}: expected generated literal assignments")

    boot = image_file("/proc/boot/startup-script").read_bytes()
    boot_paths = set(re.findall(rb"(?:^|\x00)PATH=([^\x00]+)\x00", boot))
    if len(boot_paths) != 1:
        raise ValueError("Expected one PATH in the compiled procnto startup script")
    boot_path = boot_paths.pop().decode("ascii")
    profile = image_file("/etc/profile").read_text()
    if f"export PATH={boot_path}" not in profile.splitlines():
        errors.append("/etc/profile: PATH must match the boot environment")
    hook_path = review["dhcp_path"]
    if hook_path.encode() + b"\0" not in image_file("/sbin/dhcpcd").read_bytes():
        errors.append("/sbin/dhcpcd: compiled hook PATH needs review")

    readelf = sdk_host / "usr/bin/ntoaarch64-readelf"
    toybox = "/usr/bin/toybox"
    for program, symbol_path in (("/bin/ksh", "bin/ksh.sym"), (toybox, "usr/bin/toybox.sym")):
        symbols = sdk_target / "aarch64le" / symbol_path
        if build_id(readelf, image_file(program)) != build_id(readelf, symbols):
            raise ValueError(f"{program}: packed ELF differs from the SDK command table")
    shell_symbols = sdk_target / "aarch64le/bin/ksh.sym"
    builtins = commands_in_table(readelf, shell_symbols, "shbuiltins", 16)
    builtins.update(commands_in_table(readelf, shell_symbols, "kshbuiltins", 16))
    applets = commands_in_table(readelf, sdk_target / "aarch64le/usr/bin/toybox.sym", "toy_list", 32)
    if resolve("/bin/sh") != "/bin/ksh":
        errors.append("/bin/sh: expected the audited QNX ksh")

    report.append("Toybox links checked against the packed ELF command table")
    for path in sorted(entries):
        if entries[path][7] and resolve(path) == toybox:
            if posixpath.basename(path) not in applets:
                errors.append(f"{path}: {posixpath.basename(path)} is not compiled into Toybox")
            report.append(f"  {path} -> {toybox}")

    def require_command(script, command, path):
        candidates = (
            [command]
            if command.startswith("/")
            else [posixpath.join(directory, command) for directory in path.split(":")]
        )
        installed = next((name for name in candidates if name in entries), None)
        target = resolve(installed) if installed else None
        if target not in executables or not int(entries[target][2], 8) & 0o111:
            errors.append(f"{script}: missing executable {command} in PATH={path}")
            return
        if target in scripts and target not in reviewed:
            errors.append(f"{script}: invoked script {target} needs a dependency review")
        report.append(f"  {command} -> {installed}" + (f" -> {target}" if installed != target else ""))

    for script, contract in reviewed.items():
        if contract.get("optional") and script not in files:
            continue
        file = image_file(script)
        if hashlib.sha256(file.read_bytes()).hexdigest() != contract["sha256"]:
            errors.append(f"{script}: content changed; review its commands and update shell-dependencies.json")
        if script != "/proc/boot/startup-script":
            run("/bin/sh", "-n", file)
        environment = hook_path if script == "/sbin/dhcpcd-run-hooks" else boot_path
        report.append(f"{script} PATH={environment}")
        verified_builtins = set(contract.get("builtins", "").split())
        for builtin in sorted(verified_builtins - builtins):
            errors.append(f"{script}: {builtin} is not a QNX sh builtin")
        if verified_builtins:
            report.append("  QNX sh builtins: " + " ".join(sorted(verified_builtins)))
        if contract.get("procnto"):
            report.append("  procnto builtins: " + contract["procnto"])
        for command in contract["commands"].split():
            require_command(script, command, environment)
        for source in contract.get("sources", "").split():
            if resolve(source) not in files:
                errors.append(f"{script}: missing sourced file {source}")
            else:
                report.append(f"  source {source}")
        for optional in contract.get("guarded", "").split():
            if any(posixpath.join(directory, optional) in entries for directory in environment.split(":")):
                require_command(script, optional, environment)
            else:
                report.append(f"  {optional}: skipped by command -v guard")

    report.append("/etc/passwd account shells")
    for line in image_file("/etc/passwd").read_text().splitlines():
        if line and not line.startswith("#"):
            require_command("/etc/passwd", line.rsplit(":", 1)[-1], boot_path)
    ssh_config = "/etc/ssh/sshd_config"
    report.append(ssh_config)
    for line in image_file(ssh_config).read_text().splitlines():
        words = line.split()
        if words and words[0].lower() == "subsystem":
            require_command(ssh_config, words[2], boot_path)

    report.append("Serial verification commands")
    for command in review["serial_commands"].split():
        require_command("serial verification", command, boot_path)

    for path in files:
        if path in review["inactive_dhcp_paths"] or path.startswith(("/etc/init.d/", "/etc/rc.d/")):
            errors.append(f"{path}: new dhcpcd init integration needs a dependency review")

    if multimedia:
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
            if tflite not in executables:
                errors.append(f"{tflite}: expected an ELF library")
            else:
                # mkifs keeps the loader's dynamic segment and strips section headers.
                symbols = run(readelf, "--wide", "--use-dynamic", "--syms", image_file(tflite))
                exports = set()
                for line in symbols.splitlines():
                    fields = line.split()
                    if len(fields) >= 8 and fields[3:6] == ["FUNC", "GLOBAL", "DEFAULT"] and fields[6] != "UND":
                        exports.add(fields[7].partition("@")[0])
                for symbol in ("TfLiteModelCreateFromFile", "TfLiteInterpreterCreate", "TfLiteInterpreterInvoke"):
                    if symbol not in exports:
                        errors.append(f"{tflite}: expected exported {symbol}")
        elif tflite in entries or model in entries:
            errors.append("Unexpected MoveNet files in the dummy multimedia image")
        report.append("Multimedia files and AArch64 ELF dependencies")
        for path in sorted(runtime):
            image_file(path)
            report.append(f"  {path}")
            if path in executables and path not in scripts:
                elf = run(readelf, "-h", "-d", image_file(path))
                if not re.search(r"Machine:\s+AArch64", elf):
                    errors.append(f"{path}: expected an AArch64 ELF")
                needed = re.findall(r"NEEDED.*\[(.*?)\]", elf)
                if path in managed_libraries and managed_libraries[path] not in needed:
                    errors.append(f"{path}: expected link to {managed_libraries[path]}")
                for library in needed:
                    if not any(resolve(posixpath.join(directory, library)) in files for directory in library_dirs):
                        errors.append(f"{path}: missing runtime library {library}")

    if errors:
        raise ValueError("\n".join(sorted(errors)))
    return "\n".join(report) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("review", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("report", type=Path)
    parser.add_argument("--multimedia-inventory", type=Path)
    parser.add_argument("--policy-collection", action="store_true")
    parser.add_argument("--movenet", action="store_true")
    parser.add_argument("--hailo-policy", type=Path)
    args = parser.parse_args()
    sdk_host = Path(os.environ["QNX_HOST"])
    sdk_target = Path(os.environ["QNX_TARGET"])
    try:
        with tempfile.TemporaryDirectory() as work_directory:
            work = Path(work_directory)
            root = work / "root"
            root.mkdir()
            inventory = work / "inventory.csv"
            run(sdk_host / "usr/bin/dumpifs", "-V", inventory, "-x", "-r", "-d", root, args.image)
            with inventory.open() as file:
                entries = {"/" + posixpath.join(row[0], row[1]): row for row in csv.reader(file)}
            multimedia = json.loads(args.multimedia_inventory.read_text()) if args.multimedia_inventory else None
            if args.hailo_policy:
                if args.policy_collection or args.movenet or "/bin/hailo_probe" in entries:
                    raise ValueError("Unexpected diagnostic or MoveNet input in enforced Hailo image")
                if (root / "proc/boot/secpol.bin").read_bytes() != args.hailo_policy.read_bytes():
                    raise ValueError("Packed policy differs from the compiled Hailo policy")
                for path in (
                    "bin/hailo_supervisor",
                    "bin/hailo_worker",
                    "sbin/hailo8-qnx-pcie-driver",
                    "lib/libhailort.so.4.14.0",
                    "etc/yolov8s_pose.hef",
                    "lib/firmware/hailo/hailo8_fw.bin",
                ):
                    if not (root / path).is_file():
                        raise ValueError(f"Missing enforced Hailo input /{path}")
            report = audit(
                root,
                entries,
                json.loads(args.review.read_text()),
                sdk_host,
                sdk_target,
                multimedia,
                args.policy_collection,
                args.movenet,
            )
        args.report.write_text(report)
        shutil.copy(args.image, args.output)
    except ValueError as error:
        parser.exit(1, f"Shell dependency audit failed for {args.image}\n{error}\n")


if __name__ == "__main__":
    main()
