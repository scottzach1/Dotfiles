#!/usr/bin/env bash
# Runs the desktop installer on a clean Arch, in a container that is thrown away afterwards.
# Every question gets its default answer. Needs Docker. Usage: dev/test/container.sh
set -euo pipefail
cd "$(dirname "$0")/../.."
exec docker run --rm --volume "$PWD:/repo:ro" archlinux:base-devel /repo/dev/test/inside.sh
