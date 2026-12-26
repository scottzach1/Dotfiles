#!/bin/sh
# Turns the screens off or on:  screen.sh off|on
wlopm "--$1" '*'
[ "$1" = on ] || exit 0
# The Odyssey G9 disconnects while it is off, and returns a few seconds later in the wrong mode.
tries=0
while [ "$tries" -lt 20 ]; do
	sleep 0.5
	"$HOME/.config/zbspwm/monitor.sh"
	tries=$((tries + 1))
done
