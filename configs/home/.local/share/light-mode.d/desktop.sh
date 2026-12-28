#!/bin/sh
# Switches the desktop to Catppuccin Latte. darkman runs this, or: darkman set light
cfg="$HOME/.config"

# Bar. Only when the colours change, because a signal ends it while it is still starting.
if ! cmp -s "$cfg/waybar/colors-latte.css" "$cfg/waybar/colors.css"; then
	cp "$cfg/waybar/colors-latte.css" "$cfg/waybar/colors.css" && killall -q -SIGUSR2 waybar
fi

# Notifications
cp "$cfg/mako/config-latte" "$cfg/mako/config" 2>/dev/null && makoctl reload 2>/dev/null

# Launcher. It reads this when it opens.
cp "$cfg/fuzzel/fuzzel-latte.ini" "$cfg/fuzzel/fuzzel.ini" 2>/dev/null

# Lock screen, also when it is open
if ! cmp -s "$cfg/hypr/hyprlock-latte.conf" "$cfg/hypr/hyprlock-theme.conf"; then
	cp "$cfg/hypr/hyprlock-latte.conf" "$cfg/hypr/hyprlock-theme.conf" && "$cfg/zbspwm/relock.sh"
fi

# GTK, and the setting that Ghostty and Chrome follow
if command -v gsettings >/dev/null 2>&1; then
	gsettings set org.gnome.desktop.interface color-scheme 'prefer-light'
	gsettings set org.gnome.desktop.interface gtk-theme 'Colloid-Light-Catppuccin'
	gsettings set org.gnome.desktop.interface icon-theme 'Papirus-Light'
fi
sed -i 's/^gtk-theme-name=.*/gtk-theme-name=Colloid-Light-Catppuccin/' "$cfg/gtk-3.0/settings.ini" 2>/dev/null
sed -i 's/^gtk-icon-theme-name=.*/gtk-icon-theme-name=Papirus-Light/' "$cfg/gtk-3.0/settings.ini" 2>/dev/null
sed -i 's/^gtk-application-prefer-dark-theme=.*/gtk-application-prefer-dark-theme=0/' "$cfg/gtk-3.0/settings.ini" 2>/dev/null

# Wallpaper. At login the daemon may still be starting, so give it up to 5 seconds.
[ -n "$WAYLAND_DISPLAY" ] || exit 0
tries=0
until awww query >/dev/null 2>&1 || [ "$tries" -ge 20 ]; do
	tries=$((tries + 1))
	sleep 0.25
done
awww img "$HOME/.local/share/backgrounds/macos-big-sur-light.jpg" --transition-type fade --transition-duration 1
