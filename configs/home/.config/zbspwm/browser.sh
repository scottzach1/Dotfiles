#!/bin/sh
# Opens links in the browser, and goes to the window that gets the tab.
#   browser.sh APP_ID COMMAND [LINK]...
#   browser.sh --setup    makes links use this. Run it again after changing the default browser.
# The browser asks for that itself, but river 0.5.2 ignores it, so a link seems to do nothing.
# Not needed any more once river has https://codeberg.org/river/river/issues/1281.

if [ "$1" = --setup ]; then
	name=$(xdg-settings get default-web-browser)
	from=/usr/share/applications/$name
	to=${XDG_DATA_HOME:-$HOME/.local/share}/applications/$name
	if [ -z "$name" ] || [ ! -f "$from" ]; then
		echo "browser.sh: there is no $from" >&2
		exit 1
	fi
	mkdir -p "${to%/*}"
	# Only what opens links, not the other actions. This entry comes before the one of the system.
	sed "s|^Exec=\(.*%[uU].*\)|Exec=$(realpath "$0") ${name%.desktop} \1|" "$from" >"$to"
	echo "browser.sh: links open through $to"
	exit
fi

# Programs that systemd starts do not look there for zbspc.
PATH=$PATH:$HOME/.local/bin
id=$1
shift
# Without a link there is only the command.
if [ $# -gt 1 ]; then
	# Browsers use their last window, which is also the last one that had the focus.
	for node in $(zbspc wm -d 2>/dev/null | jq -r '.history.places | reverse[].node // empty'); do
		[ "$(zbspc query -T -n "$node" 2>/dev/null | jq -r .client.className)" = "$id" ] || continue
		zbspc node "$node" -g hidden=off
		zbspc node "$node" -f
		break
	done
fi
exec "$@"
