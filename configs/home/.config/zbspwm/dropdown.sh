#!/bin/sh
# Shows or hides the dropdown terminal, and opens a new one if it was closed.
bspc scratchpad scratchpad.dropdown 2>/dev/null && exit
# Pressing the hotkey again before it appears must not open a second one.
exec flock -n -o "$XDG_RUNTIME_DIR/zbspwm-dropdown.lock" sh -c '
	# The usual rule hides it, for the one that starts at login. This one should be seen.
	bspc rule -a scratchpad.dropdown -o sticky=on state=floating hidden=off
	exec ghostty --class=scratchpad.dropdown --window-decoration=none --window-width=115 --window-height=46
'
