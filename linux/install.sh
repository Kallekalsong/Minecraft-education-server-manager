#!/usr/bin/env bash
set -euo pipefail
APP=/opt/blockpilot; DATA=/var/lib/blockpilot
HERE="$(cd "$(dirname "$0")" && pwd)"
[[ $EUID -eq 0 ]] || { echo "Run: sudo bash install.sh"; exit 1; }
if ! command -v python3 >/dev/null || ! python3 -c 'import venv' 2>/dev/null; then apt-get update; apt-get install -y python3 python3-venv python3-pip; fi
command -v java >/dev/null || { echo "Install a Java runtime compatible with your Paper build, then rerun."; exit 1; }
id blockpilot >/dev/null 2>&1 || useradd --system --home "$DATA" --shell /usr/sbin/nologin blockpilot
install -d -o root -g root "$APP"; install -d -o blockpilot -g blockpilot "$DATA" "$DATA/worlds" "$DATA/jars"
if [[ "$HERE" != "$APP" ]]; then cp -a "$HERE/." "$APP/"; fi
python3 -m venv "$APP/.venv"; "$APP/.venv/bin/pip" install -r "$APP/requirements.txt"; chown -R root:root "$APP"
if [[ ! -f "$DATA/config.json" ]]; then TOKEN="$(python3 -c 'import secrets; print(secrets.token_urlsafe(32))')"; printf '{"token":"%s","listen_host":"127.0.0.1"}\n' "$TOKEN" > "$DATA/config.json"; fi
chmod 640 "$DATA/config.json"; chown root:blockpilot "$DATA/config.json"
cat > /etc/systemd/system/blockpilot.service <<EOF
[Unit]
Description=BlockPilot Minecraft Server Manager
After=network-online.target
Wants=network-online.target
[Service]
Type=simple
User=blockpilot
Group=blockpilot
WorkingDirectory=$APP
Environment=BLOCKPILOT_HOME=$DATA
Environment=BLOCKPILOT_PORT=8765
ExecStart=$APP/.venv/bin/python $APP/app.py
Restart=on-failure
RestartSec=3
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$DATA
UMask=0027
[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload; systemctl enable --now blockpilot
echo "BlockPilot installed. Local panel: http://127.0.0.1:8765"
echo "Remote/LAN access is disabled by default. To enable it, edit $DATA/config.json and set listen_host to 0.0.0.0, then run: sudo systemctl restart blockpilot"
echo "Access token:"; python3 -c 'import json; print(json.load(open("'"$DATA"'/config.json"))["token"])'
echo "Logs: sudo journalctl -u blockpilot -f"
echo "Restrict TCP 8765 to trusted LAN/Tailscale; never port-forward it."
