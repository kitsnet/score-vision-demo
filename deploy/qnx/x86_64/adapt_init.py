"""Adapt the pinned Communication QEMU build file for autonomous startup."""

import argparse
from pathlib import Path


def replace_once(text, old, new):
    if text.count(old) != 1:
        raise ValueError(f"Expected one occurrence of {old!r} in the pinned QNX build file")
    return text.replace(old, new)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("upstream", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    build = args.upstream.read_text()
    build = replace_once(build, "startup.sh = {\n", "startup.sh = {\n    set -e\n")
    build = replace_once(
        build,
        "ramdisk=10m,cache=512k,vnode=256 2>/dev/null",
        "ramdisk=32m,cache=512k,vnode=256",
    )
    build = replace_once(build, "chmod 777 /tmp_discovery", "chmod 755 /tmp_discovery")
    pci_startup = """    # PCI server required for virtio-net (QEMU networking)
    echo "---> Starting PCI Services"
    pci-server --config=/proc/boot/pci_server.cfg
    waitfor /dev/pci

"""
    build = replace_once(build, pci_startup, "")
    build = replace_once(
        build,
        "    # Pseudo-terminal driver needed by sshd\n",
        f"""    /opt/score-vision/lifecycle/bin/startup.sh
    on -T vision_development_t /bin/sh /proc/boot/development-access.sh </dev/null &
}}

[uid=0 gid=0 perms=0700] development-access.sh = {{
    set -e
{pci_startup}    # Pseudo-terminal driver needed by sshd
""",
    )
    build = replace_once(
        build,
        "    if_up -p vtnet0",
        """    if ! timeout 120 if_up -p vtnet0; then
        echo "Development networking unavailable"
        exit 0
    fi""",
    )
    build = replace_once(
        build,
        """    # Enable core dumps via the QNX dumper service. Dumps are written to /tmp for ITF retrieval.
    echo "---> Enabling core dumps"
    dumper -d /tmp -I
    waitfor /proc/dumper
    ulimit -c unlimited

""",
        "",
    )
    # io-sock's credential-only privilege drop is for systems without secpol.
    build = replace_once(build, "    sysctl -w qnx.sec.droproot=33:33\n", "")
    # Under TCG a short guest timeout can expire before a driver is scheduled.
    for path in ("/dev/slog2", "/dev/pipe", "/dev/random", "/dev/fsnotify", "/dev/ram0", "/dev/pci", "/dev/socket"):
        build = replace_once(build, f"waitfor {path}\n", f"waitfor {path} 120\n")
    args.output.write_text(build)


if __name__ == "__main__":
    main()
