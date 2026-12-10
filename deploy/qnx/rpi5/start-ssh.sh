#!/bin/sh
# Copyright 2026 Nikita Belenkiy and contributors
# SPDX-License-Identifier: Apache-2.0

set -eu

# Run from the serial console after installing an operator key.
ssh_dir=/var/vision-ssh
if [ ! -s "$ssh_dir/authorized_keys" ]; then
    echo "Install a public key in $ssh_dir/authorized_keys from the serial console" >&2 || :
    exit 1
fi

umask 077
mkdir -p "$ssh_dir/home"
chown visiondev:visiondev "$ssh_dir/home"
if [ ! -f "$ssh_dir/ssh_host_ed25519_key" ]; then
    ssh-keygen -q -t ed25519 -N '' -f "$ssh_dir/ssh_host_ed25519_key"
fi
ssh-keygen -lf "$ssh_dir/ssh_host_ed25519_key.pub"
if [ ! -e /dev/ptyp0 ]; then
    on -T vision_development_t devc-pty -n 32
fi
exec on -T vision_rpi5_ssh_t /usr/sbin/sshd -f /etc/ssh/sshd_config
