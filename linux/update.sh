#!/usr/bin/env bash
# Safe BlockPilot updater. Run from the repository checkout as the normal user:
#   bash linux/update.sh
set -Eeuo pipefail

REPO_DIR="$(git -C "$(dirname "$0")" rev-parse --show-toplevel 2>/dev/null)" || {
  echo "ERROR: Run this script from a BlockPilot Git checkout."
  exit 1
}
BRANCH="$(git -C "$REPO_DIR" branch --show-current)"
if [[ "$BRANCH" != "main" ]]; then
  echo "ERROR: Switch to the main branch first (current: $BRANCH)."
  exit 1
fi
if [[ -n "$(git -C "$REPO_DIR" status --porcelain)" ]]; then
  echo "ERROR: The checkout has local changes. Commit or safely stash them before updating."
  git -C "$REPO_DIR" status --short
  exit 1
fi
if [[ $EUID -eq 0 ]]; then
  echo "ERROR: Run as your normal Linux user, without sudo. The script will request sudo only for installation."
  exit 1
fi

APP=/opt/blockpilot
BACKUP_DIR=/var/backups/blockpilot
HEALTH_URL=http://127.0.0.1:8765/api/health
STAMP="$(date -u +%Y%m%d-%H%M%S)"
BACKUP="$BACKUP_DIR/app-$STAMP.tar.gz"
TMP_BACKUP="/tmp/blockpilot-app-rollback-$STAMP.tar.gz"
ROLLBACK=0

if ! id blockpilot >/dev/null 2>&1 || [[ ! -d "$APP" ]]; then
  echo "ERROR: BlockPilot does not appear to be installed at $APP."
  exit 1
fi
if pgrep -u blockpilot -f '[j]ava' >/dev/null 2>&1; then
  echo "ERROR: A Minecraft/Education Java process is running under blockpilot."
  echo "Stop all worlds and bridges in the BlockPilot website before updating."
  exit 1
fi
command -v curl >/dev/null || { echo "ERROR: curl is required."; exit 1; }

echo "== Checking GitHub main =="
git -C "$REPO_DIR" fetch origin main
git -C "$REPO_DIR" pull --ff-only origin main

echo "== Backing up installed application =="
sudo install -d -m 750 "$BACKUP_DIR"
sudo tar -czf "$TMP_BACKUP" --exclude='./.venv' -C "$APP" .
sudo install -o root -g root -m 600 "$TMP_BACKUP" "$BACKUP"
sudo rm -f "$TMP_BACKUP"
echo "Backup: $BACKUP"

rollback() {
  local rc=$?
  if [[ $ROLLBACK -eq 1 ]]; then
    echo "ERROR: Update failed. Restoring previous application files..."
    sudo find "$APP" -mindepth 1 -maxdepth 1 ! -name .venv -exec rm -rf -- {} +
    sudo tar -xzf "$BACKUP" -C "$APP"
    sudo chown -R root:root "$APP"
    sudo systemctl restart blockpilot || true
    echo "Rollback attempted. Persistent data in /var/lib/blockpilot was not touched."
  fi
  exit "$rc"
}
trap rollback ERR

echo "== Installing update =="
ROLLBACK=1
sudo bash "$REPO_DIR/linux/install.sh"

echo "== Checking service health =="
healthy=0
for _ in $(seq 1 20); do
  if curl --silent --show-error --fail "$HEALTH_URL" >/dev/null 2>&1; then
    healthy=1
    break
  fi
  sleep 2
done
if [[ "$healthy" -ne 1 ]]; then
  echo "ERROR: BlockPilot did not pass its HTTP health check."
  false
fi

ROLLBACK=0
trap - ERR
echo "SUCCESS: BlockPilot is updated and healthy."
echo "Application backup: $BACKUP"
echo "Worlds, mods, saves, and account data under /var/lib/blockpilot were preserved."
# Keep the five newest application backups.
sudo bash -c 'ls -1t /var/backups/blockpilot/app-*.tar.gz 2>/dev/null | tail -n +6 | xargs -r rm -f --'
