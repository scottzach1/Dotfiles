# Settings and abbreviations for fish. The prompt is in functions/fish_prompt.fish.

fish_add_path ~/.local/bin
fish_add_path ~/.dotnet/tools

set -x EDITOR /usr/bin/nvim
set -x BROWSER /usr/bin/google-chrome-stable
set -x TERMINAL /usr/bin/ghostty
set -x QT_QPA_PLATFORMTHEME qt5ct
set -x OP_BIOMETRIC_UNLOCK_ENABLED true
set -x CI_REGISTRY localhost:5000
set -x CI_REGISTRY_IMAGE localhost:5000

# No greeting
function fish_greeting
end

# Shell
abbr -a q exit
abbr -a s sudo
abbr -a t true
abbr -a f false
abbr -a .. 'cd ../'
abbr -a ... 'cd ../..'
abbr -a .... 'cd ../../..'

# Listing
abbr -a ll 'ls -l'
abbr -a la 'ls -Al' # Hidden files too
abbr -a lx 'ls -lXB' # By extension
abbr -a lk 'ls -lSr' # By size, biggest last
abbr -a lt 'ls -ltr' # By time of the last change, newest last
abbr -a lc 'ls -ltcr' # The same, for changes of owner and permissions too
abbr -a lu 'ls -ltur' # By time of the last use, newest last
abbr -a lm 'ls -al | more'
abbr -a lr 'ls -lR'

# Git
abbr -a g git
abbr -a gs 'git status'
abbr -a gp 'git push'
abbr -a gpf 'git push --force'
abbr -a ga 'git add'
abbr -a gl 'git log'
abbr -a gd 'git diff'
abbr -a gb 'git branch'
abbr -a gf 'git fetch --all'
abbr -a gm 'git merge'
abbr -a gc 'git commit -m'
abbr -a gca 'git commit --amend -m'
abbr -a gcl 'git clone'
abbr -a gclr 'git clone --recursive'
abbr -a gch 'git checkout'
abbr -a gpu 'git pull'
abbr -a gpur 'git pull --rebase'
abbr -a gpuuh 'git pull origin master --allow-unrelated-histories'
abbr -a gco 'git config'
abbr -a gri 'git rebase -i'
abbr -a grc 'git rebase --continue'
abbr -a pre 'pre-commit run --all'

# Applications
abbr -a c claude
abbr -a v nvim
abbr -a sv 'sudo nvim'
abbr -a lightmode 'darkman set light'
abbr -a darkmode 'darkman set dark'
abbr -a tailnode 'sudo tailscale status --peers --json | jq ".ExitNodeStatus"'
