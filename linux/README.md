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
4. Open http://UBUNTU-IP:8765 and create your administrator username and password on the first visit. Use a trusted LAN or Tailscale connection only.

The installer creates an unprivileged blockpilot service account, Python virtual environment and systemd service. Persistent data lives in /var/lib/blockpilot. The administrator hash is stored in auth.json and the persistent Flask session key in session.key; neither is part of the repository. Existing world and JAR data is preserved when upgrading. It does not modify existing Docker services or firewall rules.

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

## Service commands

```bash
sudo systemctl status blockpilot
sudo journalctl -u blockpilot -f
sudo systemctl restart blockpilot
```

## Security and preview status

- The first visit creates the one administrator account. Use a unique password of at least 12 characters.
- Passwords are stored as Werkzeug password hashes; sessions use a persistent server-side secret key, HttpOnly cookies, SameSite=Strict and a 12-hour lifetime.
- Sign-in attempts are rate-limited per source IP. State-changing API requests require a session CSRF token.
- Keep access to the panel on a trusted LAN/Tailscale network. Never port-forward port 8765. Enable HTTPS and set BLOCKPILOT_COOKIE_SECURE=1 when serving it behind a correctly configured TLS reverse proxy.
- The panel runs as an unprivileged account and can write only to its data directory.
- Paper binds to loopback; Bedrock clients connect through EduGeyser.
- Java heap is currently fixed at 1G–2G per world.
- This is an early preview. Test with a disposable world and your exact EduGeyser/Floodgate builds before moving important saves. Automatic downloads, scheduled backups, player roster UI, resource quotas and multi-version runtime selection are not included yet.
- The app's CI checks syntax and API behavior; they do not prove compatibility with every EduGeyser build or Minecraft Education client.
