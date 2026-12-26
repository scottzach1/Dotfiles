#!/usr/bin/env python3
"""Polybar and Waybar module: LLM subscription usage (percent USED, 5-hour and weekly).

  llm-usage.py claude|antigravity|openai            run forever, one line per refresh
  llm-usage.py claude|antigravity|openai --details  show details in a rofi popup
  llm-usage.py claude|antigravity|openai --waybar   run forever, printing JSON for Waybar

A provider whose CLI is missing or signed out prints an empty line, which hides
its module. It reappears by itself after signing in.

Send SIGUSR1 to the running process to refresh immediately.
"""
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
from datetime import datetime
from pathlib import Path

INTERVAL = 300  # seconds between refreshes
MIN_GAP = 30  # ignore clicks sooner than this after the last refresh
STALE = 900  # grey out the numbers once they are this old
WARN, CRIT = 70, 90  # percent used

GREEN, YELLOW, RED, DIM = "#50fa7b", "#f1fa8c", "#ff5555", "#88868a"
TRACK, LABEL = "#6272a4", "#a9adc4"  # empty part of a bar, small labels
TEXT = "#f8f8f2"
STEPS = 20  # bar resolution; see llm-usage-font.py for the glyphs
ICONS = {"claude": ("\U00100000", "#d97757"), "antigravity": ("\U00100001", "#8be9fd"),
         "openai": ("\U00100002", "#f8f8f2")}
NAMES = {"claude": "Claude", "antigravity": "Antigravity", "openai": "OpenAI Codex"}
HOME = Path.home()
WAYBAR = False  # set by --waybar
WAYBAR_COLORS = HOME / ".config/waybar/colors.css"
CACHE = Path(os.environ.get("XDG_CACHE_HOME") or HOME / ".cache") / "llm-usage"


class NotSetUp(Exception):
    """The CLI is not installed or has no usable login: hide the module."""


def find_cli(name):
    # polybar may run with a shorter PATH than the login shell
    path = os.environ.get("PATH", os.defpath) + f":{HOME}/.local/bin:{HOME}/.bun/bin"
    exe = shutil.which(name, path=path)
    if not exe:
        raise NotSetUp(f"{name} is not installed")
    return exe


# --- providers: each returns [{group, window, used, reset}], reset = epoch|None

def epoch(iso):
    return datetime.fromisoformat(iso).timestamp() if iso else None


CLAUDE_AUTH = HOME / ".claude/.credentials.json"
CODEX_AUTH = Path(os.environ.get("CODEX_HOME") or HOME / ".codex") / "auth.json"


def fetch_claude():
    """Same endpoint as Claude Code's /usage. The token is only read, never
    refreshed here: refreshing could race with Claude Code and log it out."""
    find_cli("claude")
    try:
        creds = json.loads(CLAUDE_AUTH.read_text()).get("claudeAiOauth") or {}
    except FileNotFoundError:
        creds = {}
    login_ends = creds.get("refreshTokenExpiresAt")
    if not creds.get("accessToken") or login_ends and login_ends / 1000 < time.time():
        raise NotSetUp("not signed in to Claude Code")
    if creds["expiresAt"] / 1000 < time.time():
        raise RuntimeError("login token expired; it renews next time you use Claude Code")
    req = urllib.request.Request(
        "https://api.anthropic.com/api/oauth/usage",
        headers={
            "Authorization": "Bearer " + creds["accessToken"],
            "anthropic-beta": "oauth-2025-04-20",
            "User-Agent": "llm-usage",
        },
    )
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.load(r)
    windows = {"session": "5h", "weekly": "7d"}
    out = []
    for lim in data["limits"]:
        model = ((lim.get("scope") or {}).get("model") or {}).get("display_name")
        out.append({
            "group": model or "All models",
            "window": windows.get(lim["group"], lim["group"]),
            "used": lim["percent"],
            "reset": epoch(lim["resets_at"]),
        })
    return out


