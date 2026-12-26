# One-line prompt from github.com/scottzach1/dracula-theme-omf:  ➜ dir (branch) ✔
# Uses the terminal's named colours, so it follows darkman's light/dark switch.
function fish_prompt
    set -l last_status $status

    # Notify once if a command took more than 5 minutes.
    if test "$CMD_DURATION" -gt 300000 2>/dev/null; and test "$status_generation" != "$__prompt_generation"
        echo "The last command took "(math "$CMD_DURATION / 1000")" seconds."
    end
    set -g __prompt_generation $status_generation

    # Green arrow, or red if the last command failed.
    set -l arrow_colour green
    test $last_status -eq 0; or set arrow_colour red
    echo -ns (set_color $arrow_colour) '➜  ' (set_color magenta) (path basename (prompt_pwd))

    # Branch (or commit, when detached), then ✔ if clean and ✗ if not.
    set -l branch (command git symbolic-ref --short HEAD 2>/dev/null; or command git rev-parse --short HEAD 2>/dev/null)
    if test -n "$branch"
        echo -ns ' ' (set_color cyan) "($branch)"
        if test -n "$(command git status -s --ignore-submodules=dirty 2>/dev/null)"
            echo -ns (set_color yellow) ' ✗'
        else
            echo -ns (set_color green) ' ✔'
        end
    end

    echo -ns (set_color normal) ' '
end
