# Development

## Requirements

- Python 3.12
- Node.js 22 for dashboard syntax checks
- Linux edition dependencies: `pip install -r linux/requirements.txt`
- Windows edition dependencies: `pip install -r requirements.txt`

## Run Linux edition locally

```bash
python -m venv .venv
. .venv/bin/activate
pip install -r linux/requirements.txt
BLOCKPILOT_HOME="$PWD/.blockpilot-dev" BLOCKPILOT_PORT=8765 python linux/app.py
```

Open `http://127.0.0.1:8765`. The development data directory is disposable; do not point it at a live server directory.

## Checks

```bash
python -m py_compile app.py linux/app.py
python -m unittest discover -s tests -v
python -m unittest discover -s linux/tests -v
node --check docs/app.js
node --check linux/web/app.js
bash -n linux/install.sh linux/uninstall.sh linux/bootstrap.sh
```

## Windows executable

The Windows release workflow installs the pinned root requirements, runs the root API tests and builds `MinecraftServerManager.exe` with PyInstaller. Build on Windows for a genuine Windows artifact.

## Linux service installation

`sudo bash linux/install.sh` installs to `/opt/blockpilot`, stores persistent data in `/var/lib/blockpilot`, creates the `blockpilot` system user and enables `blockpilot.service`.

Do not run the installer against a production host without explicit authorization. Back up `/var/lib/blockpilot` before upgrades or manual changes.

## Contribution rules

- Preserve existing APIs unless a migration is documented.
- Add a regression test for every bug fix.
- Do not use real Minecraft worlds or credentials in tests.
- Do not put Floodgate keys, tokens or passwords in logs, exports or fixtures.
- Report automated tests separately from live Minecraft integration tests and visual browser inspection.
