#!/bin/bash
# Sets up the desktop on a new Arch system. It is safe to run again, for example after git pull.
cd "$(dirname "$0")" || exit
source ./lib.sh

STEPS=(packages vetaur configs zbspwm znip zgreeter nvim services disk)
DRY_RUN=

usage() {
	cat <<-EOF
		Usage: ./1_post_install.sh [--dry-run] [step...]

		Runs all the steps, or only the ones you name:
		  packages  Install paru and the packages in packages-*.lst
		  vetaur    Install the check of AUR packages, which paru runs before each build
		  configs   Copy configs/ to ~ and /. Changed files are backed up first
		  zbspwm    Build the window manager
		  znip      Build the screenshot tool
		  zgreeter  Build the login screen from its private repository
		  nvim      Install the plugins of Neovim
		  services  Enable the services and the login screen
		  disk      Faster encryption on an SSD

		--dry-run shows what would be done.
	EOF
}

run() { if [[ -n $DRY_RUN ]]; then echo "  $*"; else "$@"; fi; }

packages_step() {
	local list aur name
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

	mapfile -t aur < <(packages packages-paru.lst)
	run paru -S --needed "${aur[@]}"
}

# Before the configs, because paru.conf makes paru refuse every AUR build without it.
vetaur_step() {
	local dir=$HOME/.local/share/vetaur
	[[ -d $dir ]] || run git clone https://github.com/scottzach1/vetaur.git "$dir"
	run sudo ln -sfn "$dir/bin/vetaur" /usr/local/bin/vetaur
}

# copy_tree FROM TO [sudo]: copies the files that differ, and keeps the old ones.
copy_tree() {
	local from=$1 to=$2 file mode backup=$HOME/.local/state/dotfiles-backup/$STAMP
	shift 2
	while IFS= read -rd '' file; do
		cmp -s "$from/$file" "$to/$file" && continue
		echo "  $to/$file"
		[[ -n $DRY_RUN ]] && continue
		if [[ -e $to/$file ]]; then
			mkdir -p "$(dirname "$backup$to/$file")"
			cp -p "$to/$file" "$backup$to/$file"
		fi
		mode=644
		[[ -x $from/$file ]] && mode=755
		"$@" install -Dm"$mode" "$from/$file" "$to/$file"
	done < <(find "$from" -type f -printf '%P\0')
}

configs_step() {
	STAMP=$(date +%Y%m%d-%H%M%S)
	copy_tree configs/home "$HOME"
	copy_tree configs/root "" sudo
	run fc-cache
	if [[ -d $HOME/.local/state/dotfiles-backup/$STAMP ]]; then
		info "The files that changed are kept in ~/.local/state/dotfiles-backup/$STAMP"
	fi
	if [[ ! -x /usr/local/bin/vetaur && " ${steps[*]} " != *" vetaur "* ]]; then
		warn "Run: $0 vetaur. Without it, paru refuses to build AUR packages"
	fi
	if [[ ! -x /usr/local/bin/zgreeter-session && " ${steps[*]} " != *" zgreeter "* ]]; then
		warn "Before you restart, run: $0 zgreeter. Without it there is no login screen"
	fi
}

# build NAME: builds one of my Rust projects in ~/Projects.
build() {
	local name=$1 dir=$HOME/Projects/$1
	if [[ ! -d $dir ]]; then
		run mkdir -p "$HOME/Projects"
		if [[ $name == zgreeter ]]; then # Still private
			gh auth status >/dev/null 2>&1 || run gh auth login
			run gh repo clone "scottzach1/$name" "$dir"
		else
			run git clone "https://github.com/scottzach1/$name.git" "$dir"
		fi
	fi
	[[ -n $DRY_RUN ]] || rustup default >/dev/null 2>&1 || rustup default stable
	run env -C "$dir" cargo build --release --locked
}

zbspwm_step() {
	build zbspwm
	run install -Dt "$HOME/.local/bin" "$HOME"/Projects/zbspwm/target/release/{zbspwm,bspc}
}

znip_step() {
	build znip
	run install -Dt "$HOME/.local/bin" "$HOME"/Projects/znip/target/release/{znip,znip-edit}
}

zgreeter_step() {
	local dir=$HOME/Projects/zgreeter config=/etc/greetd/zgreeter.toml
	build zgreeter
	# It belongs to root, so that no program of the user can replace the login screen.
	run sudo install -Dt /usr/local/bin "$dir/target/release/zgreeter" "$dir/dist/zgreeter-session"
	[[ $USER == zaci ]] || run sudo sed -i "s/^user = .*/user = \"$USER\"/" "$config"
	[[ -f /etc/greetd/zgreeter.png ]] || info "For a picture on the login screen, put a PNG at /etc/greetd/zgreeter.png"
}

nvim_step() {
	[[ -f $HOME/.config/nvim/lazy-lock.json ]] || return 0
	run nvim --headless "+Lazy! restore" +qa
}

services_step() {
	run sudo systemctl enable --now NetworkManager bluetooth docker earlyoom tailscaled fstrim.timer
	run systemctl --user enable darkman
	# Without zbspwm, river shows an empty screen that does nothing.
	if [[ -x $HOME/.local/bin/zbspwm && -x $HOME/.local/bin/bspc && -x /usr/local/bin/zgreeter-session ]]; then
		# Not --now: the login screen takes over tty1, where this may be running.
		run sudo systemctl enable greetd
		info "The login screen starts at the next restart"
	else
		warn "zbspwm or zgreeter is not installed, so the login screen stays off. Run: $0 zbspwm zgreeter services"
	fi
}

disk_step() {
	[[ -e /dev/mapper/luks ]] || return 0
	info "Enter the password of the disk"
	run sudo cryptsetup refresh --perf-no_read_workqueue --perf-no_write_workqueue --allow-discards --persistent luks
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
