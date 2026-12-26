#!/bin/sh
# The Odyssey G9 says that it prefers 3840x1080, so choose its real mode, at up to 120 Hz.
wlr-randr --json | jq -r '.[] | .name as $name
	| [.modes[] | select(.width == 5120 and .height == 1440 and .refresh < 121)]
	| max_by(.refresh) | select(. != null and (.current | not))
	| "\($name) \(.width)x\(.height)@\(.refresh)Hz"' |
	while read -r name mode; do
		echo "monitor: $name $mode"
		wlr-randr --output "$name" --mode "$mode"
	done
