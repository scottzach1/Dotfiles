#!/bin/sh
# darkman light-mode hook — flip the whole desktop to Catppuccin Latte.
cfg="$HOME/.config"

# waybar (only when the colours change: a signal while it is still starting would end it)
if ! cmp -s "$cfg/waybar/colors-latte.css" "$cfg/waybar/colors.css"; then
    cp "$cfg/waybar/colors-latte.css" "$cfg/waybar/colors.css" && killall -q -SIGUSR2 waybar
fi

# mako
cp "$cfg/mako/config-latte" "$cfg/mako/config" 2>/dev/null && makoctl reload 2>/dev/null

# fuzzel (launched on demand — no reload needed)
cp "$cfg/fuzzel/fuzzel-latte.ini" "$cfg/fuzzel/fuzzel.ini" 2>/dev/null

# hyprlock (read when it locks)
cp "$cfg/hypr/hyprlock-latte.conf" "$cfg/hypr/hyprlock-theme.conf" 2>/dev/null

# kitty, if it has the theme files (live reload of every running instance)
cp "$cfg/kitty/theme-latte.conf" "$cfg/kitty/current-theme.conf" 2>/dev/null && pkill -SIGUSR1 -x kitty

# ghostty follows the portal natively — nothing to do.

# GTK3 + libadwaita/GTK4 preference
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
until awww query >/dev/null 2>&1 || [ "$tries" -ge 20 ]; do tries=$((tries + 1)); sleep 0.25; done
awww img "$HOME/.local/share/backgrounds/macos-big-sur-light.jpg" --transition-type fade --transition-duration 1
