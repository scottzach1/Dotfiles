#!/bin/sh
# How busy the NVIDIA GPU is for Waybar, its memory and its temperature. The class sets the
# colour in style.css.
command -v nvidia-smi >/dev/null || exit 0 # No output hides the module

nvidia-smi --id=0 --query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu \
	--format=csv,noheader,nounits --loop=2 |
	awk -F ', ' '
  $1 !~ /^[0-9]+$/ { exit } # An error
  {
    class = $1 >= 90 ? "critical" : $1 >= 70 ? "warning" : "normal"
    memory = $3 > 0 ? sprintf(" %.1f/%.1fG", $2 / 1024, $3 / 1024) : ""
    degrees = $4 ~ /^[0-9.]+$/ ? sprintf(" %.0f°", $4) : ""
    printf "{\"text\": \"󰢮 %d%%%s%s\", \"class\": \"%s\"}\n", $1, memory, degrees, class
    fflush()
  }'
