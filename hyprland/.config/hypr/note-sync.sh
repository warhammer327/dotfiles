#!/bin/bash
# ---------------------------------------------------------------
# Obsidian <-> Google Drive sync (rclone bisync)
#
# Service file (runs this script at login):
#   ~/.config/systemd/user/obsidian-sync.service
#
# Apply changes to the service file:
#   systemctl --user daemon-reload
#
# Run / restart / check the service:
#   systemctl --user restart obsidian-sync.service
#   systemctl --user status obsidian-sync.service --no-pager
#
# View the journal (log) of the last runs:
#   journalctl --user -u obsidian-sync.service -e --no-pager
#
# Follow the log live:
#   journalctl --user -u obsidian-sync.service -f
#
# Enable / disable running at login:
#   systemctl --user enable obsidian-sync.service
#   systemctl --user disable obsidian-sync.service
#
# Hyprland keybind (hyprland.lua):
#   hl.bind(mainMod .. " + SHIFT + O", hl.dsp.exec_cmd("/home/rizwan/note-sync.sh"))
#
# Script options:
#   ./note-sync.sh           normal sync
#   ./note-sync.sh --first   rebuild baseline (after filter changes or "Must run --resync")
#   ./note-sync.sh --dry     preview only, changes nothing
#   ./note-sync.sh --force   allow a large change once (bypasses the delete safety check)
# ---------------------------------------------------------------

RCLONE=/usr/bin/rclone
LOCAL="$HOME/Documents/Obsidian"
REMOTE="obsidian:Obsidian"
LOCKFILE="${XDG_RUNTIME_DIR:-/tmp}/note-sync.lock"

mkdir -p "$LOCAL"

COMMON=(
  --exclude ".obsidian/**"
  --exclude ".trash/**"
  --conflict-resolve newer
  --max-delete 25
  --verbose
)

# Notification helper (never fails the script if no notification daemon is running)
notify() {
  notify-send "$@" 2>/dev/null || true
}

# Prevent two syncs running at the same time (e.g. keybind + login service)
exec 9>"$LOCKFILE"
if ! flock -n 9; then
  notify "Obsidian sync" "Already running, skipped."
  echo "Another sync is already running." >&2
  exit 0
fi

case "$1" in
--first)
  MODE_ARGS=(--resync)
  LABEL="Baseline rebuild"
  ;;
--dry)
  MODE_ARGS=(--dry-run)
  LABEL="Dry run"
  ;;
--force)
  MODE_ARGS=(--force)
  LABEL="Forced sync"
  ;;
*)
  MODE_ARGS=()
  LABEL="Sync"
  ;;
esac

notify -t 2000 "Obsidian sync" "$LABEL started..."

"$RCLONE" bisync "$LOCAL" "$REMOTE" "${MODE_ARGS[@]}" "${COMMON[@]}"
STATUS=$?

if [ $STATUS -eq 0 ]; then
  notify -t 3000 "Obsidian sync" "$LABEL done ✔"
else
  notify -u critical "Obsidian sync FAILED" \
    "$LABEL failed (exit $STATUS). Check: journalctl --user -u obsidian-sync.service -e"
fi

exit $STATUS
