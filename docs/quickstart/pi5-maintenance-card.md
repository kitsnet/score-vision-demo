# Prepare Raspberry Pi OS for one-shot QNX tests

Use this guide once for a **separate scratch microSD card**. The Pi normally boots Raspberry Pi OS Lite. The workstation can then upload an image, request one QNX boot and watch the return to Linux. For a card that boots straight into QNX, use the [standalone Pi 5 walkthrough](raspberry-pi-5.md#stage-and-build) instead.

You need a Pi 5, a card reader, a Raspberry Pi Debug Probe, wired Ethernet on an approved development network with DHCP, and physical reset access. No keyboard, display or QNX SSH server is needed. Use WSL with Windows PowerShell interop, OpenSSH, OpenSSL, Python 3.11+, Bazel and the [licensed AArch64 SDK and PCI package](../../deploy/qnx/rpi5/README.md#bsp-and-sdk). Run workstation commands from a trusted checkout. The deployment helper will run as root on Pi OS.

| Partition | Filesystem and label | During normal Pi OS operation |
| --- | --- | --- |
| 1 | FAT `bootfs` | `/boot/firmware` holds Linux boot files and the selector |
| 2 | ext4 `rootfs` | `/` holds Pi OS |
| 3 | FAT32 `QNXTRIAL` | Unmounted between trials. Holds its own firmware files and QNX image |

## 1. Write the card and edit it before first boot

**Writing the image erases the selected device.** Remove your known-good card. Check the scratch card by model and capacity. The [board trials](../verification/pi5-bring-up.md#one-shot-qnx-boot-from-raspberry-pi-os) used a 32 GB card and [Raspberry Pi OS Lite 64-bit, 24 December 2026](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24/). Verify the compressed download against the [published SHA-256](https://downloads.raspberrypi.com/raspios_lite_arm64/images/raspios_lite_arm64-2026-12-24/2026-12-24-raspios-trixie-arm64-lite.img.xz.sha256).

1. In [Raspberry Pi Imager](https://www.raspberrypi.com/software/), choose Pi 5, **Use custom** and the verified `.img.xz`. Skip OS customisation, including user, Wi-Fi, SSH and Raspberry Pi Connect. Write and verify. Reinsert the card in the **reader** if ejected. Decline any Windows prompt to format a partition.
2. In the root of `bootfs`, open `cmdline.txt` as plain text. On this release remove the standalone word `resize` so Linux leaves space for partition 3. Keep the existing `console=serial0,115200`, `console=tty1`, `root=PARTUUID=…` and other arguments. Append the following to the **same single line**, separated by a space.

   ```text
   systemd.mask=rpi-eeprom-update.service systemd.mask=avahi-daemon.service systemd.mask=avahi-daemon.socket
   ```

   This keeps the [automatic EEPROM updater](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#rpi-eeprom-update) masked on this card and disables Avahi discovery as in the lab. Use the board's IP address. If your release uses another expansion mechanism, stop and check it before booting.
3. In WSL run `openssl passwd -6` and enter a new private password at the prompts. Create [`userconf.txt`](https://www.raspberrypi.com/documentation/computers/getting-started.html#manual-setup-for-ssh) in the root of `bootfs` with one line containing `visionlab:` followed immediately by the entire output starting with `$6$`. Use plain text without a BOM or extra file extension. This password is for serial login and sudo. Keep the hash private too. Leave SSH disabled and Ethernet disconnected.
4. Safely eject. With power off, connect the probe's **U** port to the Pi 5's dedicated three-pin debug UART and the probe's USB port to Windows. Insert the card. Open the Windows COM port at **115200, 8N1, no flow control, DTR asserted**, then power up.

## 2. Verify both serial consoles

Look for **firmware** output such as `RPi: BOOTSYS` before Linux. The runner needs firmware logs to verify partition selection and the QNX image load. The tested board already had [`BOOT_UART=1`](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#BOOT_UART) in EEPROM. If firmware is silent, resolve this with the board owner before a trial. Enabling firmware logging can require a separate EEPROM change.

Wait for first-boot setup to finish and log in as `visionlab` at the **Linux** serial prompt. Run on the Pi over UART.

```sh
cat /etc/rpi-issue
vcgencmd bootloader_config | grep -E 'BOOT_UART|BOOT_ORDER'
systemctl is-enabled rpi-eeprom-update.service
cat /proc/cmdline
systemctl is-active serial-getty@ttyAMA10.service
id
ls -l /dev/ttyAMA10
test -r /dev/ttyAMA10 && test -w /dev/ttyAMA10 && stty -F /dev/ttyAMA10 speed
sudo -k
sudo -n true
sudo -v
```

Expect `masked-runtime`, `console=ttyAMA10,115200`, an active login service and speed `115200`. The image's first user belongs to `dialout` and `sudo`. If the UART is owned by `root:dialout` and the group is missing, run `sudo usermod -aG dialout visionlab` and log in again. Confirm `userconf.txt` was consumed. **`sudo -n true` should fail** with a password required, then `sudo -v` should accept the local password. If sudo succeeds without one, inspect `sudo -l` and correct any passwordless grant with `visudo` before enabling SSH.

## 3. Reserve the trial slot

On the Pi, identify the SD card and record its eight lowercase hex digits from `PTUUID` for `--card`. Clones can share this MBR ID. Keep the independent host-key and UART checks below.

```sh
lsblk -dnro PTUUID /dev/mmcblk0
lsblk -o NAME,SIZE,FSTYPE,LABEL,PARTUUID,MOUNTPOINTS /dev/mmcblk0
sudo parted /dev/mmcblk0 unit s print free
```

**Stop unless** this is the scratch card, the partition table is `msdos` with 512-byte logical sectors, only partitions 1 and 2 exist as above, and one **Free Space** row after partition 2 covers **every sector from 16777216 through 17825791 inclusive**. This example reserves 512 MiB starting at 8 GiB, leaving room before it for later Linux growth. If Linux already expanded, reimage the scratch card and correct step 1. Never shrink a mounted root filesystem or overwrite an existing partition.

```sh
sudo parted -s /dev/mmcblk0 unit s mkpart primary fat32 16777216s 17825791s
sudo parted /dev/mmcblk0 unit s print free
lsblk -bo NAME,START,SIZE,FSTYPE,LABEL,MOUNTPOINTS /dev/mmcblk0
```

Check that partitions 1 and 2 are unchanged and the kernel shows the **new, unmounted** `mmcblk0p3` at sector `16777216`, size `536870912` bytes. If the kernel still shows the old table, reboot normally and inspect again. Do not repeat `mkpart`. Only after confirming the new partition, format it once.

```sh
sudo mkfs.fat -F 32 -n QNXTRIAL /dev/mmcblk0p3
```

Leave it out of `/etc/fstab`. The unexpanded Linux root has little free space. Use RAM for staging.

## 4. Set up key-only SSH and SFTP

In WSL, create a dedicated client key. Keep the private key in WSL. Use an SSH agent for a passphrase-protected key because the runner uses batch mode. Reuse an existing dedicated key if you have one.

```sh
lab=$HOME/.ssh/score-vision-pi5
install -d -m 700 "$lab"
ssh-keygen -t ed25519 -f "$lab/id_ed25519"
eval "$(ssh-agent -s)"
ssh-add "$lab/id_ed25519"
cat "$lab/id_ed25519.pub"
```

On the Pi over UART, install just that **public** line in the new account. Replace the placeholder before pasting.

```sh
install -d -m 700 ~/.ssh
cat > ~/.ssh/authorized_keys <<'KEY'
PASTE_THE_WORKSTATION_PUBLIC_KEY_HERE
KEY
chmod 600 ~/.ssh/authorized_keys
sudo ssh-keygen -A
awk '{print "pi5", $1, $2}' /etc/ssh/ssh_host_ed25519_key.pub
```

Copy the resulting **server** line `pi5 ssh-ed25519 AAAA…` from the trusted serial console into `$lab/known_hosts` in WSL. Keep it on one line. If a previous pin differs, verify the board and any reimage locally before replacing it.

On the Pi create `/etc/ssh/sshd_config.d/10-visionlab.conf` with `sudoedit`. Replace the example subnet with the **approved IPv4 source range as seen by the Pi**. WSL may use the Windows host's address.

```text
AddressFamily inet
AllowUsers visionlab@192.0.2.0/24
AuthenticationMethods publickey
PubkeyAuthentication yes
PasswordAuthentication no
KbdInteractiveAuthentication no
PermitRootLogin no
DisableForwarding yes
X11Forwarding no
PermitTunnel no
PermitUserEnvironment no
```

With Ethernet still unplugged, validate the configuration. Check that the effective settings match the file, especially `allowusers` and `authenticationmethods`. The stock SSH configuration includes the SFTP subsystem.

```sh
sudo install -d -m 755 /run/sshd
sudo sshd -t
sudo sshd -T | grep -E '^(allowusers|authenticationmethods|passwordauthentication|kbdinteractiveauthentication|permitrootlogin|disableforwarding|subsystem) '
```

Only with approval to run SSH on this network, run `sudo systemctl enable --now ssh`, connect Ethernet and get the Pi's address with `ip -4 -br addr`. In WSL save this as `$lab/config`, substituting that address. The alias matches the server key copied from UART.

```sshconfig
Host pi5
    HostName 192.0.2.42
    User visionlab
    IdentityFile ~/.ssh/score-vision-pi5/id_ed25519
    IdentitiesOnly yes
    HostKeyAlias pi5
    UserKnownHostsFile ~/.ssh/score-vision-pi5/known_hosts
    StrictHostKeyChecking yes
    BatchMode yes
```

```sh
chmod 600 "$lab/config" "$lab/known_hosts"
ssh -F "$lab/config" pi5 'id && python3 --version && df -h /dev/shm'
printf 'pwd\n' | sftp -F "$lab/config" -b - pi5
```

Expect `visionlab`, Python 3.11 or newer and an SFTP working directory. Keep the local console available until these work.

## 5. Install the initial QNX files

In WSL set `DISTDIR` to the absolute SDK staging directory. Build the audited synthetic firmware image.

```sh
bazel build --lockfile_mode=error --config=qnx-aarch64 --define=vision_logging=diagnostic \
  --distdir="$DISTDIR" //deploy/qnx/rpi5:image
```

Run the [firmware boot files shell block](../../deploy/qnx/rpi5/README.md#firmware-boot-files) in the same shell to populate `$boot_dir`. **Keep Pi OS's own `config.txt` on partition 1.** Only partition 3 gets the project's `config.txt`. Use the [installer](../../deploy/qnx/rpi5/tryboot/install.py) locally to generate the manifest and verify the exact file set and seven fixed hashes.

```sh
python3 - "$boot_dir" <<'PY'
from pathlib import Path
import sys
from deploy.qnx.rpi5.tryboot import install

root = Path(sys.argv[1])
manifest = root / "SHA256SUMS"
manifest.write_text(install.checksums(install.digest(root / install.IMAGE)))
install.check_assets(root)
print(install.digest(manifest))
PY
```

Save the printed manifest digest. Stop on any error. Upload to a private RAM directory and note the printed path.

```sh
stage=$(ssh -F "$lab/config" pi5 'mktemp -d /dev/shm/qnx-XXXXXXXX')
echo "$stage"
```

Continue only if the path starts with `/dev/shm/qnx-`.

```sh
sftp -F "$lab/config" -b - pi5 <<EOF
lcd "$boot_dir"
cd "$stage"
put COPYING.linux
put *.dtb
put config.txt
put ifs-rpi5.bin
put -R overlays
put SHA256SUMS
EOF
```

On the Pi over UART or in an interactive `ssh -t -F "$lab/config" pi5` session, substitute the printed directory. Compare the digest with WSL and require eight `OK` results.

```sh
cd /dev/shm/qnx-XXXXXXXX
sha256sum SHA256SUMS
sha256sum -c SHA256SUMS
lsblk -o NAME,FSTYPE,LABEL,MOUNTPOINTS /dev/mmcblk0
```

Confirm `mmcblk0p3` is unmounted and labelled `QNXTRIAL`. Use a fresh mount point. Stop on any failure. The first listing should be empty.

```sh
slot=$(mktemp -d)
sudo mount -t vfat -o nosuid,nodev,noexec /dev/mmcblk0p3 "$slot"
ls -A "$slot"
```

Copy only the staged files, then check them against the RAM manifest after a read-only remount.

```sh
sudo cp -R COPYING.linux *.dtb config.txt ifs-rpi5.bin overlays SHA256SUMS "$slot/"
sudo umount "$slot"
sudo mount -t vfat -o ro,nosuid,nodev,noexec /dev/mmcblk0p3 "$slot"
cmp SHA256SUMS "$slot/SHA256SUMS"
(cd "$slot" && sha256sum -c SHA256SUMS && find . && df -B1 .)
sudo umount "$slot"
rmdir "$slot"
cd
```

Require exactly the eight verified files and `SHA256SUMS`, with no extras such as Windows metadata. The next install needs **more than the incoming IFS size plus 1 MiB free** alongside the current files. The upload must also fit in `/dev/shm`. Rebooting Linux below clears the staging directory.

## 6. Select Pi OS by default and check the board

On the Pi, check for an existing `/boot/firmware/autoboot.txt`. If it differs, stop and investigate. On the fresh card create it with exactly these lines, including the final newline.

```sh
sudo tee /boot/firmware/autoboot.txt <<'EOF'
[all]
tryboot_a_b=1
boot_partition=1
[tryboot]
boot_partition=3
EOF
```

This [selector](https://www.raspberrypi.com/documentation/computers/config_txt.html#autoboot-txt) uses partition 3's normal `config.txt` only for a requested trial. Run **`sudo reboot`** for an ordinary Linux boot. Watch for `Trying partition: 1` and wait for the login prompt. Leave the UART logged out and close the terminal so Windows releases the port.

In WSL set `CARD` to your recorded MBR ID and `PORT` to the probe's COM name, for example `COM5`. Check the mounts and SFTP again, then pair SSH with the UART.

```sh
ssh -F "$lab/config" pi5 'lsblk -o NAME,FSTYPE,LABEL,PARTUUID,MOUNTPOINTS /dev/mmcblk0'
printf 'pwd\n' | sftp -F "$lab/config" -b - pi5
python3 -m deploy.qnx.rpi5.tryboot.run --card "$CARD" --port "$PORT" --check
```

Expect `partition 1, tryboot=0`, `SSH and UART match` and a successful exit. The check verifies partition IDs, labels, filesystems, mounts, selector, boot flags and the UART challenge. It can restore the idle console speed. It skips SFTP, sudo, firmware log inspection, partition 3 file and free-space checks, installation and reboot. A full install checks the fixed files and available space before writing, then verifies the new IFS and manifest on read-back.

With permission to deploy and reboot, start with the [synthetic trial](../../deploy/qnx/rpi5/tryboot/README.md#run-a-trial) or [Lifecycle startup check](pi5-lifecycle.md#observe-startup). Keep the probe attached and be ready to reset a hung board. [Troubleshooting](../../deploy/qnx/rpi5/tryboot/README.md#if-a-trial-fails)
