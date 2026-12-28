#!/bin/sh
# Prints one desktop for Waybar, as JSON:  desktops.sh NAME ICON
# Its class is focused, occupied, empty or urgent; the colours are in ~/.config/waybar/style.css.
# "desktops.sh layout" prints [M] while the desktop on screen is in monocle.
zbspc subscribe report | awk -v want="$1" -v icon="$2" '{
	line = "{\"text\": \"\"}"
	n = split(substr($0, 2), item, ":")
	for (i = 1; i <= n; i++) {
		kind = substr(item[i], 1, 1); name = substr(item[i], 2)
		if (want == "layout") {
			if (kind == "L" && name == "M") line = "{\"text\": \"[M]\"}"
		} else if (name == want && kind ~ /[OFUofu]/) {
			class = kind ~ /[OFU]/ ? "focused" : kind == "o" ? "occupied" : kind == "u" ? "urgent" : "empty"
			line = "{\"text\": \"" icon "\", \"class\": \"" class "\"}"
		}
	}
	if (line != last) { print line; fflush(); last = line }
}'
