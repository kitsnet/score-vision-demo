#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

# Only packaged on the attended MoveNet return experiment. One owner of
# teardown, even if the UART host disappears during the trial.
set -eu
trap 'echo "TRIAL_RETURN failed"' EXIT
cd /var/score-vision
umask 077
/bin/trial_button >trial-return.ready

# Match the security type exactly once and check its executable and PID.
identify() {
    processes=$(pidin -F '%a %48_ %n') || return 1
    rows=$(printf '%s\n' "$processes" | grep -E "^[[:space:]]*[0-9]+[[:space:]]+$1[[:space:]]") || return 1
    expected=$2
    set -f
    set -- $rows
    test "$#" -eq 3 && test "${3#/}" = "$expected" && test "$1" -gt 1 || return 1
    pid=$1
}

identify vision_launch_manager_t opt/score-vision/lifecycle/bin/launch_manager
test "$pid" = "$(cat launch_manager.pid)"
test ! -e launch_manager.exit
kill -TERM "$pid"
waitfor /var/score-vision/launch_manager.exit 40
test "$(cat launch_manager.exit)" = 0
echo "TRIAL_RETURN manager=$pid status=0"

stop_service() {
    identify "$1" "$2"
    kill -TERM "$pid"
    n=0
    while kill -0 "$pid" 2>/dev/null; do
        test "$n" -lt 150
        sleep 0.1
        n=$((n+1))
    done
    echo "TRIAL_RETURN stopped $1"
}

stop_service rpi5_sensor_t usr/bin/sensor
stop_service rpi5_i2c4_run_t sbin/i2c-dwc-rpi5
stop_service rpi5_i2c6_run_t sbin/i2c-dwc-rpi5
stop_service rpi5_screen_t sbin/screen
stop_service rpi5_drm_t sbin/drm-rpi5
processes=$(pidin -F '%a %48_ %n')
case "$processes" in
    ''|*rpi5_sensor_t*|*rpi5_i2c4_run_t*|*rpi5_i2c6_run_t*|*rpi5_screen_t*|*rpi5_drm_t*) exit 1 ;;
esac
for node in sensor i2c4 i2c6 screen/command dri/card0 dri/card1; do
    test ! -e "/dev/$node"
done
trap - EXIT
echo "TRIAL_RETURN endpoints clear, rebooting"
exec /sbin/shutdown -S reboot
