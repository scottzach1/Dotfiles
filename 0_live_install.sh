#!/bin/bash
# Installs Arch Linux on an empty disk, from the live ISO. Everything on that disk is erased.
# It asks for the settings below. Set one to change its default: SWAP_SIZE=16G ./0_live_install.sh
cd "$(dirname "$0")" || exit
source ./lib.sh

DISK=${DISK:-}
NEW_HOSTNAME=${NEW_HOSTNAME:-desktop}
NEW_USER=${NEW_USER:-zaci}
SWAP_SIZE=${SWAP_SIZE:-32G} # At least the size of the memory, to hibernate
TIMEZONE=${TIMEZONE:-Pacific/Auckland}
LOCALES=("en_NZ.UTF-8" "en_US.UTF-8") # The first is the language of the system
KEYMAP=${KEYMAP:-us}

cleanup() {
	local code=$?
	((code == 0)) && return
	set +e
	warn "The installation stopped. Unmounting, so that you can run it again"
	umount -R /mnt 2>/dev/null
	swapoff /dev/vg0/swap 2>/dev/null
	vgchange -an vg0 2>/dev/null
	cryptsetup close luks 2>/dev/null
}

checks() {
	((EUID == 0)) || die "Run this as root, from the live ISO"
	[[ -d /run/archiso ]] || die "This is not the Arch live ISO"
	[[ -d /sys/firmware/efi/efivars ]] || die "Start the ISO in UEFI mode"
	online
}

settings() {
	info "Disks:"
	lsblk -dpo NAME,SIZE,MODEL,TRAN -e 7,11
	while [[ ! -b $DISK ]]; do read -rp "Disk to erase and install on, such as /dev/nvme0n1: " DISK; done
	[[ $(lsblk -dno TYPE "$DISK") == disk ]] || die "$DISK is not a whole disk"
	[[ -z $(lsblk -no MOUNTPOINTS "$DISK" | xargs) ]] || die "$DISK is in use"

	ask NEW_HOSTNAME "Name of this computer"
	ask NEW_USER "User name"
	ask SWAP_SIZE "Swap size"
	ask TIMEZONE "Time zone"
	[[ -f /usr/share/zoneinfo/$TIMEZONE ]] || die "There is no time zone $TIMEZONE"
}

prepare_disk() {
	local answer
	warn "This erases everything on $DISK:"
	lsblk -o NAME,SIZE,FSTYPE,LABEL "$DISK"
	read -rp "Type $DISK again to continue: " answer
	[[ $answer == "$DISK" ]] || die "Cancelled. Nothing was changed"

	info "Partitioning"
	wipefs -aq "$DISK"
	parted -s "$DISK" mklabel gpt \
		mkpart ESP fat32 1MiB 1025MiB set 1 esp on \
		mkpart luks 1025MiB 100%
	udevadm settle
	mapfile -t parts < <(partitions "$DISK")
	mkfs.fat -F32 "${parts[0]}"

	info "Encrypting. Choose the password that unlocks the disk at startup"
	cryptsetup luksFormat --batch-mode --verify-passphrase "${parts[1]}"
	info "Enter it again to open the disk"
	cryptsetup open "${parts[1]}" luks

	pvcreate -q /dev/mapper/luks
	vgcreate -q vg0 /dev/mapper/luks
	lvcreate -q -W y -y -L "$SWAP_SIZE" -n swap vg0
	lvcreate -q -W y -y -l 100%FREE -n root vg0
	mkfs.ext4 -q /dev/vg0/root
	mkswap -q /dev/vg0/swap

	mount /dev/vg0/root /mnt
	mount --mkdir "${parts[0]}" /mnt/boot
	swapon /dev/vg0/swap
}

install_base() {
	local list ucode=intel-ucode
	grep -q AuthenticAMD /proc/cpuinfo && ucode=amd-ucode
	mapfile -t list < <(packages packages-pacstrap.lst)
	info "Installing the base system"
	# The initramfs needs these, so they come before the packages.
	mkdir -p /mnt/etc/mkinitcpio.conf.d
	echo "KEYMAP=$KEYMAP" >/mnt/etc/vconsole.conf
	echo "HOOKS=(base udev autodetect microcode modconf kms keyboard keymap consolefont block encrypt lvm2 resume filesystems fsck)" \
		>/mnt/etc/mkinitcpio.conf.d/luks.conf
	pacstrap -K /mnt "${list[@]}" "$ucode"

	genfstab -U /mnt >>/mnt/etc/fstab
	sed -i '0,/relatime/s//noatime/' /mnt/etc/fstab # Less wear on the SSD
	echo "tmpfs /tmp tmpfs rw,noatime,nodev,nosuid 0 0" >>/mnt/etc/fstab
}

configure() {
	local locale uuid
	info "Configuring"
	ln -sf "/usr/share/zoneinfo/$TIMEZONE" /mnt/etc/localtime
	arch-chroot /mnt hwclock --systohc
	for locale in "${LOCALES[@]}"; do sed -i "s/^#\s*\($locale \)/\1/" /mnt/etc/locale.gen; done
	arch-chroot /mnt locale-gen
	echo "LANG=${LOCALES[0]}" >/mnt/etc/locale.conf
	echo "$NEW_HOSTNAME" >/mnt/etc/hostname

	uuid=$(blkid -s UUID -o value "${parts[1]}")
	sed -i -e "s|^GRUB_CMDLINE_LINUX=.*|GRUB_CMDLINE_LINUX=\"cryptdevice=UUID=$uuid:luks:allow-discards resume=/dev/vg0/swap\"|" \
		-e 's/^GRUB_TIMEOUT=.*/GRUB_TIMEOUT=0/' \
		-e 's/^#\?GRUB_DISABLE_OS_PROBER=.*/GRUB_DISABLE_OS_PROBER=false/' /mnt/etc/default/grub
	arch-chroot /mnt grub-install --target=x86_64-efi --efi-directory=/boot --bootloader-id=Arch
	arch-chroot /mnt grub-mkconfig -o /boot/grub/grub.cfg

	arch-chroot /mnt useradd -m -G wheel -s /usr/bin/fish "$NEW_USER"
	echo '%wheel ALL=(ALL:ALL) ALL' >/mnt/etc/sudoers.d/wheel
	chmod 440 /mnt/etc/sudoers.d/wheel
	arch-chroot /mnt systemctl enable NetworkManager systemd-timesyncd

	info "Copying these dotfiles to ~/Clone/Github/dotfiles"
	mkdir -p "/mnt/home/$NEW_USER/Clone/Github"
	cp -R . "/mnt/home/$NEW_USER/Clone/Github/dotfiles"
	arch-chroot /mnt chown -R "$NEW_USER:$NEW_USER" "/home/$NEW_USER/Clone"
}

# A typing mistake should not end the installation this late, so ask again.
passwords() {
	local user
	for user in root "$NEW_USER"; do
		info "Password for $user"
		until arch-chroot /mnt passwd "$user"; do warn "Try again"; done
	done
}

trap cleanup EXIT
checks
settings
prepare_disk
install_base
configure
passwords

umount -R /mnt
swapoff /dev/vg0/swap
info "Done. After the restart, log in as $NEW_USER and run: ~/Clone/Github/dotfiles/1_post_install.sh"
if confirm "Restart now?"; then reboot; fi
