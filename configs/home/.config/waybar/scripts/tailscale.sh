#!/bin/sh
# Tailscale for waybar.
#   tailscale.sh         print the status as JSON; class drives colour in style.css
#   tailscale.sh toggle  connect or disconnect (needs `tailscale set --operator=$USER` once)
# 󱗼 (nf-md-dots_grid) looks like the Tailscale logo.
command -v tailscale >/dev/null || exit 0 # no output hides the module

if [ "$1" = toggle ]; then
    case $(tailscale status --json 2>/dev/null | jq -r .BackendState) in
        Running | Starting) error=$(tailscale down 2>&1) ;;
        Stopped) error=$(timeout 15 tailscale up 2>&1) ;;
        *) exec trayscale ;; # signed out: sign in there
    esac || notify-send "Tailscale" "$error"
    pkill -RTMIN+8 -x waybar # show the new state now
    exit
fi

status=$(tailscale status --json 2>/dev/null)
[ -n "$status" ] || status='{"BackendState":"NoState"}'
printf '%s' "$status" | jq -c '
    def esc: gsub("&"; "&amp;") | gsub("<"; "&lt;");
    def name: (.DNSName // "" | split(".")[0]) as $n | (if ($n // "") == "" then .HostName else $n end) // "?" | esc;
    [.Peer[]?] as $peers
    | ($peers | map(select(.ExitNode)) | first) as $exit
    | if .BackendState == "Running" then {
        text: ("󱗼 " + (if $exit then $exit | name else "on" end)),
        class: (if $exit then "exit-node" else "connected" end),
        tooltip: ([
            "<b>Tailscale</b>",
            "\(.Self | name)  \(.Self.TailscaleIPs[0] // "")",
            (if $exit then "Exit node: \($exit | name)" else empty end),
            (.Health[]? | "⚠ " + esc),
            "",
            ($peers | sort_by((.Online | not), name)[]
                | (if .Online then "● " else "○ " end) + name + "  " + (.TailscaleIPs[0] // ""))
        ] | join("\n"))
      }
      elif .BackendState == "Starting" then {text: "󱗼 …", class: "connecting", tooltip: "Tailscale is connecting"}
      elif .BackendState == "NeedsLogin" then {text: "󱗼 sign in", class: "connecting", tooltip: "Tailscale is signed out"}
      elif .BackendState == "Stopped" then {text: "󱗼 off", class: "disconnected", tooltip: "Tailscale is disconnected"}
      else {text: "󱗼 off", class: "disconnected", tooltip: "Tailscale is not running"} end'
