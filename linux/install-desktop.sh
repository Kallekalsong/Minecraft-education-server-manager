#!/usr/bin/env bash
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
APP_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/blockpilot-desktop"
BIN_DIR="$HOME/.local/bin"
APPS_DIR="$HOME/.local/share/applications"

if ! command -v python3 >/dev/null || ! python3 -c 'import venv' 2>/dev/null; then
  echo "Python 3 and venv are required. Install python3, python3-venv and python3-pip first."
  exit 1
fi

if ! python3 -c 'import gi' 2>/dev/null || ! dpkg -s gir1.2-webkit2-4.1 >/dev/null 2>&1; then
  echo "Installing native WebView dependencies for Ubuntu..."
  sudo apt-get update
  sudo apt-get install -y python3-gi python3-gi-cairo gir1.2-gtk-3.0 gir1.2-webkit2-4.1
fi

mkdir -p "$APP_DIR" "$BIN_DIR" "$APPS_DIR"
cp "$HERE/app.py" "$APP_DIR/app.py"
cp "$HERE/desktop.py" "$APP_DIR/desktop.py"
cp "$HERE/../desktop/home.html" "$APP_DIR/desktop-home.html"
cp "$HERE/requirements.txt" "$APP_DIR/requirements.txt"
cp "$HERE/desktop-requirements.txt" "$APP_DIR/desktop-requirements.txt"
rm -rf "$APP_DIR/web"
cp -a "$HERE/web" "$APP_DIR/web"

python3 -m venv --system-site-packages "$APP_DIR/.venv"
"$APP_DIR/.venv/bin/python" -m pip install --upgrade pip
"$APP_DIR/.venv/bin/python" -m pip install -r "$APP_DIR/desktop-requirements.txt"

cat > "$BIN_DIR/blockpilot-desktop" <<EOF
#!/usr/bin/env bash
exec "$APP_DIR/.venv/bin/python" "$APP_DIR/desktop.py" "$@"
EOF
chmod 755 "$BIN_DIR/blockpilot-desktop"

cat > "$APPS_DIR/blockpilot.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=BlockPilot
Comment=Manage Minecraft servers in a standalone desktop window
Exec=$BIN_DIR/blockpilot-desktop
Terminal=false
Categories=Game;Utility;
StartupNotify=true
EOF

echo "BlockPilot desktop edition installed."
echo "Launch it from your applications menu or run: $BIN_DIR/blockpilot-desktop"
echo "Its local worlds and settings are stored under ${XDG_DATA_HOME:-$HOME/.local/share}/blockpilot."
