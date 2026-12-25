# BlockPilot roadmap

This roadmap describes the gap between the current repository and the intended multi-host product. Items are not complete until implemented and tested.

## Milestone 1 — Protect the current Linux preview
- [x] Exclude Floodgate private keys from world ZIP exports.
- [x] Add a regression test for secret-free exports.
- [x] Graceful process shutdown when the service stops.
- [x] Persist process identity and recover surviving Linux Minecraft processes safely.
- [ ] Reconnect interactive console and persistent log streams after BlockPilot restarts.
- [x] Add offline backups, private-key exclusion, guarded restore and automatic safety snapshots.
- [ ] Add scheduled backup policies and retention management.
- [x] Validate plugin uploads as bounded Paper plugin JARs with descriptors and safe filenames.
- [ ] Validate config edits and world import paths.
- [x] Add service bind-address setup with local-only default for new installs.

## Milestone 2 — Complete single-host server management
- [x] Per-instance server.properties editor with validation and unknown-key preservation.
- [x] Per-instance plugin inventory, confirmed removal and no-overwrite uploads.
- [ ] Plugin replacement backups, enable/disable, load-error status and restart warnings.
- [x] Basic roster from Paper join/leave/list events and validated kick/ban/whitelist/operator/heal/feed/game-mode/private-message actions.
- [ ] Persistent player history, profiles, health/ping/location, richer actions and live event transport.
- [ ] Real-time chat and console events (WebSocket/SSE).
- [ ] World import/export and safe restore.
- [x] Per-instance Java heap allocation with host RAM validation and aggregate checks before start.
- [ ] Live CPU/RAM/disk/network telemetry and runtime resource quotas.
- [ ] Installer upgrade/uninstall validation.

## Milestone 3 — API and authentication foundation
- [ ] Versioned `/api/v1` contract and OpenAPI documentation.
- [x] Secure first-run administrator setup, password hashing and 12-hour sessions.
- [x] CSRF protection for cookie-authenticated state changes and basic login rate limiting.
- [ ] Persistent audit trail and role-based authorization.
- [ ] Authenticated WebSocket connections.
- [ ] Stable host and instance IDs with persistent storage.

## Milestone 4 — Multi-host and desktop
- [ ] Host agent protocol and host enrollment.
- [ ] Multiple host connections, status and resource telemetry.
- [ ] Desktop app packaging and connection persistence.
- [ ] Windows BlockPilot Server service.
- [ ] Shared API client and feature parity plan.

## Milestone 5 — Release confidence
- [ ] Backend, frontend and integration coverage for all major workflows.
- [ ] Browser-based visual inspection and interaction tests.
- [ ] Clean Ubuntu install and upgrade test.
- [ ] Windows installer and executable validation.
- [ ] Security review and troubleshooting documentation.
- [ ] Release artifacts and screenshots (publish only with explicit authorization).
