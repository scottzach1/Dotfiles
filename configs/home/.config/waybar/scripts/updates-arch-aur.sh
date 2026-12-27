#!/bin/sh
# Number of updates for Waybar, from Arch and the AUR.
repo=$(checkupdates 2>/dev/null | wc -l)
aur=$(paru -Qua 2>/dev/null | wc -l)
updates=$((repo + aur))

if [ "$updates" -gt 0 ]; then
	echo "󰏔 $updates updates"
else
	echo "󰄬 up to date"
fi
