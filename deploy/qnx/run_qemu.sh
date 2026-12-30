#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

usage() {
    echo "Usage: $0 IMAGE [--tcg] [--ssh PORT] [--sovd PORT]"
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
forwards=
while [ "$#" -gt 0 ]; do
    case "$1" in
        --tcg) accel=tcg ;;
        --ssh|--sovd)
            port=${2:-}
            case "$port" in
                ''|*[!0-9]*|??????*) usage >&2; exit 2 ;;
            esac
            if [ "$port" -lt 1 ] || [ "$port" -gt 65535 ]; then
                usage >&2
                exit 2
            fi
            case "$1" in
                --ssh) guest_port=22 ;;
                --sovd) guest_port=8080 ;;
            esac
            forwards="$forwards,hostfwd=tcp:127.0.0.1:$port-:$guest_port"
            shift
            ;;
        *) usage >&2; exit 2 ;;
    esac
    shift
done

set -- -machine pc -cpu Cascadelake-Server-v5 -smp 2,maxcpus=2,cores=2 -m 1G \
    -nographic -serial mon:stdio -kernel "$image" \
    -object rng-random,filename=/dev/urandom,id=rng0 -device virtio-rng-pci,rng=rng0
if [ -n "$forwards" ]; then
    set -- "$@" -netdev "user,id=devnet,restrict=on$forwards" \
        -device virtio-net-pci,netdev=devnet
else
    set -- "$@" -nic none
fi
exec qemu-system-x86_64 -accel "$accel" "$@"
