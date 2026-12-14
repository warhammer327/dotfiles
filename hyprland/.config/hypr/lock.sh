#!/bin/bash
grim -o eDP-1 /tmp/lock-eDP-1.png
grim -o HDMI-A-1 /tmp/HDMI-A-1.png

# walking cat on HDMI-A-1 (see cat/lockcat.py)
# CAT_MODE: text = ~10 fps, image = 1 fps (the previous behaviour)
CAT=~/.config/hypr/cat/lockcat.py
CAT_MODE=text
python3 "$CAT" --mode "$CAT_MODE" --init 2>/tmp/lockcat.log
hyprlock --verbose >/tmp/hyprlock.log 2>&1 &
HL=$!
nice -n 10 python3 "$CAT" --mode "$CAT_MODE" --pid "$HL" 2>>/tmp/lockcat.log &
# log hyprlock memory every 30 s while locked (check it stays flat)
(while kill -0 "$HL" 2>/dev/null; do
    echo "$(date +%T) $(ps -o rss= -p "$HL")" >>/tmp/hl-mem.log
    sleep 30
done) &
wait "$HL"
