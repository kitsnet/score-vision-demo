#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

deployment=/opt/score-vision/lifecycle
runtime=/var/score-vision
. "$deployment/etc/identities.sh"

if ! "$deployment/bin/activate-policy.sh" || ! "$deployment/bin/policy_exec"; then
    echo "VISION_BOOT security policy activation failed" >&2 || :
    exit 1
fi

# LoLa requires 0777 on its final discovery and partial-restart directories.
# Only the fixed service leaves and the marker directory need shared writes.
discovery=/tmp_discovery/mw_com_lola
umask 022
mkdir -p "$discovery/service_discovery" "$discovery/partial_restart"
chmod 0777 "$discovery/partial_restart"
for service in $vision_service_ids; do
    leaf="$discovery/service_discovery/$service/1"
    mkdir -p "$leaf"
    chmod 0777 "$leaf"
done

mkdir /tmp_discovery/score-vision
cd "$runtime"
umask 077
mkdir render
chown "$pose_viewer_credentials" render
ln -s "$deployment/etc" etc
ulimit -c 0

publish_exit() {
    mv launch_manager.exit.tmp launch_manager.exit
    printf 'VISION_BOOT Launch Manager exited with status %s\n' "$(cat launch_manager.exit)" >&3 || :
}

manager_logging="$deployment/etc/logging/launch_manager.json"
if [ ! -r "$manager_logging" ]; then
    echo "VISION_BOOT Launch Manager logging configuration is missing" >&2 || :
    exit 1
fi

run_manager() {
    export MW_LOG_CONFIG_FILE="$manager_logging"
    "$deployment/bin/policy_exec" vision_launch_manager_t "$deployment/bin/launch_manager" -c "$deployment/etc/launch_manager_config.bin" </dev/null 3>&- &
    pid=$!
    printf '%s\n' "$pid" > launch_manager.pid.tmp
    mv launch_manager.pid.tmp launch_manager.pid
    if wait "$pid"; then
        printf '0\n' > launch_manager.exit.tmp
    else
        printf '%s\n' "$?" > launch_manager.exit.tmp
        # A surviving child can still hold the log pipe after a manager failure.
        publish_exit
    fi
}

(
    if ! run_manager 2>&1 | "$deployment/bin/bounded_log" 3>&-; then
        echo "VISION_BOOT lifecycle log writer failed" >&2 || :
    fi
    # On a clean exit, finish draining the shutdown diagnostics before reporting.
    if [ -f launch_manager.exit.tmp ]; then
        publish_exit
    fi
) </dev/null 3>&1 2>&1 &

waitfor "$runtime/launch_manager.pid" 120
echo "VISION_BOOT launch_manager pid=$(cat launch_manager.pid)" || :
