#!/bin/bash
# Opens an installed system from the live ISO, to repair it. Leave the shell to unmount it.
cd "$(dirname "$0")" || exit
source ./lib.sh

((EUID == 0)) || die "Run this as root, from the live ISO"
luks=${1:-$(blkid -t TYPE=crypto_LUKS -o device | head -n1)}
[[ -b $luks ]] || die "No encrypted partition found. Usage: $0 /dev/nvme0n1p2"

info "Opening $luks"
cryptsetup open "$luks" luks
trap 'set +e; umount -R /mnt; vgchange -an vg0; cryptsetup close luks' EXIT
vgchange -ay vg0
mount /dev/vg0/root /mnt
arch-chroot /mnt mount /boot
arch-chroot /mnt || true
