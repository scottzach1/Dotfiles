#!/bin/sh
# Builds hover.c to where config.jsonc looks for it. Without it, the bar has no popups.
set -e
out=$HOME/.local/lib/waybar/hover.so
mkdir -p "${out%/*}"
# A new file each time, because writing to the one that Waybar has loaded would crash it.
# shellcheck disable=SC2046
cc -shared -fPIC -O2 -Wall -Wextra -o "$out.new" "$(dirname "$0")/hover.c" $(pkg-config --cflags --libs gtk+-3.0)
mv "$out.new" "$out"
