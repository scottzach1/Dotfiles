#!/usr/bin/env python3
"""What is playing, for Waybar.

media.py                          Prints the track as JSON, on every change.
media.py previous|play-pause|next Controls the player that is on the bar.
media.py open                     Goes to its window.

The cover and the buttons are modules of their own, so that each can be clicked. They read
the files that this writes to $XDG_RUNTIME_DIR/waybar-media, when they get SIGRTMIN+8.
Without a player the files are empty, which hides the buttons. The cover needs the path of a
file that does not exist for that, as Waybar keeps the last one if there is no path.
"""
import base64
import html
import json
import os
import subprocess
import sys
import threading
import urllib.parse
import urllib.request
from pathlib import Path

SIGNAL = 8  # The same as in config.jsonc
MAX_TEXT = 45
MAX_COVER = 10_000_000
NO_COVER = "/nonexistent"
DIR = Path(os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}") / "waybar-media"


def open_window(player):
    """Focuses the window of the player, or asks the player to show one if it has none."""
    def run(*cmd):
        return subprocess.run(cmd, check=False, capture_output=True, text=True).stdout

    bus = (f"org.mpris.MediaPlayer2.{player}", "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2")
    entry = run("busctl", "--user", "--json=short", "get-property", *bus, "DesktopEntry")
    names = {player.split(".")[0].lower()}
    if entry:
        names.add(json.loads(entry)["data"].lower())
    for node in run("zbspc", "query", "-N", "-n", ".window").split():
        client = json.loads(run("zbspc", "query", "-T", "-n", node) or "{}").get("client") or {}
        if client.get("className", "").lower() in names:
            run("zbspc", "node", node, "-f")
            return
    run("busctl", "--user", "call", *bus, "Raise")


if len(sys.argv) > 1:
    try:
        player = (DIR / "player").read_text()
    except OSError:
        player = ""
    if player and sys.argv[1] == "open":
        open_window(player)
    elif player:
        subprocess.run(["playerctl", "-p", player, sys.argv[1]], check=False)
    sys.exit()

import gi

gi.require_version("Playerctl", "2.0")
from gi.repository import GLib, Playerctl

PLAYING, PAUSED = Playerctl.PlaybackStatus.PLAYING, Playerctl.PlaybackStatus.PAUSED


def write(name, text):
    """Whether the file changed. Replaces it in one go, as Waybar may be reading it."""
    path = DIR / name
    if path.exists() and path.read_text() == text:
        return False
    tmp = DIR / f".{name}.{os.getpid()}"
    tmp.write_text(text)
    tmp.replace(path)
    return True


def image_type(data):
    if data.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if data.startswith(b"\x89PNG"):
        return "png"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    raise ValueError("not a JPEG, PNG or WebP")


def make_cover(url):
    """An SVG of the cover with round corners, which stays sharp at any scale."""
    if urllib.parse.urlsplit(url).scheme not in ("http", "https", "file", "data"):
        raise ValueError("unknown kind of address")
    with urllib.request.urlopen(url, timeout=10) as r:
        data = r.read(MAX_COVER + 1)
    if len(data) > MAX_COVER:
        raise ValueError("too large")
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 100 100">'
        '<clipPath id="c"><rect width="100" height="100" rx="18"/></clipPath>'
        '<image width="100" height="100" preserveAspectRatio="xMidYMid slice" clip-path="url(#c)" '
        f'href="data:image/{image_type(data)};base64,{base64.b64encode(data).decode()}"/></svg>'
    )


class Media:
    def __init__(self):
        self.players = []  # The one that started playing last comes first
        self.shown = None
        self.pending = False
        self.printed = None
        self.cover_url = None  # Not known yet
        self.manager = Playerctl.PlayerManager()
        self.manager.connect("name-appeared", lambda _, name: self.add(name))
        self.manager.connect("player-vanished", lambda _, player: self.remove(player))
        for name in self.manager.props.player_names:
            self.add(name)
        self.queue()

    def add(self, name):
        try:
            player = Playerctl.Player.new_from_name(name)
        except GLib.Error:
            return  # Already gone
        player.connect("playback-status", self.on_status)
        player.connect("metadata", self.queue)
        self.manager.manage_player(player)
        self.players.append(player)
        self.queue()

    def remove(self, player):
        self.players = [p for p in self.players if p is not player]
        self.queue()

    def on_status(self, player, status):
        if status == PLAYING:
            self.players.sort(key=lambda p: p is not player)
        self.queue()

    def queue(self, *_):
        """Players send several changes at once for a new track, so wait for the last."""
        if not self.pending:
            self.pending = True
            GLib.timeout_add(150, self.update)

    def current(self):
        """The last one to start playing, or else the one that is already on the bar, or else any that is paused."""
        usable = [p for p in self.players if p.get_title() and p.props.playback_status in (PLAYING, PAUSED)]
        usable.sort(key=lambda p: 0 if p.props.playback_status == PLAYING else 1 if p is self.shown else 2)
        return usable[0] if usable else None

    def update(self):
        self.pending = False
        try:
            self.shown = self.current()
            self.show(self.shown)
        except (BrokenPipeError, OSError):
            os._exit(0)  # Waybar is gone
        return GLib.SOURCE_REMOVE

    def show(self, player):
        def button(icon, enabled=True):
            return json.dumps({"text": icon, "class": "enabled" if enabled else "disabled"}) if player else ""

        playing = player and player.props.playback_status == PLAYING
        changed = [
            write("player", player.props.player_instance if player else ""),
            write("previous", button("󰒮", player and player.props.can_go_previous)),
            write("play-pause", button("󰏤" if playing else "󰐊")),
            write("next", button("󰒭", player and player.props.can_go_next)),
        ]
        url = (player.print_metadata_prop("mpris:artUrl") or "") if player else ""
        if url != self.cover_url:
            self.cover_url = url
            if not url:
                changed.append(write("cover", NO_COVER))
            else:  # The last cover stays until this one is there, so that the buttons do not move
                threading.Thread(target=self.load_cover, args=(url,), daemon=True).start()
        if any(changed):
            self.refresh()

        out = {"text": ""}
        if player:
            title, artist, album = player.get_title(), player.get_artist(), player.get_album()
            text = f"{title} · {artist}" if artist else title
            if len(text) > MAX_TEXT:
                text = text[: MAX_TEXT - 1].rstrip() + "…"
            lines = [f"<b>{html.escape(title)}</b>"]
            lines += [html.escape(s) for s in (artist, album) if s]
            lines += ["", html.escape(player.props.player_name.capitalize()) + ("" if playing else ", paused")]
            out = {"text": html.escape(text), "tooltip": "\n".join(lines), "class": "playing" if playing else "paused"}
        if out != self.printed:
            self.printed = out
            print(json.dumps(out), flush=True)

    def load_cover(self, url):
        try:
            svg = make_cover(url)
        except Exception:  # noqa: BLE001  Without a cover, the rest still works
            svg = None
        GLib.idle_add(self.set_cover, url, svg)

    def set_cover(self, url, svg):
        if url == self.cover_url:  # Not for a track that was skipped in the meantime
            if svg:
                write("cover.svg", svg)
            write("cover", str(DIR / "cover.svg") if svg else NO_COVER)
            self.refresh()
        return GLib.SOURCE_REMOVE

    def refresh(self):
        subprocess.run(["pkill", f"-RTMIN+{SIGNAL}", "-x", "waybar"], check=False)


DIR.mkdir(mode=0o700, exist_ok=True)
media = Media()
GLib.MainLoop().run()
