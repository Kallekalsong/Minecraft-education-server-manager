# BlockPilot Linux — Education host preview

Hosted Ubuntu control panel for Paper worlds and imported Forge worlds. Paper Education support currently uses EduGeyser Standalone + Floodgate; Forge lifecycle support is separate.

## Install

1. Copy the linux directory to Ubuntu Server (or clone the repository).
2. Install a Java runtime compatible with the Paper and EduGeyser builds. Your existing setup used Java 25 with Paper 26.3-277.
3. Run:
   ```bash
   cd linux
   sudo bash install.sh
   ```
4. The installer prints a one-time administrator setup code. Keep it private; it is required to claim the first administrator account.
5. Open http://UBUNTU-IP:8765, enter that setup code, and create your administrator username and password. Use a trusted LAN or Tailscale connection only.

The installer creates an unprivileged blockpilot service account, Python virtual environment and systemd service. Persistent data lives in /var/lib/blockpilot. The administrator hash is stored in auth.json and the persistent Flask session key in session.key; neither is part of the repository. Existing world and JAR data is preserved when upgrading. It does not modify existing Docker services or firewall rules.

## Standalone desktop edition

The desktop edition opens the same Linux control panel in its own application window. It is separate from the hosted system service and stores its own worlds, JARs and login under `~/.local/share/blockpilot` (or `$XDG_DATA_HOME/blockpilot`). It does not need a browser and does not replace the headless service.

From the repository checkout, run as your normal desktop user:

```bash
bash linux/install-desktop.sh
```

The installer adds the GTK/WebKit system libraries if needed, creates a private Python environment, and adds **BlockPilot** to the desktop applications menu. It may ask for your Ubuntu password to install system libraries. Launch it from the applications menu or run `~/.local/bin/blockpilot-desktop`.

The hosted and desktop editions are intentionally independent: hosted worlds remain in `/var/lib/blockpilot`; desktop worlds are in `~/.local/share/blockpilot`.

## Updating an existing installation

From the normal user account, run the updater from the clean Git checkout:

```bash
cd ~/blockpilot-source
bash linux/update.sh
```

The updater fast-forwards the `main` branch, refuses to overwrite local checkout changes, and stops if a Minecraft/Education Java process is still running. It creates a timestamped backup of the installed application, runs the installer, checks the local HTTP health endpoint, and attempts to restore the previous application files if installation or health verification fails. It keeps the five newest application backups. Persistent world data, mods, saves, uploaded JARs, and account/session files under `/var/lib/blockpilot` are not part of the application replacement.

Run it as your normal user, **not** with sudo; it requests sudo only for privileged installation steps. Keep the Git checkout at `~/blockpilot-source` and do not leave uncommitted changes in it.

## Forge worlds (including Minecraft Earth)

Imported Forge worlds are detected from `blockpilot.json` (`type: forge`) or a local `run.sh`. The manager starts the world's own `run.sh --nogui`, uses Java 17 when `/usr/lib/jvm/java-17-openjdk-amd64/bin/java` exists, captures the server console, sends commands, and performs a graceful `stop`. It does not replace the Forge JARs, mods, dimensions, or save files. Keep the Forge world under `/var/lib/blockpilot/worlds/<world-id>`. Back it up before making changes.

**Education connectivity for Forge is not yet integrated in this Linux dashboard.** The Standalone EduGeyser + EduFloodgate flow below is for Paper worlds only. ViaProxy + EduGeyser-ViaProxy is the documented route for older Java servers, but current EduFloodgate documentation lists modded builds for Fabric and NeoForge, not Forge. Therefore a working Forge 1.20.1 authentication path is not yet confirmed; do not install Paper bridge files into the Forge world or assume Education login works until a compatible Forge-side authentication method is verified.

## Install Paper automatically

Open Settings → Install Paper automatically, choose a Minecraft version and install the latest stable Paper build. BlockPilot downloads it from PaperMC’s Fill v3 API, verifies the published SHA-256 checksum, and keeps a timestamped backup of an existing `paper.jar` before replacing it. All worlds must be stopped before replacing the shared Paper runtime. Manual JAR upload remains available as a fallback.

## Configure Education support (Paper only)

In Settings, upload these files from your known-working setup:

- Paper server JAR, renamed to paper.jar.
- EduGeyser-Standalone.jar.
- key.pem from the Floodgate plugin's key folder.
- config.yml from the working EduGeyser Standalone folder.

