#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

boot_scope=board
. /proc/boot/boot-steps.sh
policy_exec=/opt/score-vision/lifecycle/bin/policy_exec

boot_step runtime-dirs mkdir -p /tmp_discovery/var-run /tmp_discovery/var-db /tmp_discovery/vision-ssh
export PCI_HW_MODULE=/lib/dll/pci/pci_hw-bcm2712-rpi5.so
export PCI_HW_CONFIG_FILE=/etc/system/config/pci/pci_hw-bcm2712-rpi5.cfg
export PCI_DEBUG_MODULE=/lib/dll/pci/pci_debug2.so
export PCI_SLOG_MODULE=/lib/dll/pci/pci_slog2.so
export PCI_BKWD_COMPAT_MODULE=/lib/dll/pci/pci_bkwd_compat.so
boot_step pci-start "$policy_exec" rpi5_pci_t /sbin/pci-server -c --config=/etc/system/config/pci/pci_server.cfg
boot_step pci-ready waitfor /dev/pci 10

# Preserve the existing Ethernet, USB and UART routes. Camera I2C requires
# level triggering at RP1, MIP and GIC. The CTI uses edge at the host for CSI.
routes=6,8lll,19lll,31,36,43,45
if [ -x /proc/boot/start-multimedia.sh ]; then
    routes=$routes,11lll,13lll,47,48
fi
msix_ready=/var/run/rp1-msix.ready
boot_step rp1-clear-marker rm -f "$msix_ready"
"$policy_exec" rpi5_rp1_t /sbin/msix-rp1 --mode=server -r "$msix_ready" "$routes" &
msix_pid=$!
boot_step rp1-ready waitfor "$msix_ready" 10
boot_step rp1-running kill -0 "$msix_pid"

start_cooling() {
    boot_scope=cooling
    boot_step fan-mux "$policy_exec" rpi5_gpio_t /bin/gpio-rp1 set 45 a0 pd
    boot_step fan-start "$policy_exec" rpi5_fan_t /sbin/fan-rpi5
    boot_step fan-ready waitfor /dev/fan 5
    boot_step fan-duty set_fan_duty
}

set_fan_duty() {
    echo 200 > /dev/fan
}

start_network() {
    boot_scope=optional-network
    boot_step ethernet-reset "$policy_exec" rpi5_gpio_t /bin/gpio-rp1 set 32 op pd dh
    exec on -T vision_development_t /bin/sh /proc/boot/network.sh
}

start_cooling &
start_network &
if [ -x /proc/boot/start-multimedia.sh ]; then
    /proc/boot/start-multimedia.sh &
fi

# Only the live diagnostic image includes this worker.
start_hailo() {
    boot_scope=hailo
    . /opt/score-vision/lifecycle/etc/identities.sh
    "$policy_exec" rpi5_hailo_driver_t /sbin/hailo8-qnx-pcie-driver &
    driver_pid=$!
    boot_step driver-ready waitfor /dev/hailo 10
    boot_step driver-running kill -0 "$driver_pid"
    export HAILORT_LOGGER_PATH=NONE
    exec "$policy_exec" rpi5_hailo_probe_t /bin/hailo_worker "${pose_estimator_credentials%:*}"
}
if [ -x /bin/hailo_worker ]; then
    start_hailo &
fi
