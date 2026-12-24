# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

"""Review shell inputs and resolve commands against the packed QNX tools."""

import hashlib
import posixpath
import re

from deploy.qnx.rpi5.audit.image_audit import run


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


def check_shell(image, review, readelf, sdk_target, collection):
    errors = []
    report = []
    scripts = image.scripts.copy()
    # These shell inputs have no shebang. The C DHCP client can also source
    # scripts with no shebang through dhcpcd-run-hooks.
    shell_inputs = {"/etc/profile", "/proc/boot/startup-script", review["settings"]}
    scripts.update(shell_inputs)
    scripts.update(path for path in image.files if path.startswith("/sbin/dhcpcd-hooks/"))
    scripts.update(image.files & {"/etc/dhcpcd.enter-hook", "/etc/dhcpcd.exit-hook"})
    reviewed = review["scripts"]
    if collection:
        reviewed = reviewed | review["policy_collection_scripts"]
    for path in sorted(scripts - reviewed.keys() - {review["settings"]}):
        errors.append(f"{path}: shell input needs a dependency review")

    settings = image.file(review["settings"])
    for line in settings.read_text().splitlines():
        if not re.fullmatch(r"[a-z_]+=(?:[a-zA-Z0-9_:]+|'[0-9 ]+')", line):
            errors.append(f"{review['settings']}: expected generated literal assignments")

    boot = image.file("/proc/boot/startup-script").read_bytes()
    boot_paths = set(re.findall(rb"(?:^|\x00)PATH=([^\x00]+)\x00", boot))
    if len(boot_paths) != 1:
        raise ValueError("Expected one PATH in the compiled procnto startup script")
    boot_path = boot_paths.pop().decode("ascii")
    profile = image.file("/etc/profile").read_text()
    if f"export PATH={boot_path}" not in profile.splitlines():
        errors.append("/etc/profile: PATH must match the boot environment")
    hook_path = review["dhcp_path"]
    if hook_path.encode() + b"\0" not in image.file("/sbin/dhcpcd").read_bytes():
        errors.append("/sbin/dhcpcd: compiled hook PATH needs review")

    toybox = "/usr/bin/toybox"
    for program, symbol_path in (("/bin/ksh", "bin/ksh.sym"), (toybox, "usr/bin/toybox.sym")):
        symbols = sdk_target / "aarch64le" / symbol_path
        if build_id(readelf, image.file(program)) != build_id(readelf, symbols):
            raise ValueError(f"{program}: packed ELF differs from the SDK command table")
    shell_symbols = sdk_target / "aarch64le/bin/ksh.sym"
    builtins = commands_in_table(readelf, shell_symbols, "shbuiltins", 16)
    builtins.update(commands_in_table(readelf, shell_symbols, "kshbuiltins", 16))
    applets = commands_in_table(readelf, sdk_target / "aarch64le/usr/bin/toybox.sym", "toy_list", 32)
    if image.resolve("/bin/sh") != "/bin/ksh":
        errors.append("/bin/sh: expected the audited QNX ksh")

    report.append("Toybox links checked against the packed ELF command table")
    for path in sorted(image.links):
        if image.resolve(path) == toybox:
            if posixpath.basename(path) not in applets:
                errors.append(f"{path}: {posixpath.basename(path)} is not compiled into Toybox")
            report.append(f"  {path} -> {toybox}")

    def require_command(script, command, path):
        candidates = (
            [command]
            if command.startswith("/")
            else [posixpath.join(directory, command) for directory in path.split(":")]
        )
        installed = next((name for name in candidates if name in image.entries), None)
        target = image.resolve(installed) if installed else None
        if target not in image.executables:
            errors.append(f"{script}: missing executable {command} in PATH={path}")
            return
        if target in scripts and target not in reviewed:
            errors.append(f"{script}: invoked script {target} needs a dependency review")
        report.append(f"  {command} -> {installed}" + (f" -> {target}" if installed != target else ""))

    for script, contract in reviewed.items():
        if contract.get("optional") and script not in image.files:
            continue
        file = image.file(script)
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
            if image.resolve(source) not in image.files:
                errors.append(f"{script}: missing sourced file {source}")
            else:
                report.append(f"  source {source}")
        for optional in contract.get("guarded", "").split():
            if any(posixpath.join(directory, optional) in image.entries for directory in environment.split(":")):
                require_command(script, optional, environment)
            else:
                report.append(f"  {optional}: skipped by command -v guard")

    report.append("/etc/passwd account shells")
    for line in image.file("/etc/passwd").read_text().splitlines():
        if line and not line.startswith("#"):
            require_command("/etc/passwd", line.rsplit(":", 1)[-1], boot_path)
    ssh_config = "/etc/ssh/sshd_config"
    report.append(ssh_config)
    for line in image.file(ssh_config).read_text().splitlines():
        words = line.split()
        if words and words[0].lower() == "subsystem":
            require_command(ssh_config, words[2], boot_path)

    report.append("Serial verification commands")
    for command in review["serial_commands"].split():
        require_command("serial verification", command, boot_path)

    for path in image.files:
        if path in review["inactive_dhcp_paths"] or path.startswith(("/etc/init.d/", "/etc/rc.d/")):
            errors.append(f"{path}: new dhcpcd init integration needs a dependency review")

    if errors:
        raise ValueError("\n".join(sorted(errors)))
    return report
