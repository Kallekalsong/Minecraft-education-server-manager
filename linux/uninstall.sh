#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run with sudo."; exit 1; }
echo "This removes the app/service but preserves world data in /var/lib/blockpilot."
read -r -p "Continue? [y/N] " answer
[[ "$answer" == y || "$answer" == Y ]] || exit 0
systemctl disable --now blockpilot 2>/dev/null || true
rm -f /etc/systemd/system/blockpilot.service
systemctl daemon-reload
rm -rf /opt/blockpilot
echo "App removed. World data preserved."
