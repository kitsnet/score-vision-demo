#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

boot_scope=optional-network
. /proc/boot/boot-steps.sh

boot_step io-sock-start io-sock -o bootverbose -m phy -m fdt -m phy_fdt -d cgem
boot_step ethernet-interface if_up -p -r 15 cgem0
boot_step dhcp-start dhcpcd -bq cgem0
# On this SDP, -l checks carrier independently of address assignment.
boot_step ethernet-link if_up -l -r 15 cgem0
boot_step ethernet-ipv4 if_up -r 45 cgem0
boot_step ethernet-config ifconfig cgem0

. /opt/score-vision/lifecycle/etc/identities.sh
if [ "$remote_logging" = 1 ]; then
    /opt/score-vision/lifecycle/bin/start-datarouter </dev/null &
fi
