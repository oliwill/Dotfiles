# Managed by Dotfiles/agents. Do not delay interactive terminal startup.
if status is-interactive; and test -f "$HOME/Dotfiles/agents/sync.sh"
    command bash "$HOME/Dotfiles/agents/sync.sh" </dev/null >/dev/null 2>&1 &
    disown $last_pid 2>/dev/null
end
