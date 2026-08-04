#!/bin/bash
WALL_DIR="/home/rizwan/Public"
WALLPAPERS=("1.jpg" "2.webp")
PICK="${WALLPAPERS[$RANDOM % ${#WALLPAPERS[@]}]}"
WALL_PATH="$WALL_DIR/$PICK"

# Start hyprpaper if not already running
if ! pgrep -x hyprpaper >/dev/null; then
  hyprpaper &
  # Wait until hyprpaper's IPC socket actually exists
  for i in {1..20}; do
    hyprctl hyprpaper listloaded >/dev/null 2>&1 && break
    sleep 0.2
  done
fi

hyprctl hyprpaper preload "$WALL_PATH"
sleep 0.2
hyprctl hyprpaper wallpaper "eDP-1,$WALL_PATH"
hyprctl hyprpaper wallpaper "HDMI-A-1,$WALL_PATH"
