# dotfiles

My Arch Linux desktop: river and zbspwm on Wayland, with Waybar, Ghostty, fish and Neovim.
It switches between Catppuccin Latte and Mocha with the sun.

![Terminals open and tile, the launcher finds Firefox, and the whole desktop changes from dark to light and back](screenshots/demo.webp)

<details>
<summary>More screenshots</summary>

**Dark**

![Dark desktop](screenshots/desktop-dark.webp)

**Light**

![Light desktop](screenshots/desktop-light.webp)

**Ultrawide (32:9)**

![Ultrawide desktop](screenshots/ultrawide.webp)

**Launcher and lock screen**

![Launcher](screenshots/launcher.webp)
![Lock screen](screenshots/lock-screen.webp)

</details>

## Install

You need an empty disk, a computer that starts in UEFI mode, and an internet connection.

**1. Install Arch.** Start the [Arch ISO](https://archlinux.org/download/), connect to the
internet (`iwctl` for Wi-Fi), and run:

```shell
pacman -Sy git
git clone --depth 1 https://github.com/scottzach1/dotfiles.git && cd dotfiles
./0_live_install.sh
```

It asks for the disk, the names and the passwords, and shows what is on the disk before it
erases it. The result is an encrypted disk with room to hibernate, and a user with `sudo`.

**2. Set up the desktop.** Restart, log in, and run:

```shell
~/Clone/Github/dotfiles/1_post_install.sh
```

Restart again to see the login screen. Then open a terminal with `super + enter`, sign in to
Claude, and install the packages of the AUR:

```shell
claude auth login
~/Clone/Github/dotfiles/1_post_install.sh aur
```

They come last because [vetaur](https://github.com/scottzach1/vetaur) has Claude Code review each
one before paru builds it. Only paru and Claude Code itself are installed without a review.

**3. Choose more programs**, if you want any. This shows a list of the large ones, such as the
IDEs of JetBrains, and installs what you pick:

```shell
~/Clone/Github/dotfiles/2_extras.py
```

### Later

`1_post_install.sh` is safe to run again. Files that it replaces are kept in
`~/.local/state/dotfiles-backup`. `dev/drift.sh` shows which files differ from the
repository, and changes nothing.

| Command | Effect |
|---|---|
| `./1_post_install.sh --dry-run` | Show what would change |
| `./1_post_install.sh configs` | Only copy the configuration |
| `./1_post_install.sh packages services` | Only these steps |
| `./1_post_install.sh --help` | List the steps |
| `./9_iso_rescue.sh` | From the ISO: open the installed system to repair it |

The packages are in `packages-pacstrap.lst` (base system), `packages-pacman.lst` and
`packages-paru.lst` (AUR). The optional ones are in `packages-extra.lst`. Before paru builds one from the AUR,
[vetaur](https://github.com/scottzach1/vetaur) has Claude Code review it, which needs you to be signed in to
`claude`. The configuration is in `configs/home` and `configs/root`, with the
same paths as on the computer.

## The desktop

The desktop runs [river](https://codeberg.org/river/river) with
[zbspwm](https://github.com/scottzach1/zbspwm), my rewrite of bspwm for it. Nothing uses X11, and
Xwayland is off. Screenshots use [znip](https://github.com/scottzach1/znip) and the login screen is
[zgreeter](https://github.com/scottzach1/zgreeter), also mine. Dictation uses
[ztt](https://github.com/scottzach1/ztt): hold `ctrl + space` and talk. All four
come as packages from their releases on GitHub, and so does vetaur. pacman does not update them:
run their step again, such as `./1_post_install.sh zbspwm`. To test your own build of zbspwm,
znip or ztt, put it in `~/.local/bin`, which comes first.

- `greetd` shows the login screen, zgreeter, and starts river. The settings are in
  `/etc/greetd/zgreeter.toml`. For another screen, change `mode` there. For an application that
  needs X11, remove `-no-xwayland`
- `tuigreet` takes over if zgreeter fails. F3 twice also changes to it
- `~/.profile` sets the environment of the session. The login does not read the fish config
- `~/.config/river/init` starts the session, and zbspwm again if it crashes. The
  log is `~/.local/state/zbspwm.log`
- `~/.config/zbspwm/bspwmrc` has the settings, rules and programs to start
- `~/.config/zbspwm/sxhkdrc` has the hotkeys. `super + alt + r` reads both again
- `rdp HOST [USER]` opens a remote desktop in a plain window that fills its tile

### Lock screen

`hypridle` locks with `hyprlock` after 3 minutes, and turns the screen off after 10. The times
are in `~/.config/zbspwm/hypridle.conf`. Leave the pointer in the bottom left corner of a
screen to prevent both. `super + shift + x` locks at once.

### Light and dark

`darkman` switches between Catppuccin Latte and Mocha at sunrise and sunset, for the
coordinates in `~/.config/darkman/config.yaml`. `darkman toggle` switches by hand.

- `~/.local/share/{light,dark}-mode.d/desktop.sh` do the work: Waybar, mako, fuzzel,
  hyprlock, GTK and the wallpaper. Ghostty and Chrome follow the system setting themselves
- `awww` draws the wallpaper. Change the picture on the last line of each script

### Viruses

ClamAV scans files in `~/Downloads` when they are opened, and blocks infected ones. Every Sunday it
scans the home folder, and shows a message if it finds something. It never moves or deletes a file.
`journalctl -u clamav-scan` shows the results. It uses about 1 GB of memory.

## Checks

`dev/check.sh` checks the scripts, the settings and the workflows, and looks for secrets in the whole
history. It downloads its own tools. GitHub runs it for every pull request, and once a week also checks
that Arch still has every package in the lists.

`dev/test/container.sh` runs the desktop installer on a clean Arch in a container, with the default answer
to every question, and starts the desktop there. It needs Docker and takes a minute. GitHub runs it too.

`dev/demo/record.sh` records the animation at the top, in a hidden session with an empty home folder.

## Author

Zac Scott
