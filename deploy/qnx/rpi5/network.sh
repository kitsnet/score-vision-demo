#!/bin/sh
set -eu

boot_scope=optional-network
. /proc/boot/boot-steps.sh

boot_step runtime-dirs mkdir -p /tmp_discovery/var-run /tmp_discovery/var-db /tmp_discovery/vision-ssh
export PCI_HW_MODULE=/lib/dll/pci/pci_hw-bcm2712-rpi5.so
export PCI_HW_CONFIG_FILE=/etc/system/config/pci/pci_hw-bcm2712-rpi5.cfg
export PCI_DEBUG_MODULE=/lib/dll/pci/pci_debug2.so
export PCI_SLOG_MODULE=/lib/dll/pci/pci_slog2.so
export PCI_BKWD_COMPAT_MODULE=/lib/dll/pci/pci_bkwd_compat.so
boot_step pci-start pci-server -c --config=/etc/system/config/pci/pci_server.cfg
boot_step pci-ready waitfor /dev/pci 10

# Preserve the BSP's IRQ list and keep the configurator attached to RP1.
msix_ready=/var/run/rp1-msix.ready
boot_step rp1-clear-marker rm -f "$msix_ready"
echo "VISION_BOOT optional-network rp1-msix-start" || :
msix-rp1 -i 6,8,19,31,36,43,45 -r "$msix_ready" &
msix_pid=$!
boot_step rp1-msix-ready waitfor "$msix_ready" 10
boot_step rp1-msix-running kill -0 "$msix_pid"

if gpio-rp1 set 45 a0 pd && fan-rpi5 && waitfor /dev/fan 5 && echo 200 > /dev/fan; then
    echo "VISION_BOOT optional-network fan-ready" || :
else
    echo "VISION_BOOT optional-network FAILED fan setup (status $?)" >&2 || :
fi

boot_step ethernet-reset gpio-rp1 set 32 op pd dh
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
