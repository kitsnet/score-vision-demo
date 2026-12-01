#!/bin/sh
set -eu

deployment=/opt/score-vision/lifecycle
runtime=/var/score-vision
umask 077
mkdir /tmp_discovery/score-vision
cd "$runtime"
ln -s "$deployment/etc" etc
ulimit -c 0

run_manager() {
    "$deployment/bin/launch_manager" -c "$deployment/etc/launch_manager_config.bin" </dev/null &
    pid=$!
    printf '%s\n' "$pid" > launch_manager.pid.tmp
    mv launch_manager.pid.tmp launch_manager.pid
    if wait "$pid"; then
        status=0
    else
        status=$?
    fi
    printf '%s\n' "$status" > launch_manager.exit.tmp
}

(
    if run_manager 2>&1 | "$deployment/bin/bounded_log"; then
        mv launch_manager.exit.tmp launch_manager.exit
        echo "VISION_BOOT Launch Manager exited with status $(cat launch_manager.exit)"
    else
        echo "VISION_BOOT lifecycle log writer failed" >&2
        if [ -f launch_manager.exit.tmp ]; then
            mv launch_manager.exit.tmp launch_manager.exit
        fi
    fi
) </dev/null 2>&1 &

waitfor "$runtime/launch_manager.pid" 120
echo "VISION_BOOT launch_manager pid=$(cat launch_manager.pid)"
