#!/usr/bin/env bash
set -euo pipefail
[[ $EUID -eq 0 ]] || { echo "Run: curl -fsSL https://raw.githubusercontent.com/Kallekalsong/Minecraft-education-server-manager/main/linux/bootstrap.sh | sudo bash"; exit 1; }
command -v curl >/dev/null || { apt-get update; apt-get install -y curl; }
command -v tar >/dev/null || { apt-get update; apt-get install -y tar; }
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
curl -fsSL "https://github.com/Kallekalsong/Minecraft-education-server-manager/archive/refs/heads/main.tar.gz" -o "$TMP/source.tar.gz"
tar -xzf "$TMP/source.tar.gz" -C "$TMP"
bash "$TMP/Minecraft-education-server-manager-main/linux/install.sh"
