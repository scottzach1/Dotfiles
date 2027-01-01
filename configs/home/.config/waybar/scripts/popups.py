#!/usr/bin/env python3
"""The popups of Waybar, such as what is playing, a calendar and the volume.

hover.c starts this and writes to its input which module the mouse is on:
    enter NAME X MONITOR_X MONITOR_Y
    leave
The popup stays while the mouse is on it, so that its buttons can be used.
"""
import calendar
import datetime
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from collections import Counter, deque
from functools import partial
from pathlib import Path

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
gi.require_version("Playerctl", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, GtkLayerShell, Pango, Playerctl

SHOW_AFTER = 250  # Milliseconds, so that nothing opens when the mouse only passes by
HIDE_AFTER = 300  # Enough to move from the bar to the popup
FIRST_WEEKDAY = calendar.MONDAY
PROCESSES = 6
VOLUME_STEP = 5  # The same as scroll-step in config.jsonc
SEEK_STEP = 5  # Seconds
NOTCH = 1.5  # What GTK makes of one notch of a mouse wheel
CONFIG = Path(__file__).resolve().parent.parent
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
MEDIA = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "waybar-media"

CSS = """
* { font-family: "FiraCode Nerd Font"; font-size: 13px; text-shadow: none; box-shadow: none; }
window { background: transparent; }
#popup { background: @base; color: @text; border: 1px solid @overlay; border-radius: 12px; padding: 14px; }
label { color: @text; }
.title { font-size: 15px; font-weight: bold; }
.big { font-size: 26px; font-weight: bold; }
.dim { color: @subtext; }
.faint { color: @overlay; }
.accent { color: @mauve; }
.good { color: @green; }
.warning { color: @yellow; }
.critical { color: @red; }
button { background: transparent; border: none; border-radius: 8px; padding: 4px 10px; min-width: 0; min-height: 0; }
button:hover { background: @surface0; }
button:disabled label { color: @overlay; }
button.icon label { font-size: 18px; }
button.play { background: @mauve; padding: 4px 16px; }
button.play label { color: @base; }
button.action { background: @surface0; }
button.action:hover { background: @surface1; }
button.chosen label { color: @mauve; font-weight: bold; }
.today { background: @mauve; color: @base; font-weight: bold; border-radius: 8px; }
separator { background: @surface1; min-height: 1px; }
scale { padding: 6px 0; }
scale trough { background: @surface1; border: none; border-radius: 3px; min-height: 6px; }
scale highlight { background: @mauve; border: none; border-radius: 3px; min-height: 6px; }
scale slider { background: @text; border: none; border-radius: 6px; min-width: 12px; min-height: 12px; margin: -3px; }
scale:disabled slider { background: transparent; }
"""


class Gone(Exception):
    """There is nothing to show any more."""


def run(*cmd):
    try:
        return subprocess.run(cmd, check=False, capture_output=True, text=True, timeout=3).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def read(path, default=""):
    try:
        return Path(path).read_text().strip()
    except OSError:
        return default


def label(text="", style="", *, width=0, lines=1, align=0.0):
    w = Gtk.Label(label=text, xalign=align)
    for name in style.split():
        w.get_style_context().add_class(name)
    if width:
        w.set_max_width_chars(width)
        w.set_ellipsize(Pango.EllipsizeMode.END)
        if lines > 1:
            w.set_line_wrap(True)
            w.set_line_wrap_mode(Pango.WrapMode.WORD_CHAR)
            w.set_lines(lines)
    return w


def visible(widget, yes):
    """Also keeps it hidden when the whole popup is shown."""
    if not widget.get_no_show_all():
        widget.show_all()
        widget.set_no_show_all(True)
    widget.set_visible(yes)


def button(text, action, style="", tip=None):
    w = Gtk.Button(label=text, focus_on_click=False)
    for name in style.split():
        w.get_style_context().add_class(name)
    if tip:
        w.set_tooltip_text(tip)
    w.connect("clicked", lambda _: action())
    return w


def box(*children, vertical=False, gap=0):
    w = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=gap)
    for child in children:
        w.pack_start(child, False, False, 0)
    return w


def row(left, right):
    """The one at the left, and the other at the right."""
    w = Gtk.Box(spacing=16)
    w.pack_start(left, False, False, 0)
    w.pack_end(right, False, False, 0)
    return w


def on_scroll(widget, action):
    """Calls the action with 1 for each notch down, and -1 for each notch up."""
    rest = 0.0

    def scrolled(_, event):
        nonlocal rest
        smooth, _, down = event.get_scroll_deltas()
        if smooth:  # Touchpads and some wheels send small parts of a notch
            rest += down / NOTCH
        else:
            rest += {Gdk.ScrollDirection.UP: -1, Gdk.ScrollDirection.DOWN: 1}.get(event.direction, 0)
        while abs(rest) > 0.99:
            step = 1 if rest > 0 else -1
            rest -= step
            action(step)
        return True

    widget.add_events(Gdk.EventMask.SCROLL_MASK | Gdk.EventMask.SMOOTH_SCROLL_MASK)
    widget.connect("scroll-event", scrolled)


def scrollable(child, action):
    w = Gtk.EventBox()
    w.add(child)
    on_scroll(w, action)
    return w


def start(*cmd):
    """Runs a program that stays open after the popup."""
    try:
        subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
    except OSError:
        pass  # It is not installed


def slider(top, action, step):
    """Calls the action only when the user moves it, with the mouse or its wheel."""
    w = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 0, top, 1)
    w.set_draw_value(False)
    w.set_can_focus(False)

    def move(value):
        action(min(max(value, 0), w.get_adjustment().get_upper()))

    def scroll(down):
        move(w.get_value() - down * step)

    w.connect("change-value", lambda _, __, value: move(value))
    on_scroll(w, scroll)
    w.scroll = scroll  # For what is around it
    return w


def size(n):
    for unit in ("B", "KB", "MB", "GB"):
        if n < 1000:
            return f"{n:.0f} {unit}" if n >= 100 or unit == "B" else f"{n:.1f} {unit}"
        n /= 1000
    return f"{n:.1f} TB"


