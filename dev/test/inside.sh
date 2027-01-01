#!/usr/bin/env bash
# What dev/test/container.sh runs in the container. It changes the system, so do not run it yourself.
set -euo pipefail
[[ -f /.dockerenv ]] || { echo "Run dev/test/container.sh" && exit 1; }
# shellcheck source=lib.sh
source /repo/lib.sh

failed=0
ok() { echo "ok    $*"; }
fail() {
	echo "FAIL  $1"
	[[ -z ${2-} ]] || tail -n 25 "$2" | sed 's/^/      /'
	failed=1
}
# check NAME COMMAND...
check() {
	local name=$1
	shift
	if "$@" >/tmp/check.log 2>&1; then ok "$name"; else fail "$name" /tmp/check.log; fi
}
as_user() { sudo -u tester -H env -C /home/tester/dotfiles "$@"; }
# step NAME: like a person who only presses Enter.
step() {
	local code
	set +o pipefail
	yes '' | as_user ./1_post_install.sh "$1" >"/tmp/$1.log" 2>&1
	code=${PIPESTATUS[1]}
	set -o pipefail
	((code == 0))
}

# Enough for the steps to run without the packages step, which downloads gigabytes.
pacman -Syu --noconfirm --needed git sudo fontconfig gcc neovim nodejs unzip ripgrep tree-sitter-cli uv >/tmp/setup.log 2>&1 ||
	{ fail "set up the container" /tmp/setup.log && exit 1; }
useradd --create-home tester
echo 'tester ALL=(ALL) NOPASSWD: ALL' >/etc/sudoers.d/tester
cp -R /repo /home/tester/dotfiles
chown -R tester: /home/tester/dotfiles
# There is no systemd here.
ln -s /usr/bin/true /usr/local/bin/systemctl

# With --print, pacman stops at conflicts between packages, but downloads nothing.
mapfile -t names < <(
	packages /repo/packages-pacstrap.lst /repo/packages-pacman.lst
	# Of the optional ones, those that do not come from the AUR.
	packages /repo/packages-extra.lst | grep -xF -f <(pacman -Slq)
)
check "the packages go together" pacman -S --print --noconfirm "${names[@]}" nvidia-open nvidia-utils amd-ucode intel-ucode

# Not ztt, which downloads a model of 700 MB.
for name in vetaur configs zbspwm znip zgreeter nvim services clamav aur; do
	if step "$name"; then ok "step $name"; else fail "step $name" "/tmp/$name.log"; fi
done

# The files that it copies are listed with two spaces in front.
if step configs && ! grep -E '^  /' /tmp/configs.log >/tmp/check.log; then
	ok "a second run changes nothing"
else
	fail "a second run changes nothing" /tmp/check.log
fi
as_user dev/drift.sh >/tmp/drift.log
if grep -q "Everything is the same" /tmp/drift.log; then ok "no drift"; else fail "no drift" /tmp/drift.log; fi

check "the optional programs" as_user dev/test/extras.py

# The desktop, on a screen that nobody sees.
cat >/tmp/desktop.sh <<'EOF'
export XDG_RUNTIME_DIR=/tmp/runtime WLR_BACKENDS=headless WLR_RENDERER=pixman WLR_LIBINPUT_NO_DEVICES=1
mkdir -m 700 "$XDG_RUNTIME_DIR"
timeout 20 river -no-xwayland -c "zbspwm --sxhkdrc ~/.config/zbspwm/sxhkdrc & sleep 5; zbspc query -D --names >/tmp/desktops; kill \$PPID"
[ "$(xargs </tmp/desktops)" = "I II III IV V VI VII VIII" ]
EOF
check "the desktop starts with its settings" sudo -u tester -H bash /tmp/desktop.sh

# A harmless file that every scanner reports. In two parts, or they would report this script too.
eicar=/home/tester/Downloads/eicar
# shellcheck disable=SC2016
printf '%s%s' 'X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-' 'STANDARD-ANTIVIRUS-TEST-FILE!$H+H*' >"$eicar"
# shellcheck disable=SC2024 # The log belongs to root.
if sudo -u tester clamav-scan /home/tester/Downloads >/tmp/scan.log 2>&1; then
	fail "ClamAV finds the test virus" /tmp/scan.log
elif grep -q "$eicar: .* FOUND" /tmp/scan.log; then
	ok "ClamAV finds the test virus"
else
	fail "ClamAV finds the test virus" /tmp/scan.log
fi
exit "$failed"
