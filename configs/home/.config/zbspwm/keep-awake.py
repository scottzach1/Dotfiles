#!/usr/bin/python3
"""Hot corner: while the pointer is in the bottom left of a screen, hypridle does nothing.

keep-awake.py          runs the corner (started by bspwmrc)
keep-awake.py --idle   exits with 0 if hypridle may act, for its condition_cmd
"""
import fcntl
import os
import sys

SIZE = 6  # pixels
PATH = os.path.join(os.environ["XDG_RUNTIME_DIR"], "zbspwm-keep-awake")

# The pointer being in the corner is a lock on this file, not the file itself. The kernel
# drops it if this program ever dies, so a crash cannot leave the screen unlocked for good.
state = os.open(PATH, os.O_RDWR | os.O_CREAT | os.O_CLOEXEC, 0o600)

if sys.argv[1:] == ["--idle"]:
    try:
        fcntl.flock(state, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        sys.exit(1)
    sys.exit(0)

import gi

gi.require_version("Gdk", "3.0")
gi.require_version("Gtk", "3.0")
gi.require_version("GtkLayerShell", "0.1")
from gi.repository import Gdk, GLib, Gtk, GtkLayerShell

corners = {}  # monitor -> window
inside = set()


def update():
    fcntl.flock(state, fcntl.LOCK_SH if inside else fcntl.LOCK_UN)


def enter(_window, _event, monitor):
    inside.add(monitor)
    update()


def leave(_window, _event, monitor):
    inside.discard(monitor)
    update()


def draw(_window, context):
    context.set_source_rgba(0, 0, 0, 0)
    context.set_operator(0)  # clear
    context.paint()
    return True


def add(_display, monitor):
    window = Gtk.Window()
    GtkLayerShell.init_for_window(window)
    GtkLayerShell.set_namespace(window, "keep-awake")
    GtkLayerShell.set_monitor(window, monitor)
    GtkLayerShell.set_layer(window, GtkLayerShell.Layer.OVERLAY)
    GtkLayerShell.set_exclusive_zone(window, -1)
    for edge in (GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.BOTTOM):
        GtkLayerShell.set_anchor(window, edge, True)
    window.set_visual(window.get_screen().get_rgba_visual())
    window.set_app_paintable(True)
    window.set_size_request(SIZE, SIZE)
    window.add_events(Gdk.EventMask.ENTER_NOTIFY_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK)
    window.connect("draw", draw)
    window.connect("enter-notify-event", enter, monitor)
    window.connect("leave-notify-event", leave, monitor)
    window.show_all()
    corners[monitor] = window


def remove(_display, monitor):
    if window := corners.pop(monitor, None):
        window.destroy()
    inside.discard(monitor)
    update()


display = Gdk.Display.get_default()
if display is None:
    sys.exit("keep-awake: there is no display")
display.connect("monitor-added", add)
display.connect("monitor-removed", remove)
display.connect("closed", lambda *_: Gtk.main_quit())
for i in range(display.get_n_monitors()):
    add(display, display.get_monitor(i))
Gtk.main()
