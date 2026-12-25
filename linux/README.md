# BlockPilot Linux — Education host preview

Hosted Ubuntu control panel for multiple Minecraft Education-compatible worlds using Paper + EduGeyser Standalone + Floodgate.

## Install

1. Copy the linux directory to Ubuntu Server (or clone the repository).
2. Install a Java runtime compatible with the Paper and EduGeyser builds. Your existing setup used Java 25 with Paper 26.3-277.
3. Run:
   ```bash
   cd linux
   sudo bash install.sh
   ```
4. Open `http://127.0.0.1:8765` on the Ubuntu host. On first visit, enter the installer setup token printed by the installer and create an administrator password (minimum 12 characters); this prevents another LAN user from claiming an unconfigured host. There is no default panel password. The installer also prints a separate API token for trusted automation clients. New installations bind to localhost only. To enable LAN/Tailscale access deliberately, edit `/var/lib/blockpilot/config.json`, set `"listen_host": "0.0.0.0"`, and restart with `sudo systemctl restart blockpilot`. Restrict access with your firewall to trusted devices; never port-forward the panel.

The installer creates an unprivileged blockpilot service account, Python virtual environment and systemd service. Persistent data lives in /var/lib/blockpilot. It does not modify existing Docker services or firewall rules.

## Configure Education support

In Settings, upload these files from your known-working setup:

- Paper server JAR, renamed to paper.jar.
- EduGeyser-Standalone.jar.
- key.pem from the Floodgate plugin's key folder.
- config.yml from the working EduGeyser Standalone folder.

The manager copies the key into both the Paper Floodgate plugin key path and EduGeyser's folder. It updates EduGeyser's java.address/java.port, bedrock.address/bedrock.port, auth-type and floodgate-key-file for each world. Install the matching Floodgate plugin JAR into each world's Plugins section before starting it.

Each world uses its own Paper port bound to 127.0.0.1 and a separate Bedrock port bound on the network. The Paper backend uses online-mode=false because Floodgate performs authentication through the local EduGeyser bridge; do not expose the Paper port. Allow the chosen Bedrock port through your firewall for both UDP and TCP if your EduGeyser build requires both.

## World management

Create worlds with separate Java and Bedrock ports, game mode, difficulty and seed. Accept the Minecraft EULA explicitly per world. Start Paper; when it is ready, BlockPilot launches EduGeyser automatically if all bridge assets are uploaded. You can also start the bridge separately from the world card. Stop sends a graceful Paper stop and signals EduGeyser to exit.

World data is stored in /var/lib/blockpilot/worlds. Paper JAR, EduGeyser JAR, config and key are stored in /var/lib/blockpilot/jars. Back up this directory.

## Instance settings

Open a world's control dialog and choose **Settings** to edit the server name, Java/Bedrock ports, game mode, difficulty, seed, player limit, Java minimum/maximum RAM, view/simulation distance, PvP, flight, mob spawning and command blocks. Host RAM is displayed, defaults are chosen from available physical memory, and BlockPilot prevents managed Java heap allocations from exceeding 90% of host RAM. Save is allowed only while Paper and EduGeyser are stopped; changes apply on the next start. BlockPilot validates ports against other managed worlds and preserves unknown `server.properties` keys. Paper stays bound to localhost and `online-mode=false` for the local Floodgate bridge.

## Player management

Open a world's control dialog and choose **Players** to view the roster derived from Paper join/leave events and the `list` command. The manager supports exact Paper usernames, including Floodgate's `+` prefix, and sends a fixed set of validated actions: kick, ban/pardon, whitelist, OP/de-OP, heal, feed, game mode and private message. Kill and clear-inventory actions require an extra confirmation. BlockPilot reports that a command was sent; the Paper console remains the source of truth for whether the server accepted it.

This preview does not yet expose UUID, health, hunger, ping, location or world details. The current roster/history is in memory and is cleared if BlockPilot restarts.

## Plugin management

Open a world's control dialog and choose **Install plugin** or **Manage plugins**. Uploads are limited to 100 MB, must be valid JAR/ZIP archives with a Paper `plugin.yml` or `paper-plugin.yml` descriptor containing `name`, `main` and `version`, and cannot overwrite an existing file. Plugins can be removed only while Paper and EduGeyser are stopped. BlockPilot does not verify the publisher or prove version compatibility; plugin code runs with the Minecraft server process's permissions. Only upload JARs from sources you trust.

## Backups and restore

Open **Backups & restore** in the web panel, choose a world and create a snapshot. For consistency, the current implementation requires both Paper and EduGeyser to be stopped; it does not copy a world while files are changing. Backups are stored under `/var/lib/blockpilot/backups/<world-id>` and can be downloaded or deleted from the panel.

Restore requires explicit confirmation. BlockPilot validates archive paths and rejects symlinks, private keys and manager metadata in the archive. It preserves the installed Floodgate keys, EULA marker and instance metadata, creates a safety backup, then replaces the instance directory. Keep an additional off-host backup for disaster recovery. Scheduled backups and retention policies are not implemented yet.

## Service commands

```bash
sudo systemctl status blockpilot
sudo journalctl -u blockpilot -f
sudo systemctl restart blockpilot
```

## Security and preview status

- New installations bind the panel to localhost. Remote access requires an explicit `listen_host` change.
- The panel uses a password hash, 12-hour signed sessions, HttpOnly/SameSite cookies, CSRF checks and a basic login rate limit. Configure `secure_cookies: true` in `config.json` when the panel is served exclusively over HTTPS.
- The installer API token remains a separate administrator-level bearer credential for API compatibility. Keep it secret; do not share it with ordinary panel users.
- Keep the access token secret. If remote access is enabled, use trusted LAN/Tailscale only. Never port-forward port 8765.
- The panel runs as an unprivileged account and can write only to its data directory.
- Paper binds to loopback; Bedrock clients connect through EduGeyser.
- Java heap is currently fixed at 1G–2G per world.
- This is an early preview. Test with a disposable world and your exact EduGeyser/Floodgate builds before moving important saves. Automatic downloads, scheduled backups, player roster UI, resource quotas and multi-version runtime selection are not included yet.
- The app's CI checks syntax and API behavior; they do not prove compatibility with every EduGeyser build or Minecraft Education client.
