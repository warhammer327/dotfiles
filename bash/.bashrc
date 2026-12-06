# .bashrc

# ~/.bashrc
SOCK="$HOME/.ssh/ssh-agent.sock"
if ! pgrep -u "$USER" ssh-agent >/dev/null; then
  ssh-agent -a "$SOCK" >/dev/null 2>&1
fi
export SSH_AUTH_SOCK="$SOCK"
ssh-add -l &>/dev/null || ssh-add ~/.ssh/id_ed25519 2>/dev/null

# Source global definitions
if [ -f /etc/bashrc ]; then
  . /etc/bashrc
fi

# User specific environment
if ! [[ "$PATH" =~ "$HOME/.local/bin:$HOME/bin:" ]]; then
  PATH="$HOME/.local/bin:$HOME/bin:$PATH"
fi
export PATH

# Uncomment the following line if you don't like systemctl's auto-paging feature:
# export SYSTEMD_PAGER=

# User specific aliases and functions
if [ -d ~/.bashrc.d ]; then
  for rc in ~/.bashrc.d/*; do
    if [ -f "$rc" ]; then
      . "$rc"
    fi
  done
fi
unset rc

zathura() {
  if [ -z "$1" ]; then
    echo "Usage: zathura-ai <file.pdf>"
    return 1
  fi
  nohup zathura "$1" >/dev/null 2>&1 &
}

alias activenv='[ -f .venv/bin/activate ] && source .venv/bin/activate || echo ".venv not found in current directory"'
alias oc='opencode'
alias urp='uv run python'
alias paath='cd nightshift/paathghor/paathghor_api'
eval "$(starship init bash)" 2>/dev/null || true
export GOPATH=$HOME/.go
export EDITOR='nvim'
export PATH="$PATH:/opt/pycharm/pycharm-2025.3.3/bin"

# opencode
export PATH=/home/rizwan/.opencode/bin:$PATH

function y() {
	local tmp="$(mktemp -t "yazi-cwd.XXXXXX")"
	yazi "$@" --cwd-file="$tmp"
	if cwd="$(command cat -- "$tmp")" && [ -n "$cwd" ] && [ "$cwd" != "$PWD" ]; then
		builtin cd -- "$cwd"
	fi
	rm -f -- "$tmp"
}

export AWS_PROFILE=default
