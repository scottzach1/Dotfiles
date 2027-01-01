#!/bin/bash
# Sets up the desktop on a new Arch system. It is safe to run again, for example after git pull.
cd "$(dirname "$0")" || exit
source ./lib.sh

STEPS=(packages vetaur configs zbspwm znip zgreeter ztt nvim services clamav disk aur)
DRY_RUN=

usage() {
	cat <<-EOF
		Usage: ./1_post_install.sh [--dry-run] [step...]

		Runs all the steps, or only the ones you name:
		  packages  Install paru, the packages of Arch, and Claude Code
		  vetaur    Install the check of AUR packages, which paru runs before each build
		  configs   Copy configs/ to ~ and /. Changed files are backed up first
		  zbspwm    Install the window manager
		  znip      Install the screenshot tool
		  zgreeter  Install the login screen
		  ztt       Install the dictation tool and download its model
		  nvim      Install the plugins of Neovim
		  services  Enable the services and the login screen
		  clamav    Scan downloads when they are opened, and everything once a week
		  disk      Faster encryption on an SSD
		  aur       Install the packages of the AUR. Needs you to be signed in to claude

		--dry-run shows what would be done.
	EOF
}

run() { if [[ -n $DRY_RUN ]]; then echo "  $*"; else "$@"; fi; }

