#!/bin/sh
# Opens links in Chrome, and goes to the window that gets the tab.
# Chrome asks for that itself, but river 0.5.2 ignores it, so the link seems to do nothing.
# ~/.local/share/applications/google-chrome.desktop runs this for links from any program.
# Programs that systemd starts do not look there for zbspc.
PATH=$PATH:$HOME/.local/bin
if [ $# -gt 0 ]; then
	# Chrome uses its last window, which is also the last one that had the focus.
	for node in $(zbspc wm -d 2>/dev/null | jq -r '.history.places | reverse[].node // empty'); do
		[ "$(zbspc query -T -n "$node" 2>/dev/null | jq -r .client.className)" = google-chrome ] || continue
		zbspc node "$node" -g hidden=off
		zbspc node "$node" -f
		break
	done
fi
exec /usr/bin/google-chrome-stable "$@"
