#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

boot_step() {
    step=$1
    shift
    if "$@"; then
        echo "VISION_BOOT $boot_scope $step OK" || :
    else
        status=$?
        echo "VISION_BOOT $boot_scope FAILED $step (status $status): $*" >&2 || :
        exit "$status"
    fi
}
