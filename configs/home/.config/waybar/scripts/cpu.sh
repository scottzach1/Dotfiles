#!/bin/sh
# Load of the CPU for Waybar, and of each core as one block. It measures since the previous
# run, whose numbers it keeps in a file. The class sets the colour in style.css.
cache="${XDG_RUNTIME_DIR:-/tmp}/waybar-cpu.$(id -u)"

awk -v cache="$cache" '
BEGIN {
  n = split("▁ ▂ ▃ ▄ ▅ ▆ ▇ █", bar, " ")
  while ((getline line < cache) > 0) {
    split(line, f, " "); pt[f[1]] = f[2]; pi[f[1]] = f[3]
  }
  close(cache)
}
/^cpu/ {
  core = $1
  total = 0
  for (i = 2; i <= 9; i++) total += $i # The others are already part of these
  idle = $5 + $6 # And waiting for the disk
  dt = total - pt[core]; di = idle - pi[core]
  u = (dt > 0) ? 1 - di / dt : 0
  if (u < 0) u = 0; else if (u > 1) u = 1
  if (core == "cpu") busy = int(u * 100 + 0.5)
  else out = out bar[int(u * (n - 1) + 0.5) + 1]
  snap = snap core " " total " " idle "\n"
}
END {
  class = busy >= 90 ? "critical" : busy >= 70 ? "warning" : "normal"
  printf "{\"text\": \" %d%% %s\", \"class\": \"%s\"}\n", busy, out, class
  printf "%s", snap > cache
}
' /proc/stat