def clock(seconds):
    hours, rest = divmod(int(seconds), 3600)
    return f"{hours}:{rest // 60:02}:{rest % 60:02}" if hours else f"{rest // 60}:{rest % 60:02}"


class Drawing(Gtk.DrawingArea):
    """Draws with colours of the palette."""

    def __init__(self, width, height, paint):
        super().__init__()
        self.set_size_request(width, height)
        self.connect("draw", lambda _, cr: paint(self, cr, self.get_allocated_width(), self.get_allocated_height()))

    def colour(self, cr, name, alpha=1.0):
        _, c = self.get_style_context().lookup_color(name)
        cr.set_source_rgba(c.red, c.green, c.blue, alpha)


class Graph(Drawing):
    """The last minute of one or two numbers."""

    def __init__(self, floor, lines=2):
        self.floor = floor  # The top of the graph is never lower, so that nearly nothing looks like it
        self.past = deque([(0,) * lines] * 60, maxlen=60)
        super().__init__(320, 56, self.paint)

    def push(self, *numbers):
        self.past.append(numbers)
        self.queue_draw()

    def paint(self, _, cr, width, height):
        top = max(self.floor, *(max(p) for p in self.past))
        for i, name in ((1, "peach"), (0, "mauve"))[-len(self.past[0]):]:
            points = [(n * width / (len(self.past) - 1), height - 2 - p[i] / top * (height - 4))
                      for n, p in enumerate(self.past)]
            cr.move_to(*points[0])
            for point in points[1:]:
                cr.line_to(*point)
            self.colour(cr, name)
            cr.set_line_width(1.5)
            cr.stroke_preserve()
            cr.line_to(width, height)
            cr.line_to(0, height)
            self.colour(cr, name, 0.15)
            cr.fill()


class Gauge(Drawing):
    """A bar that is green, yellow or red."""

    def __init__(self, width=320, warn=0.7, critical=0.9):
        self.part, self.warn, self.critical = 0, warn, critical
        super().__init__(width, 6, self.paint)
        self.set_valign(Gtk.Align.CENTER)

    def set(self, part):
        self.part = min(max(part, 0), 1)
        self.queue_draw()

    def level(self):
        return "red" if self.part >= self.critical else "yellow" if self.part >= self.warn else "green"

    def paint(self, _, cr, width, height):
        for name, part in (("surface1", 1), (self.level(), self.part)):
            if part:
                radius = height / 2
                end = max(part * width, height)
                cr.arc(radius, radius, radius, 1.5708, 4.7124)
                cr.arc(end - radius, radius, radius, 4.7124, 1.5708)
                cr.close_path()
                self.colour(cr, name)
                cr.fill()


class View:
    """What is in a popup. tick() runs every `every` milliseconds while it is open."""

    every = 1000

    def __init__(self):
        self.root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)

    def add(self, *widgets):
        for w in widgets:
            self.root.pack_start(w, False, False, 0)

    def tick(self):
        pass


class Media(View):
    every = 500
    COVER = 150

    def __init__(self):
        super().__init__()
        self.instance = read(MEDIA / "player")
        name = next((n for n in Playerctl.list_players() if n.instance == self.instance), None)
        if name is None:
            raise Gone("nothing is playing")
        self.player = Playerctl.Player.new_from_name(name)
        self.cover_at = None
        self.moved = 0
        self.cover = Gtk.Image()
        self.title = label(style="title", width=30, lines=2)
        self.artist = label(width=34)
        self.album = label(style="dim", width=34)
        self.bar = slider(1, self.seek, SEEK_STEP)
        self.position, self.length = label(style="dim"), label(style="dim")
        self.previous = button("󰒮", lambda: self.do(self.player.previous), "icon")
        self.play = button("󰐊", lambda: self.do(self.player.play_pause), "icon play")
        self.next = button("󰒭", lambda: self.do(self.player.next), "icon")
        buttons = box(self.previous, self.play, self.next, gap=8)
        buttons.set_halign(Gtk.Align.CENTER)
        self.progress = box(self.bar, row(self.position, self.length), vertical=True)
        side = box(self.title, self.artist, self.album, vertical=True, gap=2)
        side.pack_end(buttons, False, False, 0)
        side.pack_end(self.progress, False, False, 0)
        side.set_size_request(280, -1)
        self.add(box(self.cover, side, gap=14))
        self.tick()

    def do(self, action):
        try:
            action()
        except GLib.Error:
            return  # The player does not allow it, or has quit
        GLib.timeout_add(200, lambda: self.tick() and False)

    def seek(self, value):
        self.moved = time.monotonic()
        self.bar.set_value(value)
        self.position.set_text(clock(value))
        self.do(lambda: self.player.set_position(int(value * 1e6)))

    def tick(self):
        if read(MEDIA / "player") != self.instance:
            raise Gone("another player")
        p = self.player
        playing = p.props.playback_status == Playerctl.PlaybackStatus.PLAYING
        self.title.set_text(p.get_title() or "")
        for widget, text in ((self.artist, p.get_artist()), (self.album, p.get_album())):
            widget.set_text(text or "")
            visible(widget, bool(text))
        self.play.set_label("󰏤" if playing else "󰐊")
        self.previous.set_sensitive(p.props.can_go_previous)
        self.next.set_sensitive(p.props.can_go_next)
        self.show_progress(p)
        self.show_cover()

    def show_progress(self, p):
        length = int(p.print_metadata_prop("mpris:length") or 0) / 1e6
        try:
            position = p.get_position() / 1e6
        except GLib.Error:
            position = 0
        visible(self.progress, length > 0)  # Not for a live stream
        if length <= 0 or time.monotonic() - self.moved < 1:  # Players answer a seek late
            return
        self.bar.set_range(0, length)
        self.bar.set_value(position)
        self.bar.set_sensitive(p.props.can_seek)
        self.position.set_text(clock(min(position, length)))
        self.length.set_text(clock(length))

    def show_cover(self):
        path = Path(read(MEDIA / "cover") or "/nonexistent")
        try:
            at = path.stat().st_mtime_ns
        except OSError:
            at = 0
        if at == self.cover_at:
            return
        self.cover_at = at
        scale = self.cover.get_scale_factor()
        try:
            pixbuf = at and GdkPixbuf.Pixbuf.new_from_file_at_scale(
                str(path), self.COVER * scale, self.COVER * scale, True
            )
        except GLib.Error:
            pixbuf = None
        if pixbuf:
            self.cover.set_from_surface(Gdk.cairo_surface_create_from_pixbuf(pixbuf, scale, None))
        visible(self.cover, bool(pixbuf))


