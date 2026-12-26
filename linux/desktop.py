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
from flask import jsonify, send_file
from werkzeug.serving import make_server

import app as manager


@manager.app.get("/api/desktop/setup-code")
def desktop_setup_code():
    if request_remote_is_local():
        if manager.account() is not None:
            return jsonify(error="Administrator account already exists."), 404
        try:
            return jsonify(setup_code=manager.SETUPFILE.read_text(encoding="utf-8").strip())
        except OSError:
            return jsonify(error="First-run setup code is unavailable."), 404
    return jsonify(error="Local desktop access only."), 403


@manager.app.get("/desktop")
def desktop_home():
    page = Path(__file__).parent / "desktop-home.html"
    if not page.is_file():
        page = Path(__file__).resolve().parents[1] / "desktop" / "home.html"
    return send_file(page)


def request_remote_is_local() -> bool:
    from flask import request
    return request.remote_addr in ("127.0.0.1", "::1")


def main() -> None:
    server = make_server("127.0.0.1", 0, manager.app, threaded=True)
    port = server.server_port
    thread = threading.Thread(target=server.serve_forever, name="BlockPilotAPI", daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{port}/desktop"

    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with urllib.request.urlopen(url + "api/health", timeout=0.5) as response:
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
        server.shutdown()
        thread.join(timeout=3)


if __name__ == "__main__":
    main()
