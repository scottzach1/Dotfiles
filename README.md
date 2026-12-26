# dotfiles

This is a compilation of different dotfiles (unix configuration files) that I
use on my Linux machines.

In the future I will try to automate with a script and list all required dependencies.

## Setup Instructions

### Live ISO

1. Boot from live Arch ISO in UEFI mode
2. Update pacman package databases

   ```shell
   pacman -Syy
   ```

3. Install git

   ```shell
   pacman -S git
   ```

4. Clone this repository

   ```shell
   git clone https://github.com/scottzach1/dotfiles.git && cd dotfiles
   ```

5. Update configuration in [0_live_install.sh](0_live_install.sh)

   ```shell
   # Configuration variables
   TARGET_DISK="XXX"  # /dev/nvme0n1
   SWAP_SIZE="16G"
   HOSTNAME="desktop"
   USERNAME="zaci"
   TIMEZONE="Pacific/Auckland"
   LOCALE="en_NZ.utf8"
   KEYMAP="us"
   ```

6. Run live install script

   ```shell
   bash 0_live_install.sh
   ```

### Post Install

1. Reboot into Arch Linux
2. Run post install script

   ```shell
   bash 1_post_install.sh
   ```

## Wayland with zbspwm

The desktop runs [river](https://codeberg.org/river/river) with zbspwm, my rewrite
of bspwm for it. Nothing uses X11, and Xwayland is off. The zbspwm repository is still
private, so build it there and install both programs:

```shell
cargo build --release && install -t ~/.local/bin target/release/zbspwm target/release/bspc
```

- `greetd` shows the login screen with `tuigreet`, and starts river. The settings are in
  `/etc/greetd/config.toml`. For an application that needs X11, remove `-no-xwayland` there
- `~/.profile` sets the environment of the session. The login does not read the fish config
- `~/.config/river/init` starts the session, and zbspwm again if it crashes. The
  log is `~/.local/state/zbspwm.log`
- `~/.config/zbspwm/bspwmrc` has the settings, rules and programs to start
- `~/.config/zbspwm/sxhkdrc` has the hotkeys. `super + alt + r` reads both again

### Lock screen

`hypridle` locks with `hyprlock` after 1 minute, and turns the screen off after 2. The times
are in `~/.config/zbspwm/hypridle.conf`. Leave the pointer in the bottom left corner of a
screen to prevent both. `super + shift + x` locks at once.

### Light and dark

`darkman` switches between Catppuccin Latte and Mocha at sunrise and sunset, for the
coordinates in `~/.config/darkman/config.yaml`. `darkman toggle` switches by hand.

- `~/.local/share/{light,dark}-mode.d/desktop.sh` do the work: Waybar, mako, fuzzel,
  hyprlock, GTK and the wallpaper. Ghostty and Chrome follow the system setting themselves
- `awww` draws the wallpaper. Change the picture on the last line of each script

## Screenshot laptop w/ bspwm

<p align="center">
<img src="https://raw.githubusercontent.com/scottzach1/dotfiles/master/screenshots/laptop-bspwm.png">
</p>

## Screenshot laptop w/ i3wm + bumblebee status

<p align="center">
<img src="https://raw.githubusercontent.com/scottzach1/dotfiles/master/screenshots/laptop-i3wm.png">
</p>

## Screenshot desktop w/ bspwm

<p align="center">
<img src="https://raw.githubusercontent.com/scottzach1/dotfiles/master/screenshots/desktop-bspwm.png">
</p>

## Author

Zac Scott
