#!/bin/sh
# Tailscale status for waybar; class drives colour in style.css.
# 󱗼 (nf-md-dots_grid) looks like the Tailscale logo.
command -v tailscale >/dev/null || exit 0 # no output hides the module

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
