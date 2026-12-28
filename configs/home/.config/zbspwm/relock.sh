#!/bin/sh
# Restarts the lock screen if it is open, because it only reads its colours when it starts.
# River stays locked in between, and gives the locked session to the new one.
killall -q -KILL hyprlock || exit 0
tries=0
while pidof -q hyprlock && [ "$tries" -lt 40 ]; do
	tries=$((tries + 1))
	sleep 0.05
done
# In a unit of its own, so that it does not end together with darkman.
systemd-run --user --quiet --collect hyprlock