def agy_usage(home=None):
    env = dict(os.environ, AGY_CLI_DISABLE_AUTO_UPDATE="true")
    if home:
        env.update(HOME=str(home), AGY_CLI_FORCE_FILE_TOKEN_STORAGE="1")
    p = subprocess.run([find_cli("agy"), "usage", "--json"], env=env,
                       stdin=subprocess.DEVNULL, capture_output=True, text=True, timeout=60)
    try:
        return json.loads(p.stdout)["command"]["data"]["groups"]
    except (ValueError, KeyError, TypeError):
        msg = (p.stderr or p.stdout).strip()[:200] or "agy usage failed"
        raise (NotSetUp if "sign in" in msg else RuntimeError)(msg) from None


def agy_usage_t3():
    """Use T3 Code's Antigravity login, through a scratch HOME that symlinks
    to its token so that nothing else in T3's profile is touched."""
    tokens = list((HOME / ".t3/userdata/providers/antigravity").glob(
        "*/antigravity-acp/antigravity-oauth-token"))
    if not tokens:
        raise NotSetUp("not signed in to Antigravity")
    token = max(tokens, key=lambda p: p.stat().st_mtime)
    app = CACHE / "agy-home/.gemini/antigravity-cli"
    app.mkdir(parents=True, exist_ok=True)
    link = app / token.name
    link.unlink(missing_ok=True)
    link.symlink_to(token)
    try:
        return agy_usage(CACHE / "agy-home")
    finally:
        link.unlink(missing_ok=True)
        for log in (app / "log").glob("*.log"):  # agy writes a new log every run
            log.unlink(missing_ok=True)


def fetch_antigravity():
    try:
        groups = agy_usage()
    except NotSetUp:
        find_cli("agy")
        groups = agy_usage_t3()
    windows = {"5h": "5h", "weekly": "7d"}
    return [{
        "group": g["name"],
        "window": windows.get(b["window"], b["window"]),
        # a missing fraction means zero left (protobuf-style JSON omits zeros)
        "used": round(100 * (1 - b.get("remaining_fraction", 0))),
        "reset": epoch(b.get("reset_time")),
    } for g in groups for b in sorted(g["buckets"], key=lambda b: b["window"] != "5h")]


def codex_rate_limits():
    """Ask Codex itself, so that it handles its own token refresh."""
    requests = [
        {"id": 1, "method": "initialize",
         "params": {"clientInfo": {"name": "llm-usage", "version": "1"}}},
        {"method": "initialized"},
        {"id": 2, "method": "account/rateLimits/read"},
    ]
    p = subprocess.Popen([find_cli("codex"), "app-server"], cwd=HOME, text=True,
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                         stderr=subprocess.DEVNULL)
    timer = threading.Timer(45, p.kill)
    timer.start()
    try:
        p.stdin.write("".join(json.dumps(r) + "\n" for r in requests))
        p.stdin.flush()
        for line in p.stdout:
            msg = json.loads(line)
            if msg.get("id") == 2:
                break
        else:
            raise RuntimeError("codex gave no answer")
    finally:
        timer.cancel()
        p.kill()
        p.communicate()
    if "error" in msg:
        text = msg["error"]["message"]
        signed_out = any(t in text.lower() for t in ("401 unauthorized", "authentication required", "sign in"))
        raise (NotSetUp if signed_out else RuntimeError)(text[:200])
    return msg["result"]


def fetch_openai():
    find_cli("codex")
    if not CODEX_AUTH.exists():
        raise NotSetUp("not signed in to Codex")
    result = codex_rate_limits()
    main = result["rateLimits"]
    others = [s for k, s in (result.get("rateLimitsByLimitId") or {}).items()
              if k != (main.get("limitId") or "codex")]
    out = []
    for snap in [main, *others]:
        name = "All models" if snap is main else snap.get("limitName") or snap.get("limitId")
        for win in (snap.get("primary"), snap.get("secondary")):
            if not win:
                continue
            mins = win.get("windowDurationMins") or 0
            out.append({
                "group": name or "Other",
                "window": f"{round(mins / 1440)}d" if mins >= 1440 else f"{round(mins / 60)}h",
                "used": round(win["usedPercent"]),
                "reset": win.get("resetsAt"),
            })
    if not out:
        raise RuntimeError("Codex reported no limits")
    return out


