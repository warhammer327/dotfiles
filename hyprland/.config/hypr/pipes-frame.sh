#!/bin/bash
# Called by hyprlock's `cmd[update:...]` label mechanism. Grabs the current
# contents of the headless pipes.sh tmux pane named by $1 (window name inside
# the "pipeslock" session) and turns it into a single-line, <br/>-delimited
# blob, since hyprlock's label parser treats literal newlines as nothing and
# needs explicit <br/> tags (with allow_breaks = true on the label) instead.
#
# Usage: pipes-frame.sh edp
#        pipes-frame.sh hdmi

tmux capture-pane -pt "pipeslock:$1" -p 2>/dev/null \
  | sed -e 's/&/\&amp;/g' -e 's/</\&lt;/g' -e 's/>/\&gt;/g' \
  | awk '{printf "%s<br/>", $0}'
