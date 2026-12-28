#!/usr/bin/env bash
# What dev/demo/record.sh runs in its session. Every change comes from a key that is pressed.
set -euo pipefail

wlr-randr --output HEADLESS-1 --custom-mode 1600x900@60
# The portal starts by itself, and tells the terminals about light and dark.
dbus-update-activation-environment WAYLAND_DISPLAY XDG_CURRENT_DESKTOP
zbspwm --sxhkdrc ~/.config/zbspwm/sxhkdrc &
sleep 1
darkman run &
sleep 1
darkman set dark
sleep 5
zbspc desktop -f II
sleep 2

# press SECONDS ARGUMENTS: presses keys together with super, and waits.
press() {
	wtype -s 60 -M logo "${@:2}" -m logo
	sleep "$1"
}
# run SECONDS COMMAND: types it into a terminal, and waits. No capitals: they can go wrong.
run() {
	wtype -s 250 -d 45 "$2"
	sleep 0.4
	wtype -s 100 -k Return
	sleep "$1"
}
wf-recorder -y -r 60 -c libx264rgb -p crf=0 -p preset=ultrafast -f /home/out/demo.mkv &
recorder=$!
sleep 1
press 1 -k Return
run 1.2 'fastfetch'
press 1 -k Return
run 1.8 'nvim +1038 zbspwm/crates/core/src/tree.rs'
press 1 -k Return
run 0.3 'cd zbspwm'
run 1.5 'git log --graph --oneline -8'
press 1.2 -k g
press 0.7 -k space
wtype -s 200 -d 90 'fire'
sleep 1
wtype -k Escape
sleep 0.6
run 3 'lightmode'
run 2.5 'darkmode'
for _ in 1 2 3; do press 0.6 -M shift -k q -m shift; done
sleep 0.6
kill -INT "$recorder"
# It only ends with the next picture, and nothing moves any more.
while kill -0 "$recorder" 2>/dev/null; do
	zbspc desktop -f I
	sleep 0.2
	zbspc desktop -f II
	sleep 0.2
done
kill "$PPID"