FETCH = {"claude": fetch_claude, "antigravity": fetch_antigravity, "openai": fetch_openai}
AUTH_FILES = {"claude": CLAUDE_AUTH, "openai": CODEX_AUTH}


def auth_stamp(provider):
    """Changes when the user signs in or out."""
    try:
        return AUTH_FILES[provider].stat().st_mtime
    except (KeyError, OSError):
        return None


def due(provider, state):
    age = time.time() - state["tried_at"]
    if state.get("hidden") and provider in AUTH_FILES:
        # don't keep retrying a dead login; look again once it changes
        return age >= 3600 or state.get("auth") != auth_stamp(provider)
    return age >= INTERVAL


# --- cache

def load(provider):
    try:
        return json.loads((CACHE / f"{provider}.json").read_text())
    except (OSError, ValueError):
        return {"limits": [], "ok_at": 0, "tried_at": 0, "error": None}


def refresh(provider):
    state = load(provider)
    state["tried_at"] = time.time()
    try:
        state["limits"] = FETCH[provider]()
        state["ok_at"], state["error"], state["hidden"] = time.time(), None, False
    except NotSetUp as e:
        state["limits"], state["error"], state["hidden"] = [], str(e), True
    except Exception as e:  # keep the last good numbers, shown dimmed
        state["error"] = str(e) or type(e).__name__
    state["auth"] = auth_stamp(provider)
    CACHE.mkdir(parents=True, exist_ok=True)
    tmp = CACHE / f"{provider}.tmp"
    tmp.write_text(json.dumps(state))
    tmp.replace(CACHE / f"{provider}.json")
    return state


def used(lim):
    """Percent used, or 0 if the window has reset since the last fetch."""
    return 0 if lim["reset"] and lim["reset"] < time.time() else lim["used"]


# --- output

def use_waybar():
    """Switch to Pango markup and to Waybar's palette. Waybar restarts its
    scripts when it reloads, so a day/night switch is picked up as well."""
    global WAYBAR, GREEN, YELLOW, RED, DIM, TRACK, LABEL, TEXT
    WAYBAR = True
    try:
        css = WAYBAR_COLORS.read_text()
    except OSError:
        return
    c = dict(re.findall(r"@define-color\s+(\w+)\s+(#\w+)", css))
    GREEN, YELLOW, RED = c.get("green", GREEN), c.get("yellow", YELLOW), c.get("red", RED)
    DIM = TRACK = c.get("overlay", TRACK)
    LABEL, TEXT = c.get("subtext", LABEL), c.get("text", TEXT)
    ICONS["antigravity"] = (ICONS["antigravity"][0], c.get("blue", TEXT))
    ICONS["openai"] = (ICONS["openai"][0], TEXT)


def span(text, color, extra=""):
    text = str(text).replace("&", "&amp;").replace("<", "&lt;")
    return f"<span foreground='{color}' {extra}>{text}</span>"


def tag(text, color):
    return span(text, color) if WAYBAR else f"%{{F{color}}}{text}%{{F-}}"


def glyphs(tagged):
    """Draw with the "LLM Usage" font (font-1 in polybar)."""
    if WAYBAR:
        return f"<span font_family='LLM Usage'>{tagged}</span>"
    return "%{T2}" + tagged + "%{T-}"


def level(u):
    return RED if u >= CRIT else YELLOW if u >= WARN else GREEN


def gauge(u, color):
    n = round(min(max(u, 0), 100) / 100 * STEPS)
    if u > 0:
        n = max(n, 1)  # any use at all shows a sliver
    return glyphs(tag(chr(0x100100 + n), color) + tag(chr(0x100200 + n), TRACK))


def stale(state):
    return bool(state["error"]) and time.time() - state["ok_at"] > STALE


