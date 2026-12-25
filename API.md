# BlockPilot Linux API (preview)

Base URL: `http://<host>:8765`

This documents the current Linux preview API. It is not yet the versioned shared desktop/host API; a stable `/api/v1` contract remains on the roadmap.

## Authentication

- `GET /api/auth/status` is public and reports whether first-run setup is required and whether the current browser session is authenticated.
- `POST /api/auth/setup` claims an unconfigured host. It requires the installer token in `X-BlockPilot-Token` and JSON `{"password":"..." }` (12–256 characters).
- `POST /api/auth/login` accepts JSON `{"password":"..." }`.
- `POST /api/auth/logout` ends the current session.
- `POST /api/auth/password` accepts `current_password` and `new_password`.
- Password sessions last 12 hours. Cookie-authenticated state-changing requests require the `X-CSRF-Token` returned by setup/login/status.
- The installer token remains an administrator-level bearer credential for trusted API clients. Send it as `X-BlockPilot-Token`; keep it secret.

## World instances

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/worlds` | List instances and shared asset state |
| POST | `/api/worlds` | Create an instance |
| POST | `/api/worlds/{id}/eula` | Record explicit EULA acceptance |
| GET | `/api/worlds/{id}/settings` | Read editable instance settings |
| PUT | `/api/worlds/{id}/settings` | Validate and save settings while stopped; unknown server.properties keys are preserved |
| POST | `/api/worlds/{id}/start` | Start Paper |
| POST | `/api/worlds/{id}/stop` | Stop EduGeyser and Paper |
| POST | `/api/worlds/{id}/bridge/start` | Start EduGeyser after Paper is ready |
| POST | `/api/worlds/{id}/command` | Send one Paper console command |
| GET | `/api/worlds/{id}/logs` | Read recent Paper/EduGeyser log lines |
| GET | `/api/worlds/{id}/players` | List players seen in Paper join/leave/list log events |
| POST | `/api/worlds/{id}/players/refresh` | Ask Paper to refresh its player list |
| POST | `/api/worlds/{id}/players/action` | Send a validated moderation/player action; destructive actions require explicit confirmation |
| GET | `/api/worlds/{id}/plugins` | List installed plugin JARs |
| POST | `/api/worlds/{id}/plugins` | Upload a validated Paper plugin JAR (max 100 MB) while stopped |
| DELETE | `/api/worlds/{id}/plugins/{filename}` | Remove a plugin while stopped; JSON confirmation must equal the filename |
| GET | `/api/worlds/{id}/download` | Download a world/instance ZIP without private keys |
| DELETE | `/api/worlds/{id}` | Delete a stopped instance; JSON confirmation must equal its ID |

World creation JSON fields currently supported: `name`, `port`, `bedrock_port`, `gamemode`, `difficulty`, `seed`, `memory_min_mb` and `memory_max_mb`. Defaults are selected from host RAM; allocations are validated against a 90% host-memory ceiling.

## Shared assets

`POST /api/assets/{kind}` accepts multipart field `file`. Kinds are `paper`, `edugeyser`, `key`, and `config`. Replacing shared assets is blocked while any world is running.

## Backups

| Method | Route | Purpose |
|---|---|---|
| GET | `/api/worlds/{id}/backups` | List backups |
| POST | `/api/worlds/{id}/backups` | Create a consistent offline backup; instance must be stopped |
| GET | `/api/worlds/{id}/backups/{backup_id}/download` | Download an archive |
| POST | `/api/worlds/{id}/backups/{backup_id}/restore` | Restore; JSON confirmation must be `restore:{backup_id}` |
| DELETE | `/api/worlds/{id}/backups/{backup_id}` | Delete; JSON confirmation must equal the backup ID |

Restore automatically creates a safety backup before swapping instance files. Archives cannot contain symlinks, path traversal entries, manager metadata or `key.pem`.

## Responses and limitations

Successful JSON actions generally return `{"ok":true,...}`. Errors return `{"error":"..." }` with an appropriate HTTP status. The API currently uses a single administrator role and a token/session middleware; per-user roles, audit events, WebSockets and API v1 are not implemented. Recovered processes after an unexpected service restart can be stopped safely, but their previous stdin/stdout pipes cannot be reattached.
