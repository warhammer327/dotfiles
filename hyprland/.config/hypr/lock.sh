#!/bin/bash
grim -o eDP-1 /tmp/lock-eDP-1.png
grim -o HDMI-A-1 /tmp/HDMI-A-1.png

# walking cat on HDMI-A-1 (see cat/lockcat.py)
CAT=~/.config/hypr/cat/lockcat.py
python3 "$CAT" --init
hyprlock &
HL=$!
python3 "$CAT" --pid "$HL" &
wait "$HL"
