#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

boot_scope=screen
. /proc/boot/boot-steps.sh
. /opt/score-vision/lifecycle/etc/identities.sh

# Let the services initialize in their startup types and switch credentials.
# Screen and DRM share the viewer's group. Sensor uses the camera's group.
display_user=520:${pose_viewer_credentials#*:}
sensor_user=521:${camera_provider_credentials#*:}
policy_exec=/opt/score-vision/lifecycle/bin/policy_exec

boot_step drm-start "$policy_exec" rpi5_drm_init_t /sbin/drm-rpi5 -u "$display_user"
boot_step drm-card0 waitfor /dev/dri/card0 15
boot_step drm-card1 waitfor /dev/dri/card1 15

# Use the CTI HDMI detection and HDMI0 fallback.
displays=$("$policy_exec" rpi5_screen_init_t /usr/bin/drm-detect-displays |
    grep -E '^display .*, (connected|unknown)' || :)
case "$displays" in
    *"display 1"*"display 2"*|*"display 2"*"display 1"*) config=graphics-rpi5-2xhdmi.conf ;;
    *"display 2"*) config=graphics-rpi5-hdmi2.conf ;;
    *) config=graphics-rpi5-hdmi1.conf ;;
esac
boot_step screen-start "$policy_exec" rpi5_screen_init_t /sbin/screen -u "$display_user" -c "/usr/share/screen/$config"
boot_step screen-ready waitfor /dev/screen/command 15
drop_privileges() {
    echo drop_privileges > "$1"
}
boot_step drm-runtime drop_privileges /dev/dri/qnxcommand
boot_step screen-runtime drop_privileges /dev/screen/command

boot_scope=camera
# The CTI maps CAM/DISP 0 and 1 to these RP1 buses and CSI power GPIOs.
boot_step camera-i2c6-mux "$policy_exec" rpi5_gpio_t /bin/gpio-rp1 set 38-39 a3 pu
boot_step camera-i2c4-mux "$policy_exec" rpi5_gpio_t /bin/gpio-rp1 set 40-41 a2 pu
boot_step camera-i2c6-start on -T rpi5_i2c6_t -u "0:${sensor_user#*:}" /sbin/i2c-dwc-rpi5 -p0x1f00088000 -c200000000 -q0xad --u6
boot_step camera-i2c4-start on -T rpi5_i2c4_t -u "0:${sensor_user#*:}" /sbin/i2c-dwc-rpi5 -p0x1f00080000 -c200000000 -q0xab --u4
boot_step camera-i2c6-ready waitfor /dev/i2c6 5
boot_step camera-i2c4-ready waitfor /dev/i2c4 5
boot_step camera-i2c-group chown "$sensor_user" /dev/i2c6 /dev/i2c4
boot_step camera-i2c-mode chmod 0600 /dev/i2c6 /dev/i2c4
boot_step camera-csi0-power "$policy_exec" rpi5_gpio_t /bin/gpio-rp1 set 34 op dh pd
boot_step camera-csi1-power "$policy_exec" rpi5_gpio_t /bin/gpio-rp1 set 46 op dh pd
boot_step camera-data-dir mkdir -p /tmp_discovery/sensor
boot_step camera-data-owner chown "$sensor_user" /tmp_discovery/sensor
boot_step camera-data-mode chmod 0700 /tmp_discovery/sensor
boot_step sensor-start "$policy_exec" rpi5_sensor_init_t /usr/bin/sensor -U "$sensor_user" -b external -r /tmp_discovery/sensor -c /etc/config/sensor/sensor-rpi5.conf
boot_step sensor-ready waitfor /dev/sensor 15
