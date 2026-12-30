# shellcheck shell=bash
# Shared by the scripts in this folder. Source it, do not run it.
set -euo pipefail

RED='\033[0;31m' GREEN='\033[0;32m' YELLOW='\033[1;33m' NC='\033[0m'
info() { echo -e "${GREEN}==>${NC} $*"; }
warn() { echo -e "${YELLOW}==> $*${NC}"; }
die() {
	echo -e "${RED}==> $*${NC}" >&2
	exit 1
}

# ask VARIABLE "question": Enter keeps the current value.
ask() {
	local -n value=$1
	local answer
	read -rp "$2 [$value] " answer
	value=${answer:-$value}
}

confirm() {
	local answer
	read -rp "$1 (y/N) " answer
	[[ $answer =~ ^[Yy]$ ]]
}

# Asks two servers, because either can be down.
online() {
	local url
	for url in https://geo.mirror.pkgbuild.com https://archlinux.org; do
		curl -sfI --max-time 10 "$url" >/dev/null && return
	done
	die "No internet connection. For Wi-Fi, run iwctl"
}

# Package names from a list, without comments.
packages() { sed 's/#.*//' "$@" | xargs -n1; }

# The partitions of a disk, in order: /dev/sda1, or /dev/nvme0n1p1.
partitions() { lsblk -lnpo NAME,TYPE "$1" | awk '$2 == "part" { print $1 }' | sort -V; }

# personal FILE: prints a file of configs/, with this user in place of zaci where it matters.
personal() {
	case $1 in
	*/greetd/zgreeter.toml | */clamav-scan.service | */google-chrome.desktop)
		sed "s|/home/zaci|$HOME|; s/^\(user = \"\|User=\)zaci/\1$USER/; s|/run/user/1000/|/run/user/$UID/|" "$1"
		;;
	*) cat "$1" ;;
	esac
}

# Whether an installed file matches the one in configs/. Light and dark mode change some files,
# which match in either mode.
same_config() {
	local theme='^gtk-(theme-name|icon-theme-name|application-prefer-dark-theme)=' other
	cmp -s "$1" "$2" && return
	[[ -r $2 ]] || return 1
	case $1 in
	*/waybar/colors.css | */mako/config | */fuzzel/fuzzel.ini | */hypr/hyprlock-theme.conf)
		for other in "$(dirname "$1")"/*; do
			[[ -f $other ]] && cmp -s "$other" "$2" && return
		done
		return 1
		;;
	*/gtk-3.0/settings.ini) cmp -s <(grep -vE "$theme" "$1") <(grep -vE "$theme" "$2") ;;
	*) cmp -s <(personal "$1") "$2" ;;
	esac
}
