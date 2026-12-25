# Changelog

## Unreleased — Linux hardening

- Prevented world ZIP exports from including `key.pem` files, including Floodgate/EduGeyser authentication keys.
- Added a regression test asserting world data remains exportable while private keys are omitted.
- New Linux installations now bind the web panel to localhost; enabling LAN/Tailscale access requires an explicit config change.
- The Linux service now attempts graceful EduGeyser and Paper shutdown when it receives SIGTERM/SIGINT or exits normally.
- Linux instance metadata now persists process IDs and kernel start times. After an unexpected BlockPilot restart, surviving processes are recovered only after PID, start-time and command-line identity checks. Recovered processes can be observed and stopped safely; interactive stdin cannot be reattached.
- Added a Linux backup manager with offline instance snapshots, private-key exclusion, archive downloads, confirmed deletion and guarded restore. Restores validate archive paths and symlinks, preserve installed Floodgate keys and manager metadata, and create a safety snapshot before replacing instance files.
- Added first-run administrator password setup (claimed using the installer token), Werkzeug password hashing, 12-hour signed sessions, HttpOnly/SameSite cookies, CSRF checks, basic login throttling, logout and password change. The existing API token remains available as a separate bearer credential.
- Hardened Linux plugin uploads: enforce a 100 MB limit, validate JAR ZIP structure and Paper plugin descriptors, reject unsafe filenames and overwrites, and add per-world plugin inventory plus confirmed removal. The panel warns that plugins execute with server permissions.
- Added a basic per-instance player roster from Paper join/leave/list output, Floodgate `+` name support, and validated player actions for kick/ban/pardon, whitelist, OP, heal/feed, game mode and private messages. Kill and inventory-clear actions require explicit confirmation; commands are never accepted as arbitrary player-supplied strings.
- Added a per-instance settings editor for ports, game mode, difficulty, seed, player limits, view/simulation distance, PvP, flight, mob spawning and command blocks. It validates values, prevents managed port collisions, requires the instance to be stopped and preserves unknown server.properties entries.
- Added per-instance Java minimum/maximum heap settings, host RAM display, host-aware defaults and a 90% aggregate memory allocation guard before starting Paper.
- Added architecture, development and roadmap documentation to describe the actual current implementation and remaining work.

## Existing preview

- Linux-hosted Paper + EduGeyser world manager.
- Per-world directories, ports, game mode, difficulty, seed and explicit EULA acceptance.
- Paper/EduGeyser asset uploads, Floodgate key provisioning and generated per-world bridge configuration.
- Plugin JAR upload, console commands, recent logs and world ZIP download.
- Token-authenticated Flask API and systemd installation.
