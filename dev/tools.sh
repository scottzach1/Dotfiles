#!/usr/bin/env bash
# Installs the tools in dev/tools.txt into a private directory and prints it.
# Every program is checked on every run, so a damaged one is replaced.
set -euo pipefail

bin="${XDG_CACHE_HOME:-$HOME/.cache}/dotfiles-tools/bin"
mkdir -p "$bin"

matches() { echo "$1  $2" | sha256sum --check --status 2>/dev/null; }

fetch() (
	name=$1 program_sum=$2 archive_sum=$3 url=https://github.com/$4
	matches "$program_sum" "$bin/$name" && exit
	tmp=$(mktemp -d "$bin/.$name.XXXXXX")
	trap 'rm -r "$tmp"' EXIT
	curl --proto '=https' --tlsv1.2 -sSfL --retry 3 -o "$tmp/archive" "$url" || exit 1
	matches "$archive_sum" "$tmp/archive" || {
		echo "$name: the download has the wrong checksum" >&2
		exit 1
	}
	mkdir "$tmp/out"
	case $url in
	*.zip) unzip -q "$tmp/archive" -d "$tmp/out" ;;
	*.tar.gz) tar -xzf "$tmp/archive" -C "$tmp/out" ;;
	*) mv "$tmp/archive" "$tmp/out/$name" ;; # The program itself
	esac || exit 1
	program=$(find "$tmp/out" -type f -name "$name" -print -quit)
	matches "$program_sum" "$program" || {
		echo "$name: the program has the wrong checksum" >&2
		exit 1
	}
	chmod 755 "$program" && mv -f "$program" "$bin/$name"
)

pids=()
while read -r name program_sum archive_sum url; do
	[[ $name == \#* ]] && continue
	fetch "$name" "$program_sum" "$archive_sum" "$url" &
	pids+=("$!")
done <"$(dirname "$0")/tools.txt"
failed=0
for pid in "${pids[@]}"; do wait "$pid" || failed=1; done
[ "$failed" = 0 ] || exit 1
echo "$bin"
