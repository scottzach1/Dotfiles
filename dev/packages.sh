#!/usr/bin/env bash
# Checks that every package in the lists still exists. Needs Arch Linux. One that is gone
# would stop the installation. Usage: dev/packages.sh
cd "$(dirname "$0")/.." || exit 1
source ./lib.sh

failed=0
missing() {
	echo "$1: $2 does not exist any more"
	failed=1
}

available=$(pacman -Slq)
for list in packages-pacstrap.lst packages-pacman.lst; do
	for name in $(packages "$list"); do
		grep -qxF -- "$name" <<<"$available" || missing "$list" "$name"
	done
done

# The optional ones can come from either.
mapfile -t names < <(
	packages packages-paru.lst
	packages packages-extra.lst | grep -vxF -f <(echo "$available")
)
answer=$(curl -sSf --retry 3 --get "${names[@]/#/--data-urlencode=arg[]=}" https://aur.archlinux.org/rpc/v5/info)
for name in "${names[@]}"; do
	grep -qF "\"Name\":\"$name\"" <<<"$answer" || missing "packages-paru.lst or packages-extra.lst" "$name"
done

((failed)) || echo "Every package exists"
exit "$failed"
