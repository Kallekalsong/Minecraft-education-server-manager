"""Standalone BlockPilot Windows desktop application.

The dashboard and its API run locally inside this application on loopback only.
No separately hosted BlockPilot server or remote client is required.
"""
from __future__ import annotations

import threading
import time
import urllib.request

import pystray
import webview
from PIL import Image, ImageDraw
from werkzeug.serving import make_server

import app as manager


class DesktopApp:
    def __init__(self) -> None:
        self.window = None
        self.icon = None
        self.server = None
        self.server_thread = None
        self.exit_requested = threading.Event()
        self.exit_lock = threading.Lock()
        self.exit_started = False

    @staticmethod
    def make_icon() -> Image.Image:
        image = Image.new("RGBA", (64, 64), (12, 14, 30, 255))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((3, 3, 61, 61), radius=15, fill=(91, 67, 190, 255))
        draw.rounded_rectangle((13, 14, 51, 50), radius=7, fill=(20, 25, 52, 255))
        draw.line((21, 25, 29, 33, 21, 41), fill=(205, 194, 255, 255), width=4)
        draw.line((34, 41, 44, 41), fill=(105, 204, 255, 255), width=4)
        return image

    def notify(self, message: str) -> None:
        try:
            if self.icon:
                self.icon.notify(message, "BlockPilot")
        except Exception:
            pass

    def open_window(self, icon=None, item=None) -> None:
        if not self.window:
            return
        try:
            self.window.show()
            self.window.restore()
            self.window.on_top = True
            self.window.on_top = False
        except Exception:
            pass

    def start_paper(self, icon=None, item=None) -> None:
        ok, message = manager.launch("paper")
        self.notify(message if ok else "Paper: " + message)

    def start_geyser(self, icon=None, item=None) -> None:
        ok, message = manager.launch("geyser")
        self.notify(message if ok else "EduGeyser: " + message)

    def stop_services(self, icon=None, item=None) -> None:
        threading.Thread(target=self._stop_services, name="BlockPilotStop", daemon=True).start()

    def _stop_services(self) -> None:
        requested = 0
        for which in ("geyser", "paper"):
            process = manager.processes.get(which)
            if process and process.poll() is None:
                command = "geyser shutdown\n" if which == "geyser" else "stop\n"
                try:
                    process.stdin.write(command)
                    process.stdin.flush()
                    requested += 1
                except Exception as exc:
                    manager.addlog(which, f"Could not send graceful shutdown: {exc}")
        deadline = time.monotonic() + 90
        while time.monotonic() < deadline:
            running = [
                p for p in manager.processes.values()
                if p and p.poll() is None
            ]
            if not running:
                self.notify("All BlockPilot-managed Minecraft services have stopped.")
                return
            time.sleep(0.5)
        self.notify("Shutdown is still in progress. BlockPilot did not force-kill your Minecraft server.")

    def request_exit(self, icon=None, item=None) -> None:
        with self.exit_lock:
            if self.exit_started:
                return
            self.exit_started = True
        threading.Thread(target=self._exit_worker, name="BlockPilotExit", daemon=True).start()

    def _exit_worker(self) -> None:
        self._stop_services()
        self.exit_requested.set()
        try:
            if self.window:
                self.window.destroy()
        except Exception:
            pass
        try:
            if self.icon:
                self.icon.stop()
        except Exception:
            pass

    def on_window_closing(self) -> bool:
        if self.exit_requested.is_set():
            return True
        try:
            self.window.hide()
            self.notify("BlockPilot is still running in the system tray.")
        except Exception:
            return True
        return False

    def run(self) -> None:
        manager.app.config["DESKTOP_MODE"] = True

        # Bind to loopback on an ephemeral port: this is an internal part of
        # the desktop app, not a separately hosted or LAN-accessible service.
        self.server = make_server("127.0.0.1", 0, manager.app, threaded=True)
        port = self.server.server_port
        self.server_thread = threading.Thread(
            target=self.server.serve_forever,
            name="BlockPilotLocalAPI",
            daemon=True,
        )
        self.server_thread.start()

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
            self.server.shutdown()
            raise RuntimeError("BlockPilot's built-in local engine did not become ready.")

        self.window = webview.create_window(
            "BlockPilot — Minecraft Server Manager",
            f"http://127.0.0.1:{port}/",
            width=1440,
            height=920,
            min_size=(960, 640),
            text_select=True,
        )
        self.window.events.closing += self.on_window_closing

        menu = pystray.Menu(
            pystray.MenuItem("Open BlockPilot", self.open_window, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Start Paper", self.start_paper),
            pystray.MenuItem("Start EduGeyser", self.start_geyser),
            pystray.MenuItem("Stop all Minecraft services", self.stop_services),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit BlockPilot", self.request_exit),
        )
        self.icon = pystray.Icon(
            "BlockPilot",
            self.make_icon(),
            "BlockPilot — Minecraft Server Manager",
            menu,
        )

        try:
            self.icon.run_detached()
            webview.start(debug=False)
        finally:
            self.exit_requested.set()
            try:
                if self.icon:
                    self.icon.stop()
            except Exception:
                pass
            # Do not terminate a Minecraft process forcibly. Ask it to save
            # and stop, then allow up to 90 seconds before closing the API.
            self._stop_services()
            if self.server:
                self.server.shutdown()
            if self.server_thread:
                self.server_thread.join(timeout=3)


def main() -> None:
    DesktopApp().run()


if __name__ == "__main__":
    main()
