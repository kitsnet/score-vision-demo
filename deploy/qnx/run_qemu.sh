#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

usage() {
    echo "Usage: $0 IMAGE [--tcg] [--ssh PORT]"
}

if [ "${1:-}" = --help ]; then
    usage
    exit 0
fi
if [ "$#" -eq 0 ] || [ ! -f "$1" ]; then
    usage >&2
    exit 2
fi
image=$1
shift
accel=kvm
ssh_port=
while [ "$#" -gt 0 ]; do
    case "$1" in
        --tcg) accel=tcg ;;
        --ssh)
            ssh_port=${2:-}
            case "$ssh_port" in
                ''|*[!0-9]*) usage >&2; exit 2 ;;
            esac
            if [ "$ssh_port" -lt 1 ] || [ "$ssh_port" -gt 65535 ]; then
                usage >&2
                exit 2
            fi
            shift
            ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done

set -- -machine pc -cpu Cascadelake-Server-v5 -smp 2,maxcpus=2,cores=2 -m 1G \
    -nographic -serial mon:stdio -kernel "$image" \
    -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0
if [ -n "$ssh_port" ]; then
    set -- "$@" -netdev "user,id=devnet,restrict=on,hostfwd=tcp:127.0.0.1:$ssh_port-:22" \
        -device virtio-net-pci,netdev=devnet
else
    set -- "$@" -nic none
fi
exec qemu-system-x86_64 -accel "$accel" "$@"
