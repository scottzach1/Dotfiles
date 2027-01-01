#!/bin/sh
# How busy the GPU is for Waybar, its memory and its temperature. The class sets the colour
# in style.css. NVIDIA needs nvidia-smi. The driver of AMD tells it in /sys.
#   gpu.sh --open    shows more about it in a terminal

# The AMD GPU with the most memory, because the one inside a CPU is not the one that matters.
amd() {
	for busy in /sys/class/drm/card*/device/gpu_busy_percent; do
		card=${busy%/*}
		[ "$(cat "$card/vendor" 2>/dev/null)" = 0x1002 ] && echo "$(cat "$card/mem_info_vram_total") $card"
	done | sort -rn | head -n 1 | cut -d ' ' -f 2
}

if [ "$1" = --open ]; then
	command -v nvidia-smi >/dev/null && exec ghostty -e watch -n 2 nvidia-smi
	exec ghostty -e nvtop
fi

if command -v nvidia-smi >/dev/null; then
	nvidia-smi --id=0 --query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu \
		--format=csv,noheader,nounits --loop=2
else
	card=$(amd)
	[ -n "$card" ] || exit 0 # No output hides the module
	sensor=$(echo "$card"/hwmon/hwmon*/temp1_input)
	# The same numbers as nvidia-smi, in percent, MiB and degrees
	while read -r busy <"$card/gpu_busy_percent" &&
		read -r used <"$card/mem_info_vram_used" && read -r total <"$card/mem_info_vram_total"; do
		degrees=
		[ -r "$sensor" ] && read -r degrees <"$sensor"
		echo "$busy, $((used / 1048576)), $((total / 1048576)), ${degrees:+$((degrees / 1000))}"
		sleep 2
	done
fi |
	awk -F ', ' '
  $1 !~ /^[0-9]+$/ { exit } # An error
  {
    class = $1 >= 90 ? "critical" : $1 >= 70 ? "warning" : "normal"
    memory = $3 > 0 ? sprintf(" %.1f/%.1fG", $2 / 1024, $3 / 1024) : ""
    degrees = $4 ~ /^[0-9.]+$/ ? sprintf(" %.0f°", $4) : ""
    printf "{\"text\": \"󰢮 %d%%%s%s\", \"class\": \"%s\"}\n", $1, memory, degrees, class
    fflush()
  }'
