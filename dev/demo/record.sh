#!/usr/bin/env bash
# Records screenshots/demo.webp, which the README shows: this configuration, in a session
# that nobody sees and with an empty home folder, so that nothing personal gets into the picture.
# Needs the desktop of this repository, bubblewrap, ImageMagick, wf-recorder and fastfetch.
# Usage: dev/demo/record.sh
set -euo pipefail
cd "$(dirname "$0")/../.."

work=$(mktemp -d "${XDG_CACHE_HOME:-$HOME/.cache}/demo.XXXXXX")
trap 'rm -rf "$work"' EXIT
home=$work/home
mkdir -p "$home/.local/bin" "$work/out"
cp -R configs/home/. "$home"
cp "$(command -v zbspwm)" "$(command -v zbspc)" "$home/.local/bin"
# The hotkeys and settings use its old name.
ln -s zbspc "$home/.local/bin/bspc"
# The plugins, and something to look at.
cp -R ~/.local/share/nvim "$home/.local/share/nvim"
git clone -q --depth 30 https://github.com/scottzach1/zbspwm.git "$home/zbspwm"

config=$home/.config
# No network name or address, and nothing that belongs to a real session.
sed -i 's/"format-\(wifi\|ethernet\|disconnected\)": "[^"]*"/"format-\1": "󰖩 online"/' "$config/waybar/config.jsonc"
sed -i -E '/^\t(hypridle|.*keep-awake|\/usr\/lib\/polkit|nm-applet|blueman-applet|mako) ?/d; /^\t\(sleep 2; /d; /^\t\($/,/^\t\) &$/d' \
	"$config/zbspwm/bspwmrc"
# A little slower than usual, or it would be over within two pictures.
sed -i 's/animation_duration .*/animation_duration 200/' "$config/zbspwm/bspwmrc"
# Larger text, and no messages over the windows.
sed -i 's/^font-size.*/font-size = 14/' "$config/ghostty/config"
printf 'app-notifications = no-config-reload\nresize-overlay = never\n' >>"$config/ghostty/config"
# No pager, and only these facts: by default fastfetch also shows the address of the computer.
echo 'function fastfetch; command fastfetch -l arch_small -s OS:Kernel:Shell:WM:Terminal:Break:Colors; end' \
	>"$config/fish/functions/fastfetch.fish"
git config --file "$home/.gitconfig" core.pager cat
# The side of the ultrawide wallpaper with the knight, and only a few programs in the launcher.
magick /usr/share/backgrounds/falseWallpaper.png -gravity east -crop 2560x1440+0+0 +repage "$work/dark.png"
mkdir "$work/applications"
cp /usr/share/applications/{com.mitchellh.ghostty,firefox,gimp,mpv,org.neovim.nvim,thunar}.desktop "$work/applications"

timeout 100 bwrap --clearenv --unshare-pid --die-with-parent \
	--ro-bind / / --dev-bind /dev /dev --proc /proc --tmpfs /tmp --tmpfs /run/user --tmpfs /home --tmpfs /opt \
	--bind "$home" /home/demo --bind "$work/out" /home/out --ro-bind dev/demo/session.sh /home/session.sh \
	--ro-bind "$work/dark.png" /usr/share/backgrounds/falseWallpaper.png \
	--ro-bind "$work/applications" /usr/share/applications \
	--perms 700 --dir "/run/user/$UID" --ro-bind "$(dirname "$(command -v wf-recorder)")" /opt/recorder \
	--ro-bind "$(dirname "$(command -v fastfetch)")" /opt/fetch \
	--setenv PATH /home/demo/.local/bin:/opt/recorder:/opt/fetch:/usr/bin \
	--setenv HOME /home/demo --setenv XDG_RUNTIME_DIR "/run/user/$UID" --setenv LANG C.UTF-8 \
	--setenv SHELL /usr/bin/fish --setenv XDG_CURRENT_DESKTOP river --setenv XDG_SESSION_TYPE wayland \
	--setenv WLR_BACKENDS headless --setenv WLR_LIBINPUT_NO_DEVICES 1 --chdir /home/demo \
	dbus-run-session -- river -no-xwayland -c "bash /home/session.sh >/home/out/log 2>&1" >"$work/out/river.log" 2>&1 || true
[[ -s $work/out/demo.mkv ]] || { cat "$work/out/log" && exit 1; }
[[ -z ${KEEP-} ]] || cp "$work"/out/* "$KEEP"

ffmpeg -v error -y -i "$work/out/demo.mkv" -vf "fps=20,scale=1200:-1:flags=lanczos" \
	-c:v libwebp_anim -loop 0 -quality 65 -compression_level 4 screenshots/demo.webp
stat -c '%n: %s bytes' screenshots/demo.webp
