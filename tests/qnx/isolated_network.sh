#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

# ITF forwards the guest SSH port on all interfaces. Give QEMU only loopback.
exec unshare --user --map-root-user --net -- sh -ec '
    ip link set lo up
    if [ "${1:-}" = --check-kvm ] || [ "${SCORE_ITF_QEMU_ACCEL:-kvm}" = kvm ]; then
        # Probe the real QEMU machine, CPU and vCPU count used by pinned ITF.
        # QMP confirms the kernel accelerator initialized before any guest boots.
        if ! report=$(printf "%s\n" "{\"execute\":\"qmp_capabilities\"}" \
            "{\"execute\":\"query-kvm\"}" "{\"execute\":\"quit\"}" |
            timeout 10 /usr/bin/qemu-system-x86_64 -accel kvm -machine pc \
                -cpu Cascadelake-Server-v5 -smp 2,maxcpus=2,cores=2 -m 1G \
                -nodefaults -display none -qmp stdio -S 2>&1) ||
            ! printf "%s\n" "$report" | grep -Eq "\"enabled\"[[:space:]]*:[[:space:]]*true"; then
            printf "%s\n" "$report" >&2
            echo "QNX test infrastructure: QEMU could not initialize KVM inside the test namespaces. Check /dev/kvm access and host virtualization." >&2
            exit 1
        fi
        echo "QEMU QMP confirmed KVM is enabled inside the test namespaces."
    fi
    if [ "${1:-}" != --check-kvm ]; then
        exec "$@"
    fi
' sh "$@"
