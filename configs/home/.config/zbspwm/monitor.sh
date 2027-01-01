#!/bin/sh
# The Odyssey G9 says that it prefers 3840x1080, so choose its real mode, at up to 120 Hz.
wlr-randr --json | jq -r '.[] | .name as $name
	| [.modes[] | select(.width == 5120 and .height == 1440 and .refresh < 121)]
	| max_by(.refresh) | select(. != null and (.current | not))
	| "\($name) \(.width)x\(.height)@\(.refresh)Hz"' |
	while read -r name mode; do
		echo "monitor: $name $mode"
		# River does not tell a lock screen about its new size. It makes a new one for a screen
		# that comes back, and the session stays locked in between.
		pidof -q hyprlock && wlr-randr --output "$name" --off
		wlr-randr --output "$name" --on --mode "$mode"
	done

# The Dell S2725QC is 4K at 27 inches, so everything on it is too small. Others keep their scale.
wlr-randr --json | jq -r '.[] | select(.enabled and .model == "DELL S2725QC" and .scale != 1.5) | .name' |
	while read -r name; do
		echo "monitor: $name scale 1.5"
		wlr-randr --output "$name" --scale 1.5
	done
