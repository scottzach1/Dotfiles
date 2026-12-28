#!/bin/sh
# Number of updates for Waybar, from Arch and the AUR. Hover: which ones.
{
	checkupdates 2>/dev/null
	paru -Qua 2>/dev/null
} | jq -Rsc '
	def esc: gsub("&"; "&amp;") | gsub("<"; "&lt;");
	split("\n") | map(select(. != "")) as $all
	| ($all | length) as $n
	| if $n == 0 then {text: "󰄬 up to date", tooltip: "Nothing to update"}
	  else {text: "󰏔 \($n) updates", tooltip: (
		$all[:30] + (if $n > 30 then ["and \($n - 30) more"] else [] end) | map(esc) | join("\n"))} end'
