#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

echo 'VISION_BOOT DIAGNOSTIC IMAGE: selective security policy collection'
boot_scope=policy-collection
. /proc/boot/boot-steps.sh

boot_step generator-start secpolgenerate -t 0 -f 1 -L 500 \
    -S /proc/boot/secpol-collection.bin -c /etc/secpolgenerate-rpi5.cfg
boot_step generator-ready waitfor /dev/secpolgenerate/policy 10
boot_step generator-library ln -Ps /proc/boot/libsecpol-gen.so.1 /proc/boot/libsecpol.so.1
boot_step generated-policy-push secpolpush