packages_step() {
	local list name
	local known=() gone=()
	online
	run sudo pacman -Syu --needed base-devel git pciutils rustup
	if ! command -v paru >/dev/null; then
		info "Building paru"
		[[ -n $DRY_RUN ]] || rustup default >/dev/null 2>&1 || rustup default stable
		run rm -rf "$HOME/.cache/paru-build"
		run git clone --depth 1 https://aur.archlinux.org/paru.git "$HOME/.cache/paru-build"
		run env -C "$HOME/.cache/paru-build" makepkg -si
	fi

	# One name that Arch has dropped would stop all the others, so leave those out.
	mapfile -t list < <(packages packages-pacman.lst)
	[[ -n $(lspci -d 10de:) ]] && list+=(nvidia-open nvidia-utils)
	for name in "${list[@]}"; do
		if pacman -Si "$name" >/dev/null 2>&1; then known+=("$name"); else gone+=("$name"); fi
	done
	((${#gone[@]} == 0)) || warn "No longer in Arch, so skipped: ${gone[*]}"
	run sudo pacman -S --needed "${known[@]}"

	# vetaur reviews what comes from the AUR with Claude Code, so nothing can review this one.
	[[ -x /usr/bin/claude ]] || run paru -S --needed claude-code
}

# release NAME [ARCHITECTURE]: installs one of my own programs from its latest release on GitHub.
release() {
	local name=$1 file=$1-${2:-x86_64}.pkg.tar.zst dir=$HOME/.cache/dotfiles-packages
	run mkdir -p "$dir"
	run curl -fL -o "$dir/$file" "https://github.com/scottzach1/$name/releases/latest/download/$file"
	run sudo pacman -U --needed "$dir/$file"
	# They are not on the AUR, so an update from there would be a package of somebody else.
	[[ " $(pacman-conf IgnorePkg | xargs) " == *" $name "* ]] ||
		run sudo sed -i "/^\[options\]/a IgnorePkg = $name" /etc/pacman.conf
}

# newer_build PROGRAM...: warns about test builds, which are used instead of the package.
newer_build() {
	local program
	for program in "$@"; do
		[[ ! -e $HOME/.local/bin/$program ]] ||
			warn "$HOME/.local/bin/$program is used instead of the package. Remove it if you no longer test it"
	done
}

# Before the configs, because paru.conf makes paru refuse every AUR build without it.
vetaur_step() {
	release vetaur any
}

# copy_tree FROM TO [sudo]: copies the files that differ, and keeps the old ones.
copy_tree() {
	local from=$1 to=$2 file mode backup=$HOME/.local/state/dotfiles-backup/$STAMP
	shift 2
	while IFS= read -rd '' file; do
		same_config "$from/$file" "$to/$file" && continue
		echo "  $to/$file"
		[[ -n $DRY_RUN ]] && continue
		if [[ -e $to/$file ]]; then
			mkdir -p "$(dirname "$backup$to/$file")"
			cp -p "$to/$file" "$backup$to/$file"
		fi
		mode=644
		[[ -x $from/$file ]] && mode=755
		personal "$from/$file" | "$@" install -Dm"$mode" /dev/stdin "$to/$file"
	done < <(find "$from" -type f -printf '%P\0')
}

configs_step() {
	local edited
	STAMP=$(date +%Y%m%d-%H%M%S)
	edited=$(dev/drift.sh --edited)
	if [[ -n $edited ]]; then
		warn "These files have changes that are not in the repository. See dev/drift.sh"
		echo "$edited"
		[[ -n $DRY_RUN || ! -t 0 ]] || confirm "Replace them?" || die "Nothing was replaced"
	fi
	copy_tree configs/home "$HOME"
	copy_tree configs/root "" sudo
	# The folders in ~/.config/user-dirs.dirs. Some programs use the home folder if theirs is missing.
	run mkdir -p "$HOME"/{Desktop,Documents,Downloads,Music,Pictures,Videos}
	run fc-cache
	run "$HOME/.config/waybar/hover/build.sh" || warn "Waybar will have no popups"
	run "$HOME/.config/zbspwm/browser.sh" --setup || warn "Links may open on another desktop. After you choose a browser, run: $0 configs"
	if [[ -d $HOME/.local/state/dotfiles-backup/$STAMP ]]; then
		info "The files that changed are kept in ~/.local/state/dotfiles-backup/$STAMP"
	fi
	if [[ ! -x /usr/bin/vetaur && " ${steps[*]} " != *" vetaur "* ]]; then
		warn "Run: $0 vetaur. Without it, paru refuses to build AUR packages"
	fi
	if [[ ! -x /usr/bin/zgreeter-session && " ${steps[*]} " != *" zgreeter "* ]]; then
		warn "Before you restart, run: $0 zgreeter. Without it there is no login screen"
	fi
}

zbspwm_step() {
	release zbspwm
	newer_build zbspwm zbspc
}

znip_step() {
	release znip
	newer_build znip znip-edit
}

zgreeter_step() {
	release zgreeter
	[[ -f /etc/greetd/zgreeter.png ]] || info "For a picture on the login screen, put a PNG at /etc/greetd/zgreeter.png"
}

ztt_step() {
	release ztt
	newer_build ztt
	[[ ! -e $HOME/.config/systemd/user/ztt.service ]] ||
		warn "$HOME/.config/systemd/user/ztt.service is used instead of the one in the package"
	run ztt model get parakeet-unified-en-0.6b
}

nvim_step() {
	[[ -f $HOME/.config/nvim/lazy-lock.json ]] || return 0
	run nvim --headless "+Lazy! restore" +qa
}

services_step() {
	run sudo systemctl enable --now NetworkManager bluetooth docker earlyoom tailscaled fstrim.timer
	run systemctl --user enable darkman
	# Without zbspwm, river shows an empty screen that does nothing.
	if command -v zbspwm >/dev/null && command -v zbspc >/dev/null && [[ -x /usr/bin/zgreeter-session ]]; then
		# Not --now: the login screen takes over tty1, where this may be running.
		run sudo systemctl enable greetd
		info "The login screen starts at the next restart"
	else
		warn "zbspwm or zgreeter is not installed, so the login screen stays off. Run: $0 zbspwm zgreeter services"
	fi
}

clamav_step() {
	local conf=/etc/clamav/clamd.conf
	# Without its override, the package moves infected files away instead of blocking them.
	[[ -n $DRY_RUN || -f /etc/systemd/system/clamav-clamonacc.service.d/override.conf ]] || die "Run this first: $0 configs"
	run sudo pacman -S --needed clamav
	mkdir -p "$HOME/Downloads"
	if ! grep -qs '^OnAccessIncludePath' "$conf"; then
		info "Blocking infected files in $HOME/Downloads"
		run sudo sh -c "printf '%s\n' '' '# Files in this folder are scanned when they are opened. Infected ones do not open.' \
			'OnAccessIncludePath $HOME/Downloads' 'OnAccessPrevention yes' 'OnAccessExcludeUname clamav' 'OnAccessMaxFileSize 100M' >>$conf"
		run sudo systemctl try-restart clamav-daemon
	fi
	# The scanner does not start before it has the list of viruses. Later, clamav-freshclam updates it.
	compgen -G "/var/lib/clamav/daily.c?d" >/dev/null || run sudo freshclam
	run sudo systemctl daemon-reload
	run sudo systemctl enable --now clamav-freshclam clamav-daemon clamav-clamonacc clamav-scan.timer
}

disk_step() {
	[[ -e /dev/mapper/luks ]] || return 0
	info "Enter the password of the disk"
	run sudo cryptsetup refresh --perf-no_read_workqueue --perf-no_write_workqueue --allow-discards --persistent luks
}

# The last step, because signing in needs a browser, and so the desktop.
aur_step() {
	local list
	if [[ -z $DRY_RUN ]] && ! /usr/bin/claude auth status >/dev/null 2>&1; then
		warn "The packages of the AUR are not installed yet, because vetaur reviews them with Claude Code."
		warn "Restart, sign in with: claude auth login. Then run: $0 aur"
		return
	fi
	mapfile -t list < <(packages packages-paru.lst)
	run paru -S --needed "${list[@]}"
}

((EUID != 0)) || die "Run this as your own user, not as root"
steps=()
for argument in "$@"; do
	case $argument in
	-n | --dry-run) DRY_RUN=1 ;;
	-h | --help) usage && exit ;;
	*)
		[[ " ${STEPS[*]} " == *" $argument "* ]] || { usage && die "There is no step $argument"; }
		steps+=("$argument")
		;;
	esac
done
((${#steps[@]})) || steps=("${STEPS[@]}")

# Not "step || die", which would make bash ignore the errors inside the step.
trap 'warn "The step $step stopped. Fix it, then run: $0 $step"' EXIT
for step in "${steps[@]}"; do
	info "Step: $step"
	"${step}_step"
done
trap - EXIT
info "Done"
info "For more programs, such as the IDEs of JetBrains, run: ./2_extras.py"
