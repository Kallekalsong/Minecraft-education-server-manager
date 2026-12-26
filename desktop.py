"""Native Windows BlockPilot application. No HTTP server, browser, or remote host."""
from __future__ import annotations

import json
import re
import shutil
import subprocess
import threading
import time
import webbrowser
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import pystray
from PIL import Image, ImageDraw

import app as manager


def shutdown_managed_servers(timeout: float = 90.0) -> bool:
    """Ask managed Minecraft processes to stop, then wait without force-killing."""
    active = []
    for which in ("geyser", "paper"):
        process = manager.processes.get(which)
        if process and process.poll() is None:
            try:
                process.stdin.write("geyser shutdown\\n" if which == "geyser" else "stop\\n")
                process.stdin.flush()
                active.append(process)
            except Exception as exc:
                manager.addlog(which, f"Could not send graceful shutdown: {exc}")

    deadline = time.monotonic() + max(0.0, timeout)
    stopped = True
    for process in active:
        try:
            process.wait(timeout=max(0.0, deadline - time.monotonic()))
        except subprocess.TimeoutExpired:
            stopped = False
        except Exception:
            stopped = False
    return stopped and not any(
        process and process.poll() is None
        for process in manager.processes.values()
    )


class DesktopApp:
    """Native Tkinter UI that calls the local manager directly."""

    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("BlockPilot — Minecraft Server Manager")
        self.root.geometry("1120x760")
        self.root.minsize(900, 620)
        self.root.configure(bg="#0b1020")
        self.root.protocol("WM_DELETE_WINDOW", self.hide_to_tray)
        self.icon = None
        self.exiting = False
        self._build_ui()
        self._start_tray()
        self.refresh()
        self.root.after(900, self.poll)

    @staticmethod
    def make_icon() -> Image.Image:
        image = Image.new("RGBA", (64, 64), (12, 14, 30, 255))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((3, 3, 61, 61), radius=15, fill=(91, 67, 190, 255))
        draw.rounded_rectangle((13, 14, 51, 50), radius=7, fill=(20, 25, 52, 255))
        draw.line((21, 25, 29, 33, 21, 41), fill=(205, 194, 255, 255), width=4)
        draw.line((34, 41, 44, 41), fill=(105, 204, 255, 255), width=4)
        return image

    def _start_tray(self) -> None:
        menu = pystray.Menu(
            pystray.MenuItem("Open BlockPilot", self._tray_open, default=True),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Start Paper", self._tray_start_paper),
            pystray.MenuItem("Start EduGeyser", self._tray_start_geyser),
            pystray.MenuItem("Stop all Minecraft services", self._tray_stop),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Exit BlockPilot", self._tray_exit),
        )
        self.icon = pystray.Icon("BlockPilot", self.make_icon(),
                                 "BlockPilot — Minecraft Server Manager", menu)
        self.icon.run_detached()

    def notify(self, message: str) -> None:
        try:
            if self.icon:
                self.icon.notify(message, "BlockPilot")
        except Exception:
            pass

    def _tray_open(self, icon=None, item=None) -> None:
        self.root.after(0, self.show_window)

    def _tray_start_paper(self, icon=None, item=None) -> None:
        self.root.after(0, lambda: self.start_service("paper"))

    def _tray_start_geyser(self, icon=None, item=None) -> None:
        self.root.after(0, lambda: self.start_service("geyser"))

    def _tray_stop(self, icon=None, item=None) -> None:
        self.root.after(0, self.stop_all)

    def _tray_exit(self, icon=None, item=None) -> None:
        self.root.after(0, self.exit_application)

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#0b1020", borderwidth=0)
        style.configure("TNotebook.Tab", background="#202944", foreground="#dce4ff",
                        padding=(18, 10), font=("Segoe UI", 10, "bold"))
        style.map("TNotebook.Tab", background=[("selected", "#5944a5")])
        style.configure("Tree.TFrame", background="#111a30")
        style.configure("TLabel", background="#0b1020", foreground="#e9edff",
                        font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background="#111a30", foreground="#aab5d0")
        style.configure("Title.TLabel", font=("Segoe UI", 23, "bold"),
                        background="#0b1020", foreground="#ffffff")
        style.configure("TButton", font=("Segoe UI", 10, "bold"), padding=(12, 8))
        style.configure("Accent.TButton", background="#7058d5", foreground="white")
        style.configure("Stop.TButton", background="#963f5b", foreground="white")
        style.configure("TEntry", padding=7)

        header = tk.Frame(self.root, bg="#0b1020")
        header.pack(fill="x", padx=26, pady=(22, 12))
        tk.Label(header, text="◆  BLOCKPILOT", bg="#0b1020", fg="#b9a7ff",
                 font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(header, text="Minecraft Server Manager", bg="#0b1020", fg="white",
                 font=("Segoe UI", 24, "bold")).pack(anchor="w", pady=(8, 0))
        tk.Label(header, text="Standalone desktop app • Runs locally on this PC",
                 bg="#0b1020", fg="#9ca9c8", font=("Segoe UI", 10)).pack(anchor="w")

        self.tabs = ttk.Notebook(self.root)
        self.tabs.pack(fill="both", expand=True, padx=24, pady=(4, 22))
        self.overview = tk.Frame(self.tabs, bg="#0b1020")
        self.console = tk.Frame(self.tabs, bg="#0b1020")
        self.plugins = tk.Frame(self.tabs, bg="#0b1020")
        self.settings = tk.Frame(self.tabs, bg="#0b1020")
        self.tabs.add(self.overview, text="Overview")
        self.tabs.add(self.console, text="Console")
        self.tabs.add(self.plugins, text="Plugins")
        self.tabs.add(self.settings, text="Settings")
        self._build_overview()
        self._build_console()
        self._build_plugins()
        self._build_settings()

    def _panel(self, parent, title: str):
        panel = tk.Frame(parent, bg="#111a30", highlightthickness=1,
                         highlightbackground="#293657")
        tk.Label(panel, text=title, bg="#111a30", fg="#c7bbff",
                 font=("Segoe UI", 12, "bold")).pack(anchor="w", padx=18, pady=(15, 8))
        return panel

    def _build_overview(self) -> None:
        row = tk.Frame(self.overview, bg="#0b1020")
        row.pack(fill="x", pady=12)
        self.paper_status = tk.StringVar(value="Checking…")
        self.geyser_status = tk.StringVar(value="Checking…")
        for title, var in (("PAPER SERVER", self.paper_status),
                           ("EDUGEYSER", self.geyser_status)):
            card = self._panel(row, title)
            card.pack(side="left", fill="both", expand=True, padx=(0, 10), ipady=12)
            tk.Label(card, textvariable=var, bg="#111a30", fg="white",
                     font=("Segoe UI", 19, "bold")).pack(anchor="w", padx=18, pady=8)
        controls = self._panel(self.overview, "SERVER CONTROLS")
        controls.pack(fill="x", pady=10)
        buttons = tk.Frame(controls, bg="#111a30")
        buttons.pack(anchor="w", padx=18, pady=(8, 18))
        ttk.Button(buttons, text="▶ Start Paper", style="Accent.TButton",
                   command=lambda: self.start_service("paper")).pack(side="left", padx=(0, 8))
        ttk.Button(buttons, text="▶ Start EduGeyser",
                   command=lambda: self.start_service("geyser")).pack(side="left", padx=8)
        ttk.Button(buttons, text="■ Stop both safely", style="Stop.TButton",
                   command=self.stop_all).pack(side="left", padx=8)
        self.info = tk.StringVar(value="Ready. Minecraft services are stopped.")
        tk.Label(self.overview, textvariable=self.info, bg="#0b1020", fg="#aab5d0",
                 font=("Segoe UI", 10)).pack(anchor="w", pady=8)
        tk.Label(self.overview,
                 text="Closing this window keeps BlockPilot available in the Windows system tray.",
                 bg="#0b1020", fg="#7f8eae", font=("Segoe UI", 9)).pack(anchor="w", pady=4)

    def _build_console(self) -> None:
        bar = tk.Frame(self.console, bg="#0b1020")
        bar.pack(fill="x", pady=10)
        tk.Label(bar, text="Service", bg="#0b1020", fg="#dce4ff").pack(side="left")
        self.log_service = tk.StringVar(value="paper")
        ttk.Combobox(bar, textvariable=self.log_service, values=("paper", "geyser"),
                     state="readonly", width=12).pack(side="left", padx=10)
        ttk.Button(bar, text="Refresh", command=self.refresh_logs).pack(side="left")
        self.log_view = ScrolledText(self.console, bg="#080d19", fg="#d5def7",
                                     insertbackground="white", font=("Consolas", 9),
                                     relief="flat", wrap="word")
        self.log_view.pack(fill="both", expand=True, pady=8)
        command = tk.Frame(self.console, bg="#0b1020")
        command.pack(fill="x", pady=8)
        self.command_entry = ttk.Entry(command)
        self.command_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        self.command_entry.bind("<Return>", lambda event: self.send_command())
        ttk.Button(command, text="Send command", style="Accent.TButton",
                   command=self.send_command).pack(side="right")

    def _build_plugins(self) -> None:
        panel = self._panel(self.plugins, "PLUGIN MANAGEMENT")
        panel.pack(fill="x", pady=14)
        tk.Label(panel, text="Install a plugin JAR into the configured Paper server.",
                 bg="#111a30", fg="#aab5d0").pack(anchor="w", padx=18, pady=8)
        ttk.Button(panel, text="Choose plugin .jar…", style="Accent.TButton",
                   command=self.install_plugin).pack(anchor="w", padx=18, pady=(8, 18))
        ttk.Button(panel, text="Open plugins folder",
                   command=self.open_plugins_folder).pack(anchor="w", padx=18, pady=(0, 18))
        self.plugin_info = tk.StringVar(value="Stop Paper before changing plugin files.")
        tk.Label(self.plugins, textvariable=self.plugin_info, bg="#0b1020",
                 fg="#aab5d0").pack(anchor="w", pady=8)

    def _build_settings(self) -> None:
        panel = self._panel(self.settings, "LOCAL SERVER PATHS")
        panel.pack(fill="x", pady=14)
        self.path_vars = {}
        fields = (("server_dir", "Minecraft server folder"),
                  ("java", "Java executable"),
                  ("geyser_dir", "EduGeyser folder"))
        for key, label in fields:
            line = tk.Frame(panel, bg="#111a30")
            line.pack(fill="x", padx=18, pady=8)
            tk.Label(line, text=label, width=22, anchor="w", bg="#111a30",
                     fg="#dce4ff").pack(side="left")
            var = tk.StringVar(value=str(manager.cfg.get(key, "")))
            self.path_vars[key] = var
            ttk.Entry(line, textvariable=var).pack(side="left", fill="x", expand=True, padx=8)
            ttk.Button(line, text="Browse…",
                       command=lambda k=key: self.browse_path(k)).pack(side="right")
        ttk.Button(panel, text="Save settings", style="Accent.TButton",
                   command=self.save_settings).pack(anchor="w", padx=18, pady=(10, 18))
        tk.Label(self.settings,
                 text="This desktop edition runs Minecraft locally. It does not connect to a hosted BlockPilot service.",
                 bg="#0b1020", fg="#8f9dbc", wraplength=800, justify="left").pack(anchor="w", pady=8)

    def browse_path(self, key: str) -> None:
        if key == "java":
            path = filedialog.askopenfilename(title="Select Java executable",
                                              filetypes=(("Java executable", "java.exe"), ("All files", "*.*")))
        else:
            path = filedialog.askdirectory(title="Select folder")
        if path:
            self.path_vars[key].set(path)

    def save_settings(self) -> None:
        for key, var in self.path_vars.items():
            manager.cfg[key] = var.get().strip()
        manager.CONFIG_FILE.write_text(json.dumps(manager.cfg, indent=2), encoding="utf-8")
        self.info.set("Settings saved.")
        messagebox.showinfo("BlockPilot", "Local settings saved.")

    def start_service(self, which: str) -> None:
        ok, message = manager.launch(which)
        self.info.set(message)
        self.notify(message if ok else f"{which.title()}: {message}")
        self.refresh()

    def stop_all(self) -> None:
        threading.Thread(target=self._stop_worker, name="BlockPilotStop", daemon=True).start()
        self.info.set("Sending graceful shutdown commands…")

    def _stop_worker(self) -> None:
        stopped = shutdown_managed_servers(timeout=90)
        if stopped:
            self.root.after(0, lambda: self.info.set("All managed Minecraft services stopped safely."))
            self.notify("All Minecraft services stopped.")
        else:
            self.notify("Shutdown is still in progress. No process was force-killed.")

    def send_command(self) -> None:
        command = self.command_entry.get().strip()
        if not command or "\n" in command or "\r" in command:
            return
        process = manager.processes.get(self.log_service.get())
        if not process or process.poll() is not None:
            messagebox.showwarning("BlockPilot", "That service is not running under this app.")
            return
        try:
            process.stdin.write(command + "\n")
            process.stdin.flush()
            self.command_entry.delete(0, "end")
        except Exception as exc:
            messagebox.showerror("BlockPilot", str(exc))

    def install_plugin(self) -> None:
        if manager.alive("paper") or manager.port_open(25565):
            messagebox.showwarning("BlockPilot", "Stop Paper completely before installing plugins.")
            return
        source = filedialog.askopenfilename(title="Choose plugin JAR",
                                            filetypes=(("Minecraft plugin", "*.jar"),))
        if not source:
            return
        target_dir = Path(manager.cfg["server_dir"]) / "plugins"
        target_dir.mkdir(parents=True, exist_ok=True)
        target = target_dir / Path(source).name
        if target.exists():
            messagebox.showerror("BlockPilot", "A plugin with that filename already exists.")
            return
        try:
            shutil.copy2(source, target)
            self.plugin_info.set(f"Installed {target.name}. Restart Paper to load it.")
        except Exception as exc:
            messagebox.showerror("BlockPilot", f"Plugin install failed: {exc}")

    def open_plugins_folder(self) -> None:
        folder = Path(manager.cfg["server_dir"]) / "plugins"
        folder.mkdir(parents=True, exist_ok=True)
        try:
            import os
            os.startfile(str(folder))
        except Exception as exc:
            messagebox.showerror("BlockPilot", str(exc))

    def refresh_logs(self) -> None:
        which = self.log_service.get()
        lines = manager.logs.get(which, [])
        self.log_view.delete("1.0", "end")
        self.log_view.insert("end", "\n".join(f"{x['time']}  {x['text']}" for x in lines[-300:]))
        self.log_view.see("end")

    def refresh(self) -> None:
        self.paper_status.set("RUNNING" if manager.alive("paper") else "STOPPED")
        self.geyser_status.set("RUNNING" if manager.alive("geyser") else "STOPPED")
        self.refresh_logs()

    def poll(self) -> None:
        if self.exiting:
            return
        self.refresh()
        self.root.after(1200, self.poll)

    def show_window(self) -> None:
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide_to_tray(self) -> None:
        self.root.withdraw()
        self.notify("BlockPilot is still running in the system tray.")

    def exit_application(self) -> None:
        if self.exiting:
            return
        if not messagebox.askyesno("Exit BlockPilot",
                                   "Exit BlockPilot and gracefully stop its running Minecraft servers?"):
            return
        self.exiting = True
        threading.Thread(target=self._exit_worker, name="BlockPilotExit", daemon=True).start()

    def _exit_worker(self) -> None:
        stopped = shutdown_managed_servers(timeout=90)
        if not stopped:
            self.notify("Some Minecraft services are still shutting down. BlockPilot will exit without force-killing them.")
        self.root.after(0, self._finish_exit)

    def _finish_exit(self) -> None:
        try:
            if self.icon:
                self.icon.stop()
        finally:
            self.root.destroy()

    def run(self) -> None:
        self.root.mainloop()


def main() -> None:
    DesktopApp().run()


if __name__ == "__main__":
    main()
