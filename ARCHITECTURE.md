# BlockPilot architecture

## Current repository shape

BlockPilot is currently a Python application with two distinct management surfaces:

- **Windows companion:** `app.py` (Flask API + process manager) serves the static dashboard in `docs/`. PyInstaller packages this as a Windows executable.
- **Ubuntu preview:** `linux/app.py` (Flask API + Paper/EduGeyser process manager) serves `linux/web/`. `linux/install.sh` installs it as a systemd service with persistent data under `/var/lib/blockpilot`.
- **Tests:** `tests/` covers the Windows API; `linux/tests/` covers the Linux API and lifecycle behavior.
- **CI:** `.github/workflows/build-release.yml` builds the Windows executable; `.github/workflows/linux.yml` checks the Linux service.

The two editions are not yet a shared client/server product. They have separate APIs, configuration formats, dashboards and process managers. Do not assume feature parity.

## Linux runtime

The Linux service stores shared server assets in `$BLOCKPILOT_HOME/jars` and per-world instance data in `$BLOCKPILOT_HOME/worlds/<id>`. Each world has its own metadata, EULA marker, Paper properties, plugin directory and generated EduGeyser configuration. Paper is intended to bind to loopback; Education clients connect through the Bedrock bridge.

Current implementation uses Flask routes and in-memory `PAPER`, `BRIDGE` and `LOGS` registries, while persisting each managed process PID and Linux kernel start-time in its instance metadata. On service restart, the Linux edition verifies PID, start-time and `/proc/<pid>/cmdline` before recovering a signal-only process handle. This avoids mistaking a reused PID for the Minecraft process. A recovered process can be observed and stopped with SIGINT, but its original stdin/stdout pipes cannot be reattached: interactive console commands and pre-restart in-memory log history are unavailable until that instance is stopped and started again. A future host-agent supervisor should use durable log files and a reconnectable command channel.

## Security boundaries

- Linux management routes require either an authenticated password session with CSRF protection for state-changing requests, or the legacy administrator API token.
- First-run setup stores a Werkzeug password hash; the panel uses signed 12-hour sessions with HttpOnly/SameSite cookies and a basic in-memory login rate limit.
- The Linux service runs as the dedicated `blockpilot` user under systemd.
- Per-world paths are resolved and validated through the world ID slug.
- Plugin JARs and server JARs are executable code and must be treated as untrusted.
- Floodgate `key.pem` is a private authentication secret. It must not be included in exported world archives.
- New Linux installations bind the panel to `127.0.0.1`; remote access requires an explicit `listen_host` change. Existing configs without this key retain the previous `0.0.0.0` behavior for compatibility.
- The current token-based API is a trusted-network preview, not a hardened public internet service. Do not port-forward it.

## Resource allocation

Each Linux instance stores `memory_min_mb` and `memory_max_mb`. Paper starts with those Java heap arguments. New defaults are chosen from host RAM, and starting or editing an instance checks that aggregate managed allocations remain below 90% of physical memory. Live CPU, disk, network telemetry and cgroup quotas are not implemented yet.

## Instance settings

The Linux settings API edits a fixed allowlist of Paper `server.properties` keys while preserving comments and unknown keys. It is only writable while Paper and EduGeyser are stopped. Java/Bedrock ports are checked against other managed instances; the Paper bind address and `online-mode=false` remain fixed for the local Floodgate bridge.

## Player tracking

The Linux preview derives a lightweight online roster from Paper join/leave log messages and the response to the `list` command. It accepts Paper's Floodgate `+` username prefix. Player history is currently in memory and resets when BlockPilot restarts; detailed health, ping, world, location and UUID data are not available through this log parser. Moderation endpoints map a fixed action allowlist to Paper commands after strict player-name and argument validation.

## Backups

Linux backups are stored under `$BLOCKPILOT_HOME/backups/<instance-id>`. The current backup API deliberately requires Paper and EduGeyser to be stopped, avoiding unsafe live copies. Restore stages and validates the archive, preserves the current `blockpilot.json`, EULA marker and installed `key.pem` files, creates a safety backup, then swaps the instance directory. Scheduled retention is not implemented yet.

## Intended direction

1. Harden the existing Linux service and protect user data.
2. Add durable instance/process lifecycle management, backups and configuration validation.
3. Establish a versioned API and authenticated host-agent protocol.
4. Consolidate reusable frontend/API client code where it does not destabilize existing editions.
5. Package a desktop client and separately installable Ubuntu and Windows host services.
6. Add end-to-end coverage against disposable server fixtures before claiming Minecraft compatibility.

## Design constraints

- Never merge separate instance directories or share mutable world state.
- Never expose host shell execution through the normal Minecraft console.
- Preserve unknown configuration keys when editing server configuration.
- Never claim Education compatibility without testing the exact server bridge, Floodgate build and Education client.
- Production deployment, release publication and changes to live server data require explicit user authorization.
