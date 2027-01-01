#!/bin/sh
# How busy the NVIDIA GPU is, for Waybar. The class sets the colour in style.css.
command -v nvidia-smi >/dev/null || exit 0 # No output hides the module

nvidia-smi --id=0 --query-gpu=utilization.gpu --format=csv,noheader,nounits --loop=2 |
	while read -r busy; do
		case $busy in '' | *[!0-9]*) exit ;; esac # An error
		class=normal
		[ "$busy" -ge 70 ] && class=warning
		[ "$busy" -ge 90 ] && class=critical
		printf '{"text": "󰢮 %d%%", "class": "%s"}\n' "$busy" "$class"
	done