class Calendar(View):
    def __init__(self):
        super().__init__()
        self.today = datetime.date.today()
        self.month = self.today.replace(day=1)
        self.now = label(style="big")
        self.day = label(style="dim")
        self.name = button("", self.back_to_today, "title", "Back to today")
        self.grid = Gtk.Grid(column_homogeneous=True, row_homogeneous=True, column_spacing=2, row_spacing=2)
        head = box(button("󰅁", lambda: self.move(-1), "icon"))
        head.set_center_widget(self.name)
        head.pack_end(button("󰅂", lambda: self.move(1), "icon"), False, False, 0)
        self.add(box(self.now, self.day, vertical=True), head, scrollable(self.grid, self.move))
        self.fill()
        self.tick()

    def move(self, step):
        month = self.month.year * 12 + self.month.month - 1 + step
        if 12 <= month < 9999 * 12:
            self.month = datetime.date(month // 12, month % 12 + 1, 1)
            self.fill()

    def back_to_today(self):
        self.month = self.today.replace(day=1)
        self.fill()

    def fill(self):
        self.name.set_label(f"{self.month:%B %Y}")
        for child in self.grid.get_children():
            child.destroy()
        days = calendar.Calendar(FIRST_WEEKDAY)
        for x, weekday in enumerate(days.iterweekdays(), 1):
            self.grid.attach(label(calendar.day_abbr[weekday][:2], "dim", align=0.5), x, 0, 1, 1)
        # Always six weeks, so that the arrows stay in place.
        start = self.month - datetime.timedelta((self.month.weekday() - FIRST_WEEKDAY) % 7)
        for y in range(6):
            week = [start + datetime.timedelta(y * 7 + x) for x in range(7)]
            number = next(d for d in week if d.weekday() == calendar.THURSDAY).isocalendar().week
            self.grid.attach(label(str(number), "faint", align=0.5), 0, y + 1, 1, 1)
            for x, date in enumerate(week, 1):
                style = "today" if date == self.today else "" if date.month == self.month.month else "faint"
                cell = label(str(date.day), style, align=0.5)
                cell.set_size_request(32, 26)
                self.grid.attach(cell, x, y + 1, 1, 1)
        self.grid.show_all()

    def tick(self):
        now = datetime.datetime.now()
        if now.date() != self.today:
            self.today = now.date()
            self.fill()
        self.now.set_text(f"{now:%H:%M:%S}")
        self.day.set_text(f"{now:%A} {now.day} {now:%B %Y}")


class Volume(View):
    KINDS = (("sink", "󰕾", "󰝟"), ("source", "󰍬", "󰍭"))

    def __init__(self):
        super().__init__()
        self.rows = {}
        self.moved = 0
        for kind, icon, _ in self.KINDS:
            name = label(style="title" if kind == "sink" else "", width=38)
            mute = button(icon, lambda k=kind: self.set(k, "mute", "toggle"), "icon", "Mute")
            bar = slider(100, partial(self.set_volume, kind), VOLUME_STEP)
            bar.set_size_request(250, -1)
            percent = label(align=1.0)
            percent.set_width_chars(5)
            self.rows[kind] = (name, mute, bar, percent)
            line = box(mute, gap=8)
            line.pack_start(bar, True, True, 0)
            line.pack_end(percent, False, False, 0)
            self.add(name, scrollable(line, bar.scroll))
            if kind == "sink":
                self.outputs = box(vertical=True)
                self.add(self.outputs)
        self.listed = None
        self.tick()

    def set(self, kind, what, value):
        run("pactl", f"set-{kind}-{what}", f"@DEFAULT_{kind.upper()}@", value)
        self.tick()

    def set_volume(self, kind, value):
        self.moved = time.monotonic()
        self.rows[kind][2].set_value(value)
        self.rows[kind][3].set_text(f"{value:.0f}%")
        run("pactl", f"set-{kind}-volume", f"@DEFAULT_{kind.upper()}@", f"{value:.0f}%")

    def choose(self, name):
        run("pactl", "set-default-sink", name)
        self.tick()

    def tick(self):
        if time.monotonic() - self.moved < 0.5:
            return
        for kind, icon, muted_icon in self.KINDS:
            devices = json.loads(run("pactl", "-f", "json", "list", f"{kind}s") or "[]")
            default = run("pactl", f"get-default-{kind}").strip()
            name, mute, bar, percent = self.rows[kind]
            device = next((d for d in devices if d["name"] == default), None)
            # The monitor of an output is not a microphone.
            shown = device is not None and not default.endswith(".monitor")
            for w in self.rows[kind]:
                visible(w, shown)
            if shown:
                volume = max(int(c["value_percent"].rstrip("%")) for c in device["volume"].values())
                name.set_text(device["description"])
                mute.set_label(muted_icon if device["mute"] else icon)
                bar.set_value(volume)
                percent.set_text("muted" if device["mute"] else f"{volume}%")
            if kind == "sink":
                self.list_outputs(devices, default)

    def list_outputs(self, devices, default):
        listed = [(d["name"], d["description"], d["name"] == default) for d in devices]
        if listed == self.listed:
            return
        self.listed = listed
        for child in self.outputs.get_children():
            child.destroy()
        for name, description, chosen in listed if len(listed) > 1 else []:
            b = button("", lambda n=name: self.choose(n), "chosen" if chosen else "")
            b.remove(b.get_child())
            b.add(label(("󰄬 " if chosen else "  ") + description, width=42))
            self.outputs.pack_start(b, False, False, 0)
        self.outputs.show_all()


class Network(View):
    def __init__(self):
        super().__init__()
        route = json.loads(run("ip", "-j", "route", "show", "default") or "[]")
        if not route:
            self.dev = None
            self.add(label("Offline", "title"))
            return
        route = min(route, key=lambda r: r.get("metric", 0))
        self.dev = route["dev"]
        self.graph = Graph(10_000)
        self.last = None
        wifi = dict(re.findall(r"^\s*(SSID|signal|tx bitrate|freq): (.+)$", run("iw", "dev", self.dev, "link"), re.MULTILINE))
        self.signal = label(style="dim")
        self.add(row(label(wifi.get("SSID", "Ethernet"), "title", width=26), self.signal))
        self.down, self.up = label("󰇚 …"), label("󰕒 …")
        self.down.get_style_context().add_class("accent")
        self.add(row(self.down, self.up), self.graph)
        info = json.loads(run("ip", "-j", "addr", "show", self.dev) or "[{}]")[0]
        address = next((a["local"] for a in info.get("addr_info", []) if a["family"] == "inet"), "none")
        speed = wifi.get("tx bitrate", "").split(" MBit")[0]
        if not speed and (wired := read(f"/sys/class/net/{self.dev}/speed")).isdigit():
            speed = wired
        band = f", {float(wifi['freq']) / 1000:.1f} GHz" if "freq" in wifi else ""
        self.total = label()
        facts = [("Address", label(address)), ("Gateway", label(route.get("gateway", "none")))]
        if speed:
            facts.append(("Link", label(f"{float(speed):.0f} Mbit/s{band}")))
        facts.append(("Since boot", self.total))
        for name, value in facts:
            self.add(row(label(name, "dim"), value))
        self.wifi = "SSID" in wifi
        self.tick()

    def tick(self):
        if not self.dev:
            return
        now = time.monotonic()
        rx, tx = (int(read(f"/sys/class/net/{self.dev}/statistics/{d}_bytes", "0")) for d in ("rx", "tx"))
        if self.last:
            dt = max(now - self.last[0], 0.001)
            speeds = max(rx - self.last[1], 0) / dt, max(tx - self.last[2], 0) / dt
            self.graph.push(*speeds)
            self.down.set_text(f"󰇚 {size(speeds[0])}/s")
            self.up.set_text(f"󰕒 {size(speeds[1])}/s")
        self.last = now, rx, tx
        self.total.set_text(f"󰇚 {size(rx)}  󰕒 {size(tx)}")
        if self.wifi:
            found = re.search(rf"^\s*{re.escape(self.dev)}:\s+\S+\s+\S+\s+(-?\d+)", read("/proc/net/wireless"), re.MULTILINE)
            if found:  # From -100 dBm for nothing to -50 for a perfect signal
                self.signal.set_text(f"󰖩 {min(max(2 * (int(found[1]) + 100), 0), 100)}%")
        self.root.queue_draw()


def processes():
    """The name, processor ticks and private memory of each process."""
    page = os.sysconf("SC_PAGE_SIZE")
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
            resident, shared = Path(f"/proc/{pid}/statm").read_text().split()[1:3]
        except (OSError, ValueError):
            continue  # It has just ended
        name = stat[stat.index("(") + 1 : stat.rindex(")")]
        fields = stat[stat.rindex(")") + 2 :].split()
        yield pid, name, int(fields[11]) + int(fields[12]), max(int(resident) - int(shared), 0) * page


class Top(View):
    """A list of the processes that use the most, which are counted together by name."""

    def add_list(self, length=PROCESSES):
        self.lines = []
        for _ in range(length):
            line = label(width=26), label(align=1.0)
            self.lines.append(line)
            self.add(row(*line))

    def show_list(self, usage, text):
        top = usage.most_common(len(self.lines))
        for i, (name, value) in enumerate(self.lines):
            name.set_text(top[i][0] if i < len(top) else "")
            value.set_text(text(top[i][1]) if i < len(top) else "")


class Cpu(Top):
    def __init__(self):
        super().__init__()
        self.cores = []
        self.usage = label("…", "big")
        self.facts = label(style="dim", align=1.0)
        self.facts.set_justify(Gtk.Justification.RIGHT)
        self.sensor = next((p.parent / "temp1_input" for p in Path("/sys/class/hwmon").glob("*/name")
                            if read(p) in ("k10temp", "coretemp")), None)
        self.add(row(self.usage, self.facts), Drawing(320, 60, self.paint))
        self.add_list()
        self.last = self.sample()
        self.tick()
        GLib.timeout_add(300, lambda: self.tick() and False)  # The first numbers, without a long wait

    def sample(self):
        cores = []
        for line in read("/proc/stat").splitlines():
            if line.startswith("cpu"):
                n = [int(f) for f in line.split()[1:9]]
                cores.append((sum(n), n[3] + n[4]))
        return time.monotonic(), cores, {pid: (name, ticks) for pid, name, ticks, _ in processes()}

    def tick(self):
        load = " ".join(read("/proc/loadavg").split()[:3])
        clocks = [float(mhz) for mhz in re.findall(r"^cpu MHz\s*: (.+)$", read("/proc/cpuinfo"), re.MULTILINE)]
        first = [f"{int(read(self.sensor, '0')) / 1000:.0f}°"] if self.sensor else []
        first += [f"{max(clocks) / 1000:.1f} GHz"] if clocks else []
        self.facts.set_text(f"{'  '.join(first)}\nload {load}")
        now = self.sample()
        if now[0] - self.last[0] < 0.2:
            return
        busy = [1 - (idle - old_idle) / max(total - old, 1)
                for (total, idle), (old, old_idle) in zip(now[1], self.last[1], strict=False)]
        self.usage.set_text(f"{busy[0]:.0%}")
        self.cores = busy[1:]
        ticks = (now[0] - self.last[0]) * os.sysconf("SC_CLK_TCK") * max(len(self.cores), 1)
        usage = Counter()
        for pid, (name, used) in now[2].items():
            before = self.last[2].get(pid)
            if before and used > before[1]:
                usage[name] += (used - before[1]) / ticks
        self.show_list(usage, lambda v: f"{v:.1%}")
        self.last = now
        self.root.queue_draw()

    def paint(self, area, cr, width, height):
        step = width / max(len(self.cores), 1)
        for i, busy in enumerate(self.cores):
            for name, part in (("surface0", 1), ("red" if busy > 0.9 else "mauve", max(busy, 0.03))):
                area.colour(cr, name)
                cr.rectangle(i * step + 1, height * (1 - part), step - 2, height * part)
                cr.fill()


class Nvidia:
    """The first NVIDIA GPU."""

    FIELDS = ("name", "utilization.gpu", "temperature.gpu", "clocks.gr", "power.draw", "power.limit", "fan.speed",
              "memory.used", "memory.total")

    def facts(self):
        """Its name and the numbers of FIELDS. Memory is in MiB. None is a number that it does not have."""
        found = run("nvidia-smi", "--id=0", f"--query-gpu={','.join(self.FIELDS)}", "--format=csv,noheader,nounits")
        values = found.strip().split(", ")
        if len(values) != len(self.FIELDS):
            raise Gone("the GPU does not answer")
        name, *rest = values
        # Not every GPU has all of them, such as a fan.
        return name.replace("NVIDIA ", ""), *(float(v) if re.fullmatch(r"[\d.]+", v) else None for v in rest)

    def processes(self):
        """The memory in MiB of each program, and how much it uses the GPU in percent."""
        memory, usage = Counter(), Counter()
        columns = []
        for text in run("nvidia-smi", "pmon", "--id", "0", "-c", "1", "-s", "um").splitlines():
            fields = text.split()
            if text.startswith("#"):
                columns = columns or [f.lower() for f in fields[1:]]
                continue
            process = dict(zip(columns, fields, strict=False))
            pid = process.get("pid", "-")
            if pid == "-":
                continue  # Nothing uses it
            name = read(f"/proc/{pid}/comm") or process["command"]
            memory[name] += int(process["fb"]) if process["fb"].isdigit() else 0
            usage[name] += int(process["sm"]) if process["sm"].isdigit() else 0
        return memory, usage


class Amd:
    """The AMD GPU with the most memory, as in gpu.sh. Its driver tells everything in files."""

    def __init__(self):
        cards = [p.parent for p in Path("/sys/class/drm").glob("card*/device/gpu_busy_percent")
                 if read(p.parent / "vendor") == "0x1002"]
        if not cards:
            raise Gone("there is no AMD GPU")
        self.card = max(cards, key=lambda c: int(read(c / "mem_info_vram_total", "0")))
        self.sensors = next(self.card.glob("hwmon/hwmon*"), self.card)
        self.address = self.card.resolve().name  # Such as 0000:0b:00.0
        self.name = self.find_name()
        self.last = {}
        self.last_time = 0.0

    def find_name(self):
        """Mesa has a list of them: device, revision, name."""
        ids = [read(self.card / part).removeprefix("0x").upper().zfill(size)
               for part, size in (("device", 4), ("revision", 2))]
        for line in read("/usr/share/libdrm/amdgpu.ids").splitlines():
            fields = [f.strip() for f in line.split(",", 2)]
            if fields[:2] == ids:
                return fields[2].replace("AMD ", "")
        return "AMD GPU"

    def facts(self):
        """The same as of Nvidia."""
        def number(path, unit=1):
            text = read(path)
            return int(text) / unit if text.isdigit() else None

        busy = number(self.card / "gpu_busy_percent")
        if busy is None:
            raise Gone("the GPU does not answer")
        hwmon = self.sensors
        watts = number(hwmon / "power1_average", 1e6)
        if watts is None:
            watts = number(hwmon / "power1_input", 1e6)  # Newer ones have this instead
        fan, full = number(hwmon / "pwm1"), number(hwmon / "pwm1_max")
        return (self.name, busy, number(hwmon / "temp1_input", 1000), number(hwmon / "freq1_input", 1e6), watts,
                number(hwmon / "power1_cap", 1e6), fan / full * 100 if fan is not None and full else None,
                number(self.card / "mem_info_vram_used", 2**20), number(self.card / "mem_info_vram_total", 2**20))

    def clients(self):
        """The program, memory in KiB and busy nanoseconds of everything that has the GPU open."""
        found = {}
        for pid in filter(str.isdigit, os.listdir("/proc")):
            try:
                files = [f for f in os.scandir(f"/proc/{pid}/fd") if os.readlink(f.path).startswith("/dev/dri/")]
            except OSError:
                continue  # It has just ended, or belongs to another user
            for file in files:
                facts = dict(re.findall(r"^drm-([\w-]+):\s*(\S+)", read(f"/proc/{pid}/fdinfo/{file.name}"), re.MULTILINE))
                # A program can have the same one open many times.
                if facts.get("pdev") == self.address and "client-id" in facts:
                    memory = facts.get("resident-vram") or facts.get("memory-vram") or "0"
                    busy = max(int(facts.get(f"engine-{part}", 0)) for part in ("gfx", "compute"))
                    found[facts["client-id"]] = read(f"/proc/{pid}/comm"), int(memory), busy
        return found

    def processes(self):
        """The same as of Nvidia. The usage is since the previous time."""
        memory, usage = Counter(), Counter()
        now, clients = time.monotonic(), self.clients()
        for client, (name, kib, busy) in clients.items():
            memory[name] += kib / 1024
            if client in self.last:
                usage[name] += max(busy - self.last[client], 0) / 1e9 / (now - self.last_time) * 100
        self.last, self.last_time = {client: busy for client, (_, _, busy) in clients.items()}, now
        return memory, usage


class Gpu(Top):
    def __init__(self):
        super().__init__()
        self.gpu = Nvidia() if shutil.which("nvidia-smi") else Amd()
        self.name = label(style="title", width=24)
        self.usage = label(style="big")
        self.facts = label(style="dim", align=1.0)
        self.facts.set_justify(Gtk.Justification.RIGHT)
        self.graph = Graph(1, lines=1)
        self.memory, self.gauge = label(), Gauge(critical=0.95)
        self.add(self.name, row(self.usage, self.facts), self.graph, row(label("Memory", "dim"), self.memory),
                 self.gauge, Gtk.Separator())
        self.add_list()
        self.tick()

    def tick(self):
        name, busy, degrees, mhz, watts, limit, fan, used, total = self.gpu.facts()

        def line(*facts):
            return "  ".join(text.format(value) for text, value in facts if value is not None)

        self.name.set_text(name)
        self.usage.set_text("…" if busy is None else f"{busy:.0f}%")
        power = "{:.0f} W" if limit is None else f"{{:.0f}} of {limit:.0f} W"
        self.facts.set_text(line(("{:.0f}°", degrees), ("{:.0f} MHz", mhz)) + "\n"
                            + line(("fan {:.0f}%", fan), (power, watts)))
        self.graph.push((busy or 0) / 100)
        if used is not None and total:
            self.memory.set_text(f"{used / 1024:.1f}G of {total / 1024:.1f}G")
            self.gauge.set(used / total)
        self.show_processes()

    def show_processes(self):
        """Those with the most memory, and how much they use the GPU."""
        memory, usage = self.gpu.processes()
        top = memory.most_common(len(self.lines))
        for i, (name, value) in enumerate(self.lines):
            process, mib = top[i] if i < len(top) else ("", 0)
            name.set_text(process)
            busy = f"{usage[process]:.0f}%  " if usage[process] >= 0.5 else ""
            value.set_text(f"{busy}{mib / 1024:.1f}G" if process else "")


class Memory(Top):
    every = 2000

    def __init__(self):
        super().__init__()
        self.parts = []
        self.used, self.of = label(style="big"), label(style="dim", align=1.0)
        self.add(row(self.used, self.of), Drawing(320, 10, self.paint))
        self.legend = {}
        for name in ("Cache", "Available", "Swap"):
            self.legend[name] = label()
            self.add(row(label(name, "dim"), self.legend[name]))
        self.add(Gtk.Separator())
        self.add_list()
        self.tick()

    def tick(self):
        info = {k: int(v) * 1024 for k, v in re.findall(r"^(\w+):\s+(\d+) kB$", read("/proc/meminfo"), re.MULTILINE)}

        def gib(n):
            return f"{n / 2**30:.1f}G"

        used = info["MemTotal"] - info["MemAvailable"]
        cache = max(info["MemAvailable"] - info["MemFree"], 0)
        self.parts = [("teal", used / info["MemTotal"]), ("overlay", cache / info["MemTotal"])]
        self.used.set_text(gib(used))
        self.of.set_text(f"of {gib(info['MemTotal'])}")
        self.legend["Cache"].set_text(gib(cache))
        self.legend["Available"].set_text(gib(info["MemAvailable"]))
        self.legend["Swap"].set_text(f"{gib(info['SwapTotal'] - info['SwapFree'])} of {gib(info['SwapTotal'])}")
        usage = Counter()
        for _, name, _, memory in processes():
            usage[name] += memory
        self.show_list(usage, gib)
        self.root.queue_draw()

    def paint(self, area, cr, width, height):
        x = 0
        for name, part in [*self.parts, ("surface0", 1)]:
            area.colour(cr, name)
            cr.rectangle(x, 0, min(part * width, width - x), height)
            cr.fill()
            x += part * width


# The name of the sensor, and the limit if it does not say so itself
CHIPS = {"k10temp": ("CPU", 90), "coretemp": ("CPU", 100), "amdgpu": ("Graphics", 100), "nvme": ("SSD", 85),
         "mt7921_phy0": ("Wi-Fi", 100), "iwlwifi_1": ("Wi-Fi", 100)}
PARTS = {"Tctl": "", "Composite": "", "edge": "", "Package id 0": "", "Tccd1": "cores 1", "Tccd2": "cores 2"}
BOARDS = ("gigabyte_wmi", "asus_wmi_sensors", "nct6798", "it8689")


class Temperatures(View):
    every = 2000

    def __init__(self):
        super().__init__()
        self.rows = {}
        self.add(label("Temperatures", "title"))
        self.list = box(vertical=True, gap=8)
        self.board = label()
        self.board_row = row(label("Motherboard", "dim"), self.board)
        self.add(self.list, self.board_row)
        self.tick()

    def sensors(self):
        """The name, temperature and limit of each part."""
        board = []
        for chip in sorted(Path("/sys/class/hwmon").iterdir(), key=lambda p: int(p.name[5:])):
            kind = read(chip / "name")
            for sensor in sorted(chip.glob("temp*_input")):
                try:
                    degrees = int(sensor.read_text()) / 1000
                except (OSError, ValueError):
                    continue  # Asleep
                if kind in BOARDS and 0 < degrees < 120:  # Others are not connected
                    board.append(degrees)
                part = read(str(sensor).replace("_input", "_label"))
                if kind not in CHIPS or (part and part not in PARTS):
                    continue
                name, limit = CHIPS[kind]
                if kind == "nvme":
                    name = read(chip / "device/model") or name
                    limit = int(read(str(sensor).replace("_input", "_crit"), "0")) / 1000 or limit
                yield " ".join(filter(None, (name, PARTS.get(part)))), degrees, limit
        for line in run("nvidia-smi", "--query-gpu=name,temperature.gpu", "--format=csv,noheader").splitlines():
            name, _, degrees = line.rpartition(", ")
            try:
                yield name.replace("NVIDIA GeForce ", ""), float(degrees), 93
            except ValueError:
                continue  # It has no sensor
        visible(self.board_row, bool(board))
        self.board.set_text("  ".join(f"{d:.0f}°" for d in board))

    def tick(self):
        order = ("CPU", "CPU cores 1", "CPU cores 2")
        found = sorted(self.sensors(), key=lambda s: order.index(s[0]) if s[0] in order else len(order))
        for name, degrees, limit in found:
            if name not in self.rows:
                gauge, value = Gauge(110, 0.8, 0.95), label(align=1.0)
                value.set_width_chars(4)
                self.rows[name] = gauge, value
                name_label = label(name, width=28)
                name_label.set_width_chars(min(len(name), 28))
                line = row(name_label, box(gauge, value, gap=8))
                self.list.pack_start(line, False, False, 0)
                line.show_all()
            gauge, value = self.rows[name]
            gauge.set(degrees / limit)
            value.set_text(f"{degrees:.0f}°")


class Disks(View):
    every = 5000

    def __init__(self):
        super().__init__()
        self.rows = []
        seen = set()
        for line in read("/proc/mounts").splitlines():
            device, mount = line.split()[:2]
            if not device.startswith("/dev/") or device.startswith("/dev/loop") or device in seen:
                continue
            seen.add(device)  # Only once if it is mounted in several places
            mount = re.sub(r"\\(\d{3})", lambda m: chr(int(m[1], 8)), mount)  # Such as \040 for a space
            free, gauge, used = label(), Gauge(warn=0.8), label(style="dim")
            self.rows.append((mount, free, gauge, used))
            self.add(row(label({"/": "System"}.get(mount, mount), "title", width=20), free), gauge)
            buttons = box(button("Open", partial(start, "xdg-open", str(Path.home()) if mount == "/" else mount), "action"),
                          button("Find large files", partial(start, "ghostty", "-e", "ncdu", "-x", mount), "action"),
                          gap=6)
            self.add(row(used, buttons))
        self.tick()

    def tick(self):
        for mount, free, gauge, used in self.rows:
            try:
                s = os.statvfs(mount)
            except OSError:
                continue  # Just unplugged
            total, taken = s.f_blocks * s.f_frsize, (s.f_blocks - s.f_bfree) * s.f_frsize
            part = taken / max(taken + s.f_bavail * s.f_frsize, 1)
            gauge.set(part)
            free.set_text(f"{size(s.f_bavail * s.f_frsize)} free")
            used.set_text(f"{size(taken)} of {size(total)}, {part:.0%}")


class DiskActivity(Top):
    def __init__(self):
        super().__init__()
        source = run("findmnt", "-nvo", "SOURCE", "/").strip()
        tree = run("lsblk", "-snro", "NAME,TYPE", source)
        self.disk = next((line.split()[0] for line in tree.splitlines() if line.endswith(" disk")), "")
        self.busy = label("…", "dim")
        self.read, self.write = label("Read …", "accent"), label("Write …")
        self.graph = Graph(1_000_000)
        self.requests = label(style="dim")
        self.total = label()
        self.add(row(label(read(f"/sys/block/{self.disk}/device/model") or self.disk, "title", width=24), self.busy),
                 row(self.read, self.write), self.graph, self.requests,
                 row(label("Since boot", "dim"), self.total), Gtk.Separator())
        self.add_list(3)
        self.last = self.sample()
        self.tick()
        GLib.timeout_add(300, lambda: self.tick() and False)

    def sample(self):
        numbers = next((line.split()[3:] for line in read("/proc/diskstats").splitlines()
                        if line.split()[2] == self.disk), ["0"] * 11)
        usage = {}
        for pid in filter(str.isdigit, os.listdir("/proc")):
            # Only the programs of this user can be read.
            io = dict(re.findall(r"^(read|write)_bytes: (\d+)$", read(f"/proc/{pid}/io"), re.MULTILINE))
            if io:
                usage[pid] = read(f"/proc/{pid}/comm"), int(io["read"]) + int(io["write"])
        return time.monotonic(), [int(n) for n in numbers], usage

    def tick(self):
        now = self.sample()
        dt = now[0] - self.last[0]
        if dt < 0.2:
            return
        reads, _, read_sectors, _, writes, _, write_sectors, _, _, busy = (
            (new - old) / dt for new, old in zip(now[1][:10], self.last[1][:10], strict=True))
        self.busy.set_text(f"{min(busy / 1000, 1):.0%} busy")
        self.graph.push(read_sectors * 512, write_sectors * 512)
        self.read.set_text(f"Read {size(read_sectors * 512)}/s")
        self.write.set_text(f"Write {size(write_sectors * 512)}/s")
        self.requests.set_text(f"{reads:.0f} reads and {writes:.0f} writes per second")
        self.total.set_text(f"{size(now[1][2] * 512)} read, {size(now[1][6] * 512)} written")
        usage = Counter()
        for pid, (name, used) in now[2].items():
            before = self.last[2].get(pid)
            if before and used > before[1]:
                usage[name] += (used - before[1]) / dt
        self.show_list(usage, lambda v: f"{size(v)}/s")
        if not usage:
            self.lines[0][0].set_text("None of your programs use it now")
        self.last = now


# The logo is a glyph of its font.
PROVIDERS = {
    "claude": ("Claude", "\U00100000", "#d97757", "https://claude.ai/settings/usage"),
    "antigravity": ("Antigravity", "\U00100001", None, None),
    "openai": ("OpenAI Codex", "\U00100002", None, "https://chatgpt.com/codex/settings/usage"),
}
WINDOWS = {"5h": ("5 hours", 5 * 3600), "7d": ("Weekly", 7 * 86400)}


class Llm(View):
    """The limits that llm-usage.py has written to its cache."""

    def __init__(self, provider):
        super().__init__()
        self.provider = provider
        self.asked = 0
        name, glyph, colour, page = PROVIDERS[provider]
        logo = label()
        colour = f" foreground='{colour}'" if colour else ""
        logo.set_markup(f"<span font_family='LLM Usage' size='large'{colour}>{glyph}</span>")
        self.reload = button("󰑐", self.refresh, "icon", "Refresh")
        self.add(row(box(logo, label(name, "title"), gap=8), self.reload))
        self.list = box(vertical=True, gap=8)
        self.note = label(style="dim", width=44, lines=3)
        self.add(self.list, self.note)
        if page:
            self.add(button("Open the usage page", partial(start, "xdg-open", page), "action"))
        self.shown = None
        self.tick()

    def refresh(self):
        self.asked = time.time()
        run("pkill", "-USR1", "-f", f"^python3 .*llm-usage.py {self.provider}$")
        self.tick()

    def tick(self):
        try:
            state = json.loads(read(CACHE / f"llm-usage/{self.provider}.json"))
        except ValueError:
            raise Gone("no numbers yet") from None
        now = time.time()
        # It ignores a refresh that comes too soon after the last one.
        waiting = self.asked > state["tried_at"] and now - self.asked < 20 and self.asked - state["tried_at"] >= 30
        self.reload.set_sensitive(not waiting)
        age = int(now - state["ok_at"]) // 60
        note = "Refreshing…" if waiting else "Updated just now" if age < 1 else f"Updated {age} min ago"
        if state["error"] and not waiting:
            note += f"\nThe last refresh failed: {state['error']}"
        self.note.set_text(note)
        minute = int(now // 60)
        if self.shown != (state["ok_at"], minute):
            self.shown = state["ok_at"], minute
            self.fill(state["limits"], now)

    def fill(self, limits, now):
        for child in self.list.get_children():
            child.destroy()
        group = None
        for limit in limits:
            if limit["group"] != group and len({one["group"] for one in limits}) > 1:
                self.list.pack_start(label(limit["group"], "accent"), False, False, 0)
            group = limit["group"]
            name, length = WINDOWS.get(limit["window"], (limit["window"], 0))
            left = (limit["reset"] or 0) - now
            used = 0 if limit["reset"] and left <= 0 else limit["used"]
            gauge = Gauge()
            gauge.set(used / 100)
            lines = [row(label(name), label(f"{used}% used")), gauge]
            if left > 0:
                at = datetime.datetime.fromtimestamp(limit["reset"])
                lines.append(row(label(f"Resets in {self.span(left)}", "dim"), label(f"{at:%a %H:%M}", "dim")))
                gone = 1 - left / length if length else 0
                if gone > 0.1 and used / gone >= 100 > used:
                    runs_out = (100 - used) / used * gone * length
                    lines.append(label(f"At this pace it runs out in {self.span(runs_out)}", "warning"))
            self.list.pack_start(box(*lines, vertical=True, gap=4), False, False, 0)
        self.list.show_all()

    @staticmethod
    def span(seconds):
        days, hours, minutes = int(seconds) // 86400, int(seconds) % 86400 // 3600, int(seconds) % 3600 // 60
        return f"{days}d {hours}h" if days else f"{hours}h {minutes}m" if hours else f"{minutes}m"


VIEWS = {
    "media": Media,
    "clock": Calendar,
    "pulseaudio": Volume,
    "network": Network,
    "custom-cpu": Cpu,
    "custom-gpu": Gpu,
    "temperature": Temperatures,
    "memory": Memory,
    "disk": Disks,
    "custom-disk-io": DiskActivity,
    "custom-llm-claude": partial(Llm, "claude"),
    "custom-llm-antigravity": partial(Llm, "antigravity"),
    "custom-llm-openai": partial(Llm, "openai"),
}


class Popup:
    def __init__(self):
        self.view = self.name = self.window = None
        self.waiting = self.ticking = 0
        self.inside = False

    def later(self, delay, action):
        if self.waiting:
            GLib.source_remove(self.waiting)

        def fire():
            self.waiting = 0
            action()
            return GLib.SOURCE_REMOVE

        self.waiting = GLib.timeout_add(delay, fire)

    def enter(self, name, x, monitor):
        if name == self.name:
            self.later(0, lambda: None)  # Only stops it from hiding
        elif name in VIEWS:
            self.later(80 if self.window else SHOW_AFTER, lambda: self.show(name, x, monitor))

    def leave(self):
        self.later(HIDE_AFTER, lambda: self.inside or self.hide())

    def hide(self):
        if self.ticking:
            GLib.source_remove(self.ticking)
        if self.window:
            self.window.destroy()
        self.view = self.name = self.window = None
        self.ticking = 0
        self.inside = False

    def show(self, name, x, monitor):
        self.hide()
        window = Gtk.Window()
        frame = Gtk.Box(name="popup")
        window.add(frame)
        GtkLayerShell.init_for_window(window)
        GtkLayerShell.set_namespace(window, "waybar-popup")
        GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
        visual = window.get_screen().get_rgba_visual()
        if visual:
            window.set_visual(visual)
        style(window.get_screen())
        try:
            view = VIEWS[name]()
        except Gone:
            window.destroy()
            return
        frame.add(view.root)
        frame.show_all()
        width = frame.get_preferred_size()[1].width
        area = monitor.get_geometry()
        GtkLayerShell.set_monitor(window, monitor)
        GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(window, GtkLayerShell.Edge.LEFT, True)
        GtkLayerShell.set_margin(window, GtkLayerShell.Edge.TOP, 4)
        GtkLayerShell.set_margin(window, GtkLayerShell.Edge.LEFT, max(min(x - width // 2, area.width - width - 6), 6))
        window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        window.connect("enter-notify-event", self.on_crossing, True)
        window.connect("leave-notify-event", self.on_crossing, False)
        window.show()
        self.view, self.name, self.window = view, name, window
        self.ticking = GLib.timeout_add(view.every, self.tick)

    def on_crossing(self, _, event, inside):
        # GTK also sends one when a button under the mouse is disabled.
        moved = event.mode in (Gdk.CrossingMode.NORMAL, Gdk.CrossingMode.UNGRAB)
        if moved and event.detail != Gdk.NotifyType.INFERIOR:
            self.inside = inside
            if inside:
                self.later(0, lambda: None)
            else:
                self.leave()
        return False

    def tick(self):
        try:
            self.view.tick()
        except Gone:
            self.ticking = 0
            self.hide()
            return GLib.SOURCE_REMOVE
        return GLib.SOURCE_CONTINUE


provider = Gtk.CssProvider()


def style(screen):
    provider.load_from_data((read(CONFIG / "colors.css") + CSS).encode())
    Gtk.StyleContext.add_provider_for_screen(screen, provider, Gtk.STYLE_PROVIDER_PRIORITY_USER)


def main():
    popup = Popup()
    bar = socket.socket(fileno=os.dup(0))
    bar.setblocking(False)
    rest = b""

    def on_input(*_):
        nonlocal rest
        try:
            data = bar.recv(4096)
        except BlockingIOError:
            return True
        except OSError:
            data = b""
        if not data:  # The bar is gone
            Gtk.main_quit()
            return False
        *lines, rest = (rest + data).split(b"\n")
        for line in lines:
            word = line.decode().split()
            if word[0] == "leave":
                popup.leave()
            else:
                display = Gdk.Display.get_default()
                monitors = [display.get_monitor(i) for i in range(display.get_n_monitors())]
                at = int(word[3]), int(word[4])
                monitor = next((m for m in monitors if (m.get_geometry().x, m.get_geometry().y) == at), monitors[0])
                popup.enter(word[1], int(word[2]), monitor)
        return True

    GLib.io_add_watch(bar.fileno(), GLib.IO_IN | GLib.IO_HUP, on_input)
    Gtk.main()


if __name__ == "__main__":
    sys.exit(main())
