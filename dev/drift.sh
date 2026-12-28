#!/usr/bin/env bash
# Shows where this computer differs from configs/. It changes nothing.
# Usage: dev/drift.sh [--edited | FILE]
#   --edited  only list the files with changes that were never committed
#   FILE      show the difference, for example of sxhkdrc. - is the repository, + this computer
cd "$(dirname "$0")/.." || exit
source ./lib.sh

# Where a file of configs/ is installed.
installed() {
	case $1 in
	configs/home/*) echo "$HOME/${1#configs/home/}" ;;
	configs/root/*) echo "/${1#configs/root/}" ;;
	esac
}

edited=() older=() missing=() unreadable=()
while IFS= read -rd '' file; do
	live=$(installed "$file")
	if [[ $# == 1 && $1 != --edited ]]; then
		[[ /$file == */"${1#"$HOME"/}" || $live == "$1" ]] || continue
		found=1
		[[ -e $live ]] || { warn "$live does not exist" && continue; }
		git --no-pager diff --no-index -- "$file" "$live" || true
	elif [[ ! -e $live ]]; then
		missing+=("$live")
	elif [[ ! -r $live ]]; then
		unreadable+=("$live")
	elif same_config "$file" "$live"; then
		continue
	# An earlier commit of this branch has the same content. Other branches may hold newer changes.
	elif [[ -n $(git log -1 --format=%h --find-object="$(git hash-object "$live")" HEAD -- "$file" 2>/dev/null) ]]; then
		older+=("$live")
	else
		edited+=("$live")
	fi
done < <(git ls-files -z configs)

if [[ $# == 1 && $1 != --edited ]]; then
	[[ -n ${found:-} ]] || die "There is no $1 in configs/"
	exit
elif [[ ${1:-} == --edited ]]; then
	((${#edited[@]} == 0)) || printf '%s\n' "${edited[@]}"
	exit
fi

if ! latest=$(timeout 10 git ls-remote https://github.com/scottzach1/dotfiles.git refs/heads/master 2>/dev/null); then
	warn "Cannot reach GitHub, so this checkout may be old"
elif ! git merge-base --is-ancestor "${latest%%[[:space:]]*}" HEAD 2>/dev/null; then
	warn "This checkout is behind GitHub. Run git pull first"
fi

show() {
	local title=$1
	shift
	(($#)) || return 0
	info "$title"
	printf '  %s\n' "${@/#"$HOME"/\~}"
}
show "Edited on this computer, and not in the repository:" "${edited[@]}"
show "Older than the repository. To update: ./1_post_install.sh configs" "${older[@]}"
show "Not on this computer. To install: ./1_post_install.sh configs" "${missing[@]}"
show "Cannot be read without root:" "${unreadable[@]}"
if ((${#edited[@]} + ${#older[@]} + ${#missing[@]})); then
	echo "To see a difference: dev/drift.sh FILE"
	exit 1
fi
info "Everything is the same"
