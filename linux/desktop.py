#!/usr/bin/env python3
"""BlockPilot Linux desktop edition.

Runs a private, loopback-only BlockPilot instance using per-user data and
opens the same Linux UI in a native WebView window. The hosted system service
continues to run independently for headless and remote access.
"""
from __future__ import annotations

import os
import threading
import time
import urllib.request
from pathlib import Path

# Keep desktop data separate from the system-wide hosted service.
data_home = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
os.environ.setdefault("BLOCKPILOT_HOME", str(data_home / "blockpilot"))
os.environ.setdefault("BLOCKPILOT_PORT", "8765")

import webview
from werkzeug.serving import make_server

import app as manager


def shutdown_managed_servers() -> None:
    # Stop bridges first, then ask each game server to save and exit.
    for slug, process in list(manager.BRIDGE.items()):
        if process and process.poll() is None:
            try:
                process.send_signal(manager.signal.SIGINT)
                process.wait(timeout=10)
            except Exception:
                try:
                    process.terminate()
                except Exception:
                    pass
    for slug, process in list(manager.PAPER.items()):
        if process and process.poll() is None:
            try:
                process.stdin.write("stop\\n")
                process.stdin.flush()
                process.wait(timeout=60)
            except Exception:
                manager.addlog(slug, "Shutdown is taking longer than 60 seconds; BlockPilot will not force-kill the server.")


def main() -> None:
    server = make_server("127.0.0.1", 0, manager.app, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, name="BlockPilotAPI", daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/desktop"
    health_url = f"http://127.0.0.1:{port}/api/health"

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(health_url, timeout=0.5) as response:
                if response.status == 200:
                    break
        except Exception:
            time.sleep(0.1)
    else:
        server.shutdown()
        raise RuntimeError("BlockPilot local service did not become ready.")

    try:
        webview.create_window(
            "BlockPilot — Minecraft Server Manager",
            url,
            width=1440,
            height=920,
            min_size=(960, 640),
            text_select=True,
        )
        webview.start(debug=False)
    finally:
        shutdown_managed_servers()
        server.shutdown()
        thread.join(timeout=3)


if __name__ == "__main__":
    main()
