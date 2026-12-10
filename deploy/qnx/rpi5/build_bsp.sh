#!/usr/bin/env bash
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -euo pipefail

execroot=$PWD
sdk="${1%/host/linux/x86_64/usr/bin/qcc}"
bsp="$execroot/$(dirname "$2")"
output="$execroot/$3"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

# The upstream recursive makefiles write into their source and install trees.
cp -RL "$bsp/src" "$work/"
chmod -R u+w "$work/src"
for patch_file in "${@:4}"; do
    patch --batch --forward -d "$work" -p1 < "$patch_file"
done

export QNX_HOST="$execroot/$sdk/host/linux/x86_64"
export QNX_TARGET="$execroot/$sdk/target/qnx"
export QNX_CONFIGURATION_EXCLUSIVE=/var/tmp/.qnx
export QNX_SHARED_LICENSE_FILE=/opt/score_qnx/license/licenses
export PATH="$QNX_HOST/usr/bin:$PATH"
export QCONFIG="$QNX_TARGET/usr/include/mk/qconfig.mk"
export MAKEFLAGS="-I$QNX_TARGET/usr/include"

hardware="$work/src/hardware"
bsp_components=(
    startup
    devc
    i2c/dwc
    support/bcm2712/fan
    support/bcm2712/gpio-rp1
    support/bcm2712/msix-rp1
    support/wdtkick
)
for component in "${bsp_components[@]}"; do
    # The SDP sets DEBUG=release. This source uses DEBUG as compiler flags.
    if ! make -C "$hardware/$component" hinstall install DEBUG= > "$work/make.log" 2>&1; then
        cat "$work/make.log" >&2
        exit 1
    fi
done

install_root="$work/install/aarch64le"
install -m 0555 -t "$output" \
    "$install_root/boot/sys/startup-bcm2712-rpi5" \
    "$install_root/sbin/devc-serpl011-rpi5" "$install_root/sbin/fan-rpi5" "$install_root/sbin/i2c-dwc-rpi5" \
    "$install_root/bin/gpio-rp1" "$install_root/bin/msix-rp1" "$install_root/bin/wdtkick"
