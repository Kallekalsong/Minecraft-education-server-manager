"""BlockPilot Windows desktop edition.

Runs the existing local companion API on loopback and displays the shared
BlockPilot dashboard in a native WebView window. The hosted edition remains
available by running app.py directly.
"""
from __future__ import annotations

import os
import threading
import time
import urllib.request

import webview
from flask import send_file
from werkzeug.serving import make_server

os.environ["BLOCKPILOT_DESKTOP"] = "1"

import app as manager


@manager.app.get("/desktop")
def desktop_home():
    return send_file(manager.RESOURCE_DIR / "desktop" / "home.html")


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
