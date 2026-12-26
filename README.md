# BlockPilot — Minecraft Server Manager

BlockPilot is a cross-platform Minecraft server manager with **four editions**: hosted web dashboards and standalone desktop windows for both Windows and Linux. The editions share the same server-management goals while keeping each platform’s server runtime and data separate.

[**Download the latest Windows app**](https://github.com/Kallekalsong/Minecraft-education-server-manager/releases/latest) · [**Open the repository**](https://github.com/Kallekalsong/Minecraft-education-server-manager) · [**Report a bug**](https://github.com/Kallekalsong/Minecraft-education-server-manager/issues)

> **Status:** The project has automated regression tests and a Windows EXE build. The Windows companion and Linux dashboard now include a verified one-click Paper installer. Automated tests do not replace testing against your own live Minecraft server.

---

## ✨ Features

| Area | What you can do |
| --- | --- |
| **Server control** | Start Paper, start EduGeyser, start both in sequence, and request graceful shutdown. |
| **Live status** | See whether each server is managed by BlockPilot, offline, or already running elsewhere. |
| **Player management** | Refresh the online player list; whitelist, remove from whitelist, ban, pardon, OP, and de-OP players. |
| **Plugin installer** | Upload a .jar plugin by browsing or drag-and-drop, and open the server's plugins folder. |
| **Live console** | View recent Paper and EduGeyser output, clear the log view, and send Paper console commands. |
| **Prank launcher** | Send preset or custom Minecraft title/subtitle messages to everyone online. |
| **Updates** | Check GitHub Releases, download the latest EXE, and verify its SHA-256 checksum before accepting it. |
| **Web dashboard** | Use the included dashboard locally or publish its static files with GitHub Pages. |

## Editions\n\n| Platform | Hosted edition | Standalone desktop edition |\n| --- | --- | --- |\n| **Windows** | `MinecraftServerManager.exe` starts the local web service and opens the dashboard in your browser. | `BlockPilotDesktop.exe` opens the same dashboard inside its own application window. |\n| **Linux** | `linux/install.sh` installs the headless systemd web service for browser and remote access. | `linux/install-desktop.sh` installs a native application-menu launcher that opens the Linux dashboard in its own window. |\n\nThe Linux hosted service remains headless and can be controlled remotely over a trusted LAN or Tailscale connection. The Linux desktop edition uses a separate per-user data directory (`~/.local/share/blockpilot`) and does not replace or stop the hosted service (`/var/lib/blockpilot`). The Windows desktop edition also runs a loopback-only local service behind its application window; it does not expose a network listener.\n\n## 🖥️ Requirements

- Windows 10 or Windows 11 for either Windows executable.\n- Ubuntu desktop with GTK 3 and WebKitGTK 4.1 for the Linux desktop launcher.
- Java installed. The default configuration points to an Eclipse Temurin JDK 25 installation.
- A working Paper server JAR.
- EduGeyser Standalone, configured to use the matching Floodgate key.
- The server files and JARs must be accessible from the Windows account running BlockPilot.

BlockPilot is a **management dashboard**, not a Minecraft server distribution. The Windows companion can now download stable Paper builds directly from PaperMC and verify their SHA-256 checksum. EduGeyser, EduFloodgate and plugin installation still require their own compatible platform packages.

## 🚀 Quick start\n\nDownload the latest release and choose the edition that matches how you want to use BlockPilot. On Ubuntu, install the hosted service with `sudo bash linux/install.sh`; for a separate desktop app, run `bash linux/install-desktop.sh` from the repository’s `linux` folder. These are separate installations and do not overwrite each other.

### 1. Prepare your server

Make sure your Paper server and EduGeyser Standalone installation already work when started manually.

The default paths are:

| Setting | Default |
| --- | --- |
| Server folder | C:\EduMinecraft |
| Paper JAR | paper-26.3-277.jar |
| EduGeyser folder | C:\EduMinecraft\EduGeyser |
| EduGeyser JAR | EduGeyser-Standalone.jar |
| Java executable | C:\Program Files\Eclipse Adoptium\jdk-25.0.5.10002-hotspot\bin\java.exe |
| Paper TCP port | 25565 |
| EduGeyser port | 19132 (TCP and UDP) |

These are defaults, not automatic detection. If your installation differs, edit the configuration as described below.

### 2. Download and launch BlockPilot

1. Open the [latest release](https://github.com/Kallekalsong/Minecraft-education-server-manager/releases/latest).
2. Download **MinecraftServerManager.exe**.
3. Place it somewhere convenient on the server PC.
4. Run the EXE. Only run a copy obtained from this repository's Releases.
5. Your browser should open the local dashboard at **http://127.0.0.1:8765**.

The app creates a config.json beside the EXE on first launch. It also generates a private access token automatically.

### 3. Start your server

- Click **Start both servers** to start Paper first and wait for its TCP port to become available before starting EduGeyser.
- Or start either service separately using its own Start button.
- Use **Stop both safely** to request a graceful EduGeyser shutdown followed by a Paper shutdown. Paper's normal stop command allows the world to save.

**Important:** BlockPilot manages processes it starts itself. If a server is already running in a separate Command Prompt or PowerShell window, stop that instance there first. BlockPilot deliberately does not take ownership of or forcibly terminate unrelated server processes.

## ⚙️ Configuration

Close BlockPilot before manually editing config.json, then open the file located next to MinecraftServerManager.exe.

Example:

~~~json
{
  "server_dir": "C:\\EduMinecraft",
  "java": "C:\\Program Files\\Eclipse Adoptium\\jdk-25.0.5.10002-hotspot\\bin\\java.exe",
  "paper_jar": "paper-26.3-277.jar",
  "geyser_dir": "C:\\EduMinecraft\\EduGeyser",
  "geyser_jar": "EduGeyser-Standalone.jar",
  "token": "GENERATED-SECRET-ACCESS-TOKEN"
}
~~~

- Keep the JSON valid: use double quotes and escape Windows path separators as \\.
- Do not share your config.json or access token. Anyone with the token and access to the API can control the server.
- If you delete config.json, BlockPilot will generate a new one with default paths and a new token.

## 🎮 Player names and Floodgate

Use the exact player name Paper knows. Floodgate/EduGeyser players commonly have a **+ prefix**, for example:

~~~text
+Jonsson_L
+S_ll_A
~~~

If a player action fails, check the exact name in the Paper console and include the prefix where applicable. Player-management actions are sent to the Paper console, so Paper must have been started by BlockPilot.

## 🔌 Installing plugins

1. Stop Paper completely.
2. Open **Plugins** in the dashboard.
3. Drop a plugin .jar onto the upload area or click it to browse.
4. Restart Paper to load the plugin.

Uploads are limited to 100 MB, must use a .jar filename, and will not overwrite an existing file. **Only install plugins from sources you trust.** Check that each plugin supports your Paper/Minecraft version and Java runtime.

## 🌐 Dashboard and GitHub Pages

The dashboard's static files live in docs/. You can use the dashboard locally at http://127.0.0.1:8765, served by the Windows companion app.

To publish the static dashboard using GitHub Pages:

1. Open the repository's **Settings → Pages**.
2. Set the build and deployment source to **GitHub Actions**.
3. Run the Pages workflow manually or push a change to docs/.

The hosted page is only the dashboard interface. **It does not host your Minecraft server or expose the companion API to the internet.** The BlockPilot companion app must still be running on the Windows server PC, and your browser must be able to reach that PC's local API. The API intentionally binds to 127.0.0.1; it is not a public remote-control endpoint.

## 🔐 Security notes

- The companion API listens on **127.0.0.1:8765** only.
- API operations (apart from the local health/session bootstrap endpoints) require the generated X-Manager-Token.
- The local browser dashboard can retrieve the token from the local session endpoint. A hosted dashboard cannot retrieve it from a different machine automatically; configure a reachable API address and token only in a trusted, appropriately secured setup.
- Do not port-forward the companion API or expose it directly to the public internet.
- Treat the console command feature as server-operator access. Only use it with people you trust.
- Plugin JARs are executable code. Review their source and reputation before installing them.

## 🧰 Troubleshooting

| Problem | What to check |
| --- | --- |
| Dashboard says the companion is disconnected | Make sure BlockPilot is running and open http://127.0.0.1:8765 on the same PC. |
| Java executable not found | Correct the java path in config.json. |
| Paper or EduGeyser JAR not found | Check the configured folder and exact JAR filename. |
| Port 25565 or 19132 is already in use | A server may already be running in another console. Stop it there before starting it through BlockPilot. |
| Player actions fail | Start Paper through BlockPilot and check the exact player name, including a Floodgate + prefix. |
| Player list does not refresh | Confirm Paper is running under BlockPilot and try again after the server has finished starting. |
| Plugin upload is rejected | Stop Paper, choose a .jar file under 100 MB, and check that a file with the same name does not already exist. |
| Access denied / unauthorized | Reconnect using the local dashboard or enter the current token from config.json in the dashboard settings. |
| Update download is rejected | If checksum verification fails, do not use that downloaded file. Download the release again from GitHub. |

The app writes its diagnostic output to **manager.log** beside the EXE. Include relevant error messages from this file when reporting a bug, but remove tokens, passwords, and other secrets first.

## 🧑‍💻 Development

### Run from source

Python 3.12 is used by the GitHub Actions build.

~~~powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python app.py
~~~

Open **http://127.0.0.1:8765**.

### Run the checks

~~~powershell
python -m compileall -q app.py
python -m unittest discover -s tests -v
node --check docs/app.js
~~~

### Build the Windows executable

~~~powershell
pyinstaller --noconfirm --clean --onefile --windowed --name MinecraftServerManager --add-data "docs;docs" app.py
~~~

The executable is written to dist/MinecraftServerManager.exe.

## 📦 Releases and CI

Every push to main (and manual workflow dispatch) runs the Windows build workflow. It:

1. Installs the pinned Python dependencies.
2. Checks Python syntax.
3. Runs the API regression tests.
4. Checks the dashboard JavaScript syntax with Node.js.
5. Builds the Windows EXE.
6. Generates a SHA-256 checksum file.
7. Publishes a versioned GitHub Release and uploads the EXE as a workflow artifact.

The Pages workflow deploys the contents of docs/ when relevant files change or when manually dispatched.

## 🐛 Bugs and contributions

Found a bug or have an idea? [Open an issue](https://github.com/Kallekalsong/Minecraft-education-server-manager/issues/new).

Please include:
- What you expected to happen.
- What actually happened.
- Steps to reproduce the issue.
- Your BlockPilot version and Windows version.
- Relevant, redacted lines from manager.log or the server console.

Never attach your access token, passwords, private keys, or an unredacted config.json.

---

<p align="center">
  <strong>BLOCKPILOT</strong><br>
  Your world. Your rules. One control center.
</p>


## 🐧 BlockPilot Linux — Ubuntu Minecraft Education hosting

The `linux/` directory contains the new self-hosted Ubuntu edition. It provides a hosted local website for creating multiple worlds, starting/stopping Paper, viewing each server console, uploading plugins, downloading world folders, and configuring EduGeyser Standalone + Floodgate assets.

- [Linux edition setup and limitations](linux/README.md)
- Install on Ubuntu: `cd linux && sudo bash install.sh`
- Dashboard: `http://UBUNTU-IP:8765` (use the secret token printed by the installer)

**Status:** early preview. The Linux app can generate per-world EduGeyser configuration from an uploaded working config and launch the bridge after Paper becomes ready. It still needs runtime testing against the exact EduGeyser/Floodgate JARs and a real Minecraft Education client before it should be considered production-ready. Keep it on a trusted LAN/Tailscale network; never expose its management port publicly.
