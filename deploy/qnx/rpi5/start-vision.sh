#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

boot_scope=platform
. /proc/boot/boot-steps.sh

boot_step pipe-ready waitfor /dev/pipe 10
boot_step slogger2-start slogger2 -m -s 253952 -G 7 -V -g 486
boot_step slogger2-ready waitfor /dev/slog2 10
boot_step random-start random
boot_step random-ready waitfor /dev/random 10
boot_step urandom-ready waitfor /dev/urandom 10

# Start fsevmgr before io-blk registers as a filesystem event provider.
boot_step fsevmgr-start fsevmgr
boot_step fsnotify-ready waitfor /dev/fsnotify 10
boot_step fsmgr-ready waitfor /dev/fsmgr 10

boot_step ram-start devb-ram ram capacity=1 blk ramdisk=32m,cache=512k,vnode=256
boot_step ram-ready waitfor /dev/ram0 10
boot_step ram-device test -b /dev/ram0
boot_step qnx6-format mkqnx6fs -q -b 512 -i 4096 /dev/ram0
boot_step qnx6-mount mount -t qnx6 /dev/ram0 /tmp_discovery
boot_step qnx6-permissions chmod 0755 /tmp_discovery

check_runtime_storage() {
    probe=/tmp_discovery/.boot-check
    mkdir -m 0700 "$probe" &&
        echo ready > "$probe/write" &&
        mv "$probe/write" "$probe/read" &&
        IFS= read -r result < "$probe/read" &&
        [ "$result" = ready ] &&
        rm -r "$probe"
}
boot_step qnx6-write-read-rename check_runtime_storage
echo "VISION_BOOT QNX6 RAM filesystem mounted and writable at /tmp_discovery" || :

boot_step lifecycle-start /opt/score-vision/lifecycle/bin/startup.sh
# Only the policy collection image packs this library. Observe board-service
# ability configuration without preloading it into the managed vision pipeline.
if [ -r /lib/dll/secpol-preload.so ]; then
    export LD_PRELOAD=/lib/dll/secpol-preload.so
fi
/proc/boot/start-board.sh </dev/null &
