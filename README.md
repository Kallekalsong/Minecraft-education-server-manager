# Minecraft Education Server Manager

A Windows companion app and web dashboard for managing your Paper + EduGeyser server.

## Features
- Start and gracefully stop Paper and EduGeyser.
- Live process status and console output.
- Player list refresh via the Paper `list` command.
- Whitelist, unwhitelist, ban, pardon, op and deop actions.
- Upload `.jar` plugins directly into the server `plugins` folder.
- One-click title/actionbar prank presets.
- Check GitHub Releases for newer app versions and download verified release assets.
- GitHub Pages dashboard and Windows `.exe` build via GitHub Actions.

## Safety
The companion API binds to `127.0.0.1` only and requires a locally generated access token. It is not a public remote server-control API. Keep the token private. Only upload plugins from sources you trust. Stop Paper before replacing plugin jars.

## Quick start
1. Download `MinecraftServerManager.exe` from the latest GitHub Release.
2. Run it on the Windows PC that hosts the server.
3. The defaults target `C:\\EduMinecraft` and your Temurin JDK 25 install. If your paths differ, edit `config.json` beside the EXE.
4. Open the dashboard shown by the app.
5. Use Start to launch Paper, then EduGeyser.

The app manages processes it starts itself. If Paper or EduGeyser is already running in a separate console, stop that instance normally first; the app cannot safely take ownership of an unrelated process.

## Build locally
```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python app.py
```

## GitHub Pages
In repository Settings → Pages, set the source to **GitHub Actions**. The Pages workflow publishes the dashboard from `docs/`.

## Releases
Every push to `main` runs the Windows PyInstaller build and publishes a versioned GitHub Release with the EXE and SHA-256 checksum. The app checks the latest release and verifies the checksum before saving an update.