The manager copies the key into both the Paper Floodgate plugin key path and EduGeyser's folder. It updates EduGeyser's java.address/java.port, bedrock.address/bedrock.port, auth-type and floodgate-key-file for each world. Install the matching Floodgate plugin JAR into each world's Plugins section before starting it.

Each world uses its own Paper port bound to 127.0.0.1 and a separate Bedrock port bound on the network. The Paper backend uses online-mode=false because Floodgate performs authentication through the local EduGeyser bridge; do not expose the Paper port. Allow the chosen Bedrock port through your firewall for both UDP and TCP if your EduGeyser build requires both.

## Bedrock add-on imports (Paper + EduGeyser)

Open a Paper world's Manage panel and choose **Import Bedrock add-on** to upload a `.mcaddon` or `.mcpack`. BlockPilot reads the pack manifests and copies Bedrock resource packs into that world's `edugeyser/packs` directory; restart the Education bridge before reconnecting so EduGeyser sends the packs to clients.

Important: this imports only the visual/resource-pack part. Paper is a Java server and EduGeyser forwards Bedrock resource packs; neither executes Bedrock behavior packs. Behavior packs are reported as unsupported and are not installed. Therefore this importer alone does **not** make a Bedrock helicopter, vehicle, or other behavior-driven add-on functional on the Paper server. A Java-side implementation or a compatible Bedrock server is still required for those gameplay mechanics. Forge worlds are intentionally excluded.

## World management

Create worlds with separate Java and Bedrock ports, game mode, difficulty and seed. Accept the Minecraft EULA explicitly per world. Start Paper; when it is ready, BlockPilot launches EduGeyser automatically if all bridge assets are uploaded. Forge worlds use their own run.sh and do not launch the Paper bridge. You can also start the bridge separately from the world card. Stop sends a graceful Paper stop and signals EduGeyser to exit.

World data is stored in /var/lib/blockpilot/worlds. Paper JAR, EduGeyser JAR, config and key are stored in /var/lib/blockpilot/jars. Back up this directory.

## Service commands

```bash
sudo systemctl status blockpilot
sudo journalctl -u blockpilot -f
sudo systemctl restart blockpilot
```


## Administrator account recovery

If you lose the administrator password, use the Ubuntu console. This resets only the login files; it does not delete worlds, plugins, JARs or backups:

```bash
sudo systemctl stop blockpilot
sudo rm -f /var/lib/blockpilot/auth.json /var/lib/blockpilot/setup.key /var/lib/blockpilot/session.key
sudo python3 -c 'import secrets; print(secrets.token_urlsafe(32))' | sudo tee /var/lib/blockpilot/setup.key >/dev/null
sudo chown blockpilot:blockpilot /var/lib/blockpilot/setup.key
sudo chmod 600 /var/lib/blockpilot/setup.key
sudo systemctl start blockpilot
sudo cat /var/lib/blockpilot/setup.key
```

Use the newly displayed code on the login screen to create a replacement administrator account. This also invalidates all existing sessions.

## Security and preview status

- The one-time setup code is generated by the installer, stored with mode 0600, and deleted after the first administrator account is created. Do not share it.
- Use a unique administrator password of at least 12 characters. Passwords are stored with Werkzeug scrypt hashes.
- Passwords are stored as Werkzeug password hashes; sessions use a persistent server-side secret key, HttpOnly cookies, SameSite=Strict and a 12-hour lifetime.
- Sign-in attempts are rate-limited to five attempts per source IP per 15 minutes (the limiter is in-memory and resets when the service restarts). State-changing API requests require a session CSRF token.
- Responses include browser security headers and a restrictive Content Security Policy. Cookies are HttpOnly and SameSite=Strict; sessions expire 12 hours after sign-in. Signing out rotates the server-side session version and invalidates every active session.
- Keep access to the panel on a trusted LAN/Tailscale network. Never port-forward port 8765. Enable HTTPS and set BLOCKPILOT_COOKIE_SECURE=1 when serving it behind a correctly configured TLS reverse proxy.
- The panel runs as an unprivileged account and can write only to its data directory.
- Paper binds to loopback; Bedrock clients connect through EduGeyser.
- Java heap is currently fixed at 1G–2G per world.
- This is an early preview. Test with a disposable world and your exact EduGeyser/Floodgate builds before moving important saves. Automatic downloads, scheduled backups, player roster UI, resource quotas and multi-version runtime selection are not included yet.
- The app's CI checks syntax and API behavior; they do not prove compatibility with every EduGeyser build or Minecraft Education client.
