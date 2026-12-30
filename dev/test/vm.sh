#!/usr/bin/env bash
# Installs everything on an empty disk in a virtual machine, from the Arch ISO to the login screen.
# Needs QEMU, OVMF, python-pexpect, about 30 GB in ~/.cache/dotfiles-vm, and /dev/kvm, or it takes hours.
# Usage: dev/test/vm.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

work=${XDG_CACHE_HOME:-$HOME/.cache}/dotfiles-vm
mirror=https://geo.mirror.pkgbuild.com/iso/latest iso=archlinux-x86_64.iso
mkdir -p "$work"
curl -sSf --retry 3 -o "$work/sums" "$mirror/sha256sums.txt"
expected=$(awk -v iso="$iso" '$2 == iso' "$work/sums")
[[ -n $expected ]] || { echo "The mirror has no checksum for $iso" && exit 1; }
if ! (cd "$work" && sha256sum --check --status <<<"$expected" 2>/dev/null); then
	curl -sSfL --retry 3 -o "$work/$iso" "$mirror/$iso"
	(cd "$work" && sha256sum --check --quiet <<<"$expected")
fi
bsdtar -xf "$work/$iso" -C "$work" arch/boot/x86_64

for firmware in /usr/share/edk2/x64/OVMF_{CODE,VARS}.4m.fd /usr/share/OVMF/OVMF_{CODE,VARS}_4M.fd; do
	[[ -f $firmware ]] || continue
	case $firmware in
	*CODE*) cp "$firmware" "$work/code.fd" ;;
	*VARS*) cp "$firmware" "$work/vars.fd" ;;
	esac
done
rm -f "$work/disk.img"
truncate -s 60G "$work/disk.img"
trap 'rm -f "$work/disk.img"' EXIT
python3 dev/test/vm.py "$work" "$PWD"
