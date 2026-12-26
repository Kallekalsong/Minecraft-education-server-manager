"""BlockPilot Windows desktop edition.

Runs the existing local companion API on loopback and displays the shared
BlockPilot dashboard in a native WebView window. The hosted edition remains
available by running app.py directly.
"""
from __future__ import annotations

import threading
import time
import urllib.request

import webview
from werkzeug.serving import make_server

import app as manager


def shutdown_managed_servers() -> None:
    # Closing the desktop window should save and stop servers it launched.
    for which in ("geyser", "paper"):
        process = manager.processes.get(which)
        if not process or process.poll() is not None:
            continue
        command = "geyser shutdown\\n" if which == "geyser" else "stop\\n"
        try:
            process.stdin.write(command)
            process.stdin.flush()
        except Exception as exc:
            manager.addlog(which, f"Could not send graceful shutdown: {exc}")
    for which, process in manager.processes.items():
        if process and process.poll() is None:
            try:
                process.wait(timeout=60)
            except Exception:
                manager.addlog(which, "Shutdown is taking longer than 60 seconds; BlockPilot will not force-kill the server.")


def main() -> None:
    manager.app.config["DESKTOP_MODE"] = True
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
