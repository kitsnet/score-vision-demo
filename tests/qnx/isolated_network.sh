#!/bin/sh
set -eu

# ITF forwards the guest SSH port on all interfaces. Give QEMU only loopback.
exec unshare --user --map-root-user --net -- sh -ec '
    ip link set lo up
    exec "$@"
' sh "$@"
