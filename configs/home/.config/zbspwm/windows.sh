#!/bin/sh
# Lets you pick a window with fuzzel, and focuses it.
list=$(bspc query -D | while read -r desktop; do bspc query -T -d "$desktop"; done |
	jq -r '.name as $desktop | .. | select(.client? != null)
		| "\(.id)\t\($desktop)  \(.client.className)  \(.client.title // .title // "" | gsub("[\t\n]"; " "))"')
[ -n "$list" ] || exit 0
index=$(printf '%s\n' "$list" | cut -f2- | fuzzel --dmenu --index) || exit 0
bspc node "$(printf '%s\n' "$list" | sed -n "$((index + 1))p" | cut -f1)" -g hidden=off -f