def bar_line(provider, state):
    if state.get("hidden"):
        return ""
    glyph, brand = ICONS[provider]
    icon = glyphs(tag(glyph, brand))
    limits = state["limits"]
    if not limits:
        return f"{icon} {tag('n/a', RED)}"
    main = limits[0]["group"]
    groups = {}
    for lim in limits:
        groups.setdefault(lim["group"], []).append(lim)
    parts = [icon]
    for name, lims in groups.items():
        # secondary model groups only appear once they have been used
        if name != main:
            if not any(used(l) for l in lims):
                continue
            parts.append(tag(name.split()[0], LABEL))
        for lim in lims:
            u = used(lim)
            color = DIM if stale(state) else level(u)
            text = tag(f"{u}%", color) if stale(state) or u >= WARN else f"{u}%"
            parts.append(f"{tag(lim['window'], LABEL)} {gauge(u, color)} {text}")
    return "  ".join(parts)


def reset_text(ts):
    left = int((ts or 0) - time.time())
    if left <= 0:
        return ""
    d, h, m = left // 86400, left % 86400 // 3600, left % 3600 // 60
    span = f"{d}d {h}h" if d else f"{h}h {m}m" if h else f"{m}m"
    return f"resets in {span} ({datetime.fromtimestamp(ts):%a %H:%M})"


def details_markup(provider, state):
    lines = [span(NAMES[provider], ICONS[provider][1], "weight='bold' size='large'")]
    group = None
    main = state["limits"][0]["group"] if state["limits"] else None
    for lim in sorted(state["limits"], key=lambda l: l["group"] != main):
        if lim["group"] != group:
            group = lim["group"]
            lines += ["", span(group, TEXT, "weight='bold'")]
        u = used(lim)
        n = min(20, max(round(u / 5), 1 if u else 0))
        window = {"5h": "5 hours", "7d": "Weekly"}.get(lim["window"], lim["window"])
        lines.append(f"{window:<8} " + span("━" * n, level(u)) + span("━" * (20 - n), TRACK)
                     + f" {u:>3}%  " + span(reset_text(lim["reset"]), LABEL))
    lines.append("")
    if state["ok_at"]:
        lines.append(span(f"Updated {datetime.fromtimestamp(state['ok_at']):%a %H:%M}", LABEL))
    if state["error"]:
        lines.append(span(f"Last refresh failed: {state['error']}", RED))
    return "\n".join(lines)


def waybar_line(provider, state):
    text = bar_line(provider, state)  # Waybar hides a module with empty text
    tooltip = details_markup(provider, state) if text else ""
    return json.dumps({"text": text, "tooltip": tooltip}, ensure_ascii=False)


def details(provider):
    markup = details_markup(provider, load(provider))
    theme = (
        "* { font: \"FiraCode Nerd Font 11\"; }"
        "window { width: 660px; border: 2px; border-color: #6272a4; border-radius: 8px;"
        " background-color: #282a36; }"
        "error-message, textbox { background-color: #282a36; border: 0; }"
        "error-message { padding: 18px; }"
    )
    # -m -3: open at the mouse pointer
    subprocess.run(["rofi", "-m", "-3", "-markup", "-theme-str", theme, "-e", markup])


def run(provider):
    signal.pthread_sigmask(signal.SIG_BLOCK, {signal.SIGUSR1})
    line = waybar_line if WAYBAR else bar_line
    state = load(provider)
    forced = None
    if state["limits"]:
        print(line(provider, state), flush=True)
    while True:
        if forced and time.time() - state["tried_at"] < MIN_GAP:
            forced = None  # the usage APIs rate-limit rapid requests
        if forced or due(provider, state):
            state = refresh(provider)
        print(line(provider, state), flush=True)
        # wake every minute so window resets and new logins show up promptly
        forced = signal.sigtimedwait({signal.SIGUSR1}, 60)


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in FETCH:
        sys.exit(__doc__)
    if "--waybar" in sys.argv:
        use_waybar()
    try:
        details(sys.argv[1]) if "--details" in sys.argv else run(sys.argv[1])
    except (BrokenPipeError, KeyboardInterrupt):
        os._exit(0)
