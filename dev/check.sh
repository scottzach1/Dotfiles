#!/usr/bin/env bash
# Runs every check that CI runs, in parallel. Usage: dev/check.sh
# The checks are called through the list below.
# shellcheck disable=SC2329
set -uo pipefail
cd "$(dirname "$0")/.." || exit 1

tools=$(dev/tools.sh) || exit 1
PATH=$tools:$PATH
logs=$(mktemp -d)
trap 'rm -r "$logs"' EXIT

# sxhkdrc starts with #!, but its hotkeys are not shell code.
shell() { shfmt -f . | grep -v '/sxhkdrc$' | xargs shellcheck -x; }
format() { shfmt -d ./*.sh dev; }
fish_syntax() { git ls-files -z '*.fish' | xargs -0 -n1 fish --no-execute; }
python() { ruff check .; }
settings() { python3 dev/settings.py; }
workflows() { actionlint && zizmor --offline --quiet .github; }
leaks() { gitleaks git --no-banner --redact --verbose .; }
# Asks the provider whether a suspected secret works, so it sends nothing
# unless it finds one.
live_secrets() { trufflehog git "file://$PWD" --results=verified --fail --no-update --log-level=0; }

checks=(shell format fish_syntax python settings workflows leaks live_secrets)
pids=()
for check in "${checks[@]}"; do
	"$check" >"$logs/$check" 2>&1 &
	pids+=("$!")
done
failed=0
for i in "${!checks[@]}"; do
	if wait "${pids[$i]}"; then
		echo "ok    ${checks[$i]}"
	else
		failed=1
		echo "FAIL  ${checks[$i]}"
		sed 's/^/      /' "$logs/${checks[$i]}"
	fi
done
exit "$failed"
