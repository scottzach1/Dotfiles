#!/bin/sh
# Activity of the disk that holds / for Waybar: how busy it is, and MB/s read and written.
# Busy is the share of time with a request in flight. Many small requests can keep a disk
# at 100% while they move little data, and that is what makes the machine feel slow.
# The class sets the colour in style.css.
disk=${1:-$(lsblk -snro NAME,TYPE "$(findmnt -nvo SOURCE /)" | awk '$2 == "disk" { print $1; exit }')}
[ -n "$disk" ] || exit 0 # No output hides the module

exec awk -v disk="$disk" -v interval=2 '
function sample(  line, f) {
  getline line < "/proc/uptime"; close("/proc/uptime")
  split(line, f, " "); now = f[1]
  while ((getline line < "/proc/diskstats") > 0) {
    split(line, f, " ")
    if (f[3] == disk) { reads = f[4]; rsec = f[6]; writes = f[8]; wsec = f[10]; ms = f[13] }
  }
  close("/proc/diskstats")
}
BEGIN {
  sample()
  while (1) {
    t = now; r = reads; rs = rsec; w = writes; ws = wsec; m = ms
    if (system("sleep " interval) != 0) exit
    sample()
    dt = now - t
    if (dt <= 0) continue
    busy = (ms - m) / dt / 10
    if (busy > 100) busy = 100
    rmb = (rsec - rs) * 512 / 1e6 / dt; wmb = (wsec - ws) * 512 / 1e6 / dt
    class = busy >= 90 ? "critical" : busy >= 60 ? "warning" : "normal"
    # The numbers have a fixed width, so that the modules next to it stay in place.
    printf "{\"text\": \"󰋊 %3d%% %6.1f MB/s\", \"class\": \"%s\", \"tooltip\": \"<b>%s</b>  %d%% busy\\nRead   %.1f MB/s  %d IOPS\\nWrite  %.1f MB/s  %d IOPS\"}\n", \
      busy, rmb + wmb, class, disk, busy, rmb, (reads - r) / dt, wmb, (writes - w) / dt
    fflush()
  }
}'
