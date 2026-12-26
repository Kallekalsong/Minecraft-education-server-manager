import hashlib
import io
import socket
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import app as manager


class FakeStdin:
    def __init__(self):
        self.commands = []

    def write(self, value):
        self.commands.append(value)
        if value == "list\n":
            manager.addlog("paper", "[Server thread/INFO]: There are 2 of a max of 20 players online: Lucas, +S_ll_A")

    def flush(self):
        pass


class FakeProcess:
    def __init__(self, running=True):
        self.stdin = FakeStdin()
        self.stdout = io.StringIO("")
        self.returncode = None if running else 0

    def poll(self):
        return self.returncode


class FakeProcessOutput:
    def __init__(self, value):
        self.stdout = io.StringIO(value)


class FakeResponse:
    def __init__(self, payload=None, content=b"", status_code=200):
        self.payload = payload or {}
        self.content = content
        self.status_code = status_code

    def json(self):
        return self.payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise RuntimeError(f"HTTP {self.status_code}")


class ManagerApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        manager.cfg["token"] = "test-secret"
        manager.cfg["server_dir"] = str(self.root)
        manager.cfg["geyser_dir"] = str(self.root / "geyser")
        manager.processes.update(paper=None, geyser=None)
        manager.world_processes.clear()
        manager.world_logs.clear()
        manager.logs["paper"].clear()
        manager.logs["geyser"].clear()
        manager.app.config["TESTING"] = True
        self.client = manager.app.test_client()
        self.headers = {"X-Manager-Token": "test-secret"}

    def tearDown(self):
        manager.processes.update(paper=None, geyser=None)
        self.tmp.cleanup()

    def test_public_health_and_local_session(self):
        self.assertEqual(self.client.get("/api/health").status_code, 200)
        response = self.client.get("/api/session", base_url="http://127.0.0.1:8765")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["token"], "test-secret")
        remote = self.client.get("/api/session", base_url="http://127.0.0.1:8765", environ_base={"REMOTE_ADDR": "192.0.2.10"})
        self.assertEqual(remote.status_code, 403)

    def test_desktop_connection_hub_is_served(self):
        import importlib
        import types
        import sys
        from unittest.mock import patch
        with patch.dict(sys.modules, {"webview": types.SimpleNamespace()}):
            importlib.import_module("desktop")
        response = self.client.get("/desktop")
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"Remote server", response.data)

    def test_static_dashboard_and_cors(self):
        page = self.client.get("/")
        script = self.client.get("/app.js")
        self.assertEqual(page.status_code, 200)
        self.assertEqual(script.status_code, 200)
        page.close()
        script.close()
        response = self.client.get("/api/health", headers={"Origin": "https://kallekalsong.github.io"})
        self.assertEqual(response.headers.get("Access-Control-Allow-Origin"), "https://kallekalsong.github.io")

    def test_log_reader_and_process_output_pump(self):
        manager.pump("paper", FakeProcessOutput("one\ntwo\n"))
        response = self.client.get("/api/logs", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertIn("one", [x["text"] for x in response.json["logs"]["paper"]])

    def test_api_requires_token(self):
        self.assertEqual(self.client.get("/api/status").status_code, 401)
        self.assertEqual(self.client.get("/api/status", headers=self.headers).status_code, 200)

    def test_player_action_validates_and_sends_command(self):
        manager.processes["paper"] = FakeProcess()
        response = self.client.post("/api/player", json={"action": "whitelist", "name": "+S_ll_A"}, headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(manager.processes["paper"].stdin.commands, ["whitelist add +S_ll_A\n"])
        bad = self.client.post("/api/player", json={"action": "op", "name": "Lucas\nstop"}, headers=self.headers)
        self.assertEqual(bad.status_code, 400)

    def test_player_list_waits_for_and_parses_fresh_output(self):
        manager.processes["paper"] = FakeProcess()
        response = self.client.get("/api/players", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json, {"count": 2, "players": ["Lucas", "+S_ll_A"]})

    def test_player_list_still_refreshes_after_log_buffer_is_full(self):
        manager.processes["paper"] = FakeProcess()
        for i in range(manager.MAX_LOG):
            manager.addlog("paper", f"old line {i}")
        response = self.client.get("/api/players", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["players"], ["Lucas", "+S_ll_A"])

    def test_graceful_stops_use_correct_console_commands(self):
        manager.processes["paper"] = FakeProcess()
        manager.processes["geyser"] = FakeProcess()
        self.assertEqual(self.client.post("/api/stop/paper", headers=self.headers).status_code, 200)
        self.assertEqual(self.client.post("/api/stop/geyser", headers=self.headers).status_code, 200)
        self.assertEqual(manager.processes["paper"].stdin.commands, ["stop\n"])
        self.assertEqual(manager.processes["geyser"].stdin.commands, ["geyser shutdown\n"])

    def test_command_rejects_multiple_lines(self):
        manager.processes["paper"] = FakeProcess()
        response = self.client.post("/api/command", json={"command": "say hello\nstop"}, headers=self.headers)
        self.assertEqual(response.status_code, 400)
        response = self.client.post("/api/command", json={"command": "say hello"}, headers=self.headers)
        self.assertEqual(response.status_code, 200)

    def test_plugin_upload_requires_server_stopped(self):
        manager.processes["paper"] = FakeProcess()
        with patch.object(manager, "port_open", return_value=False):
            blocked = self.client.post("/api/upload", data={"file": (io.BytesIO(b"jar"), "test.jar")}, headers=self.headers)
        self.assertEqual(blocked.status_code, 409)
        manager.processes["paper"] = None
        with patch.object(manager, "port_open", return_value=False):
            uploaded = self.client.post("/api/upload", data={"file": (io.BytesIO(b"jar"), "test.jar")}, headers=self.headers)
        self.assertEqual(uploaded.status_code, 200)
        self.assertEqual((self.root / "plugins" / "test.jar").read_bytes(), b"jar")

    def test_world_create_and_per_world_mod_upload(self):
        created = self.client.post("/api/worlds", json={"name": "Minecraft Earth", "type": "forge"}, headers=self.headers)
        self.assertEqual(created.status_code, 200)
        slug = created.json["world"]["id"]
        root = self.root / "worlds" / slug
        self.assertTrue((root / "mods").is_dir())
        listing = self.client.get("/api/worlds", headers=self.headers)
        self.assertIn(slug, [w["id"] for w in listing.json["worlds"]])
        uploaded = self.client.post(f"/api/worlds/{slug}/files", data={"file": (io.BytesIO(b"mod jar"), "example-mod.jar")}, headers=self.headers)
        self.assertEqual(uploaded.status_code, 200, uploaded.json)
        self.assertEqual((root / "mods" / "example-mod.jar").read_bytes(), b"mod jar")
        files = self.client.get(f"/api/worlds/{slug}/files", headers=self.headers)
        self.assertEqual(files.json["kind"], "mods")
        self.assertEqual(files.json["files"], ["example-mod.jar"])
        removed = self.client.delete(f"/api/worlds/{slug}/files/example-mod.jar", headers=self.headers)
        self.assertEqual(removed.status_code, 200)
        self.assertFalse((root / "mods" / "example-mod.jar").exists())

    def test_paper_world_uses_its_own_plugins_folder(self):
        created = self.client.post("/api/worlds", json={"name": "Survival", "type": "paper"}, headers=self.headers)
        slug = created.json["world"]["id"]
        uploaded = self.client.post(f"/api/worlds/{slug}/files", data={"file": (io.BytesIO(b"plugin"), "test-plugin.jar")}, headers=self.headers)
        self.assertEqual(uploaded.status_code, 200)
        self.assertTrue((self.root / "worlds" / slug / "plugins" / "test-plugin.jar").exists())
        self.assertFalse((self.root / "plugins" / "test-plugin.jar").exists())

    def test_world_file_upload_rejects_bad_names_and_duplicates(self):
        created = self.client.post("/api/worlds", json={"name": "Invalid Upload Test", "type": "forge"}, headers=self.headers)
        slug = created.json["world"]["id"]
        for filename in ("../escape.jar", "not-a-mod.txt"):
            response = self.client.post(f"/api/worlds/{slug}/files", data={"file": (io.BytesIO(b"x"), filename)}, headers=self.headers)
            self.assertEqual(response.status_code, 400, (filename, response.json))
        first = self.client.post(f"/api/worlds/{slug}/files", data={"file": (io.BytesIO(b"x"), "same.jar")}, headers=self.headers)
        duplicate = self.client.post(f"/api/worlds/{slug}/files", data={"file": (io.BytesIO(b"x"), "same.jar")}, headers=self.headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(duplicate.status_code, 409)

    def test_log_clear_endpoint(self):
        manager.addlog("paper", "test line")
        response = self.client.post("/api/logs/clear", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(manager.logs["paper"], [])
        self.assertEqual(manager.logs["geyser"], [])

    def test_start_launches_paper_once_and_blocks_duplicate(self):
        java = self.root / "java.exe"
        jar = self.root / "paper.jar"
        java.touch()
        jar.touch()
        manager.cfg["java"] = str(java)
        manager.cfg["paper_jar"] = jar.name
        fake = FakeProcess()
        with patch.object(manager, "port_open", return_value=False), patch.object(manager.subprocess, "Popen", return_value=fake) as spawn:
            first = self.client.post("/api/start/paper", headers=self.headers)
            second = self.client.post("/api/start/paper", headers=self.headers)
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 409)
        self.assertEqual(spawn.call_count, 1)

    def test_stop_refuses_to_claim_external_server_was_stopped(self):
        with patch.object(manager, "port_open", return_value=True):
            response = self.client.post("/api/stop/paper", headers=self.headers)
        self.assertEqual(response.status_code, 409)
        self.assertIn("another console", response.json["error"])

    def test_open_plugins_folder(self):
        with patch.object(manager.os, "startfile", create=True) as startfile:
            response = self.client.post("/api/open-plugins", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        startfile.assert_called_once_with(str(self.root / "plugins"))

    def test_update_check_and_verified_download(self):
        payload = b"fake exe payload"
        digest = hashlib.sha256(payload).hexdigest()
        release = {"tag_name": "v99.0.0", "html_url": "https://example.invalid/release",
                   "assets": [{"name": "MinecraftServerManager.exe",
                               "browser_download_url": "https://example.invalid/app.exe",
                               "digest": "sha256:" + digest}]}
        with patch("app.requests.get", return_value=FakeResponse(release)):
            checked = self.client.get("/api/update", headers=self.headers)
        self.assertEqual(checked.status_code, 200)
        self.assertTrue(checked.json["update_available"])
        with patch.object(manager, "BASE", self.root), patch("app.requests.get",
             side_effect=[FakeResponse(release), FakeResponse(content=payload)]):
            downloaded = self.client.post("/api/update/download", headers=self.headers)
        self.assertEqual(downloaded.status_code, 200)
        self.assertEqual((self.root / "MinecraftServerManager-update.exe").read_bytes(), payload)

    def test_desktop_update_download_uses_desktop_asset(self):
        payload = b"desktop exe payload"
        digest = hashlib.sha256(payload).hexdigest()
        release = {"assets": [{"name": "BlockPilotDesktop.exe",
                               "browser_download_url": "https://example.invalid/desktop.exe",
                               "digest": "sha256:" + digest}]}
        manager.app.config["DESKTOP_MODE"] = True
        try:
            with patch.object(manager, "BASE", self.root), patch("app.requests.get", side_effect=[FakeResponse(release), FakeResponse(content=payload)]):
                response = self.client.post("/api/update/download", headers=self.headers)
            self.assertEqual(response.status_code, 200)
            self.assertEqual((self.root / "BlockPilotDesktop-update.exe").read_bytes(), payload)
        finally:
            manager.app.config.pop("DESKTOP_MODE", None)

    def test_desktop_close_sends_graceful_shutdown_commands(self):
        import importlib
        import types
        import sys
        from unittest.mock import patch
        with patch.dict(sys.modules, {"webview": types.SimpleNamespace()}):
            desktop = importlib.import_module("desktop")

        class ClosableProcess:
            def __init__(self):
                self.stdin = FakeStdin()
                self.returncode = None
            def poll(self):
                return self.returncode
            def wait(self, timeout=None):
                self.returncode = 0
                return 0

        geyser, paper = ClosableProcess(), ClosableProcess()
        manager.processes.update(geyser=geyser, paper=paper)
        desktop.shutdown_managed_servers()
        self.assertEqual(geyser.stdin.commands, ["geyser shutdown\n"])
        self.assertEqual(paper.stdin.commands, ["stop\n"])

    def test_paper_version_discovery(self):
        versions = ["1.21.11", "1.21.10"]
        with patch.object(manager, "paper_versions", return_value=versions):
            response = self.client.get("/api/software/paper/versions", headers=self.headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["versions"], versions)

    def test_load_config_creates_defaults_and_strong_token(self):
        config_path = self.root / "isolated-config.json"
        with patch.object(manager, "CONFIG_FILE", config_path):
            config = manager.load_config()
        self.assertEqual(config["server_dir"], manager.DEFAULTS["server_dir"])
        self.assertGreaterEqual(len(config["token"]), 32)
        self.assertTrue(config_path.exists())

    def test_port_detection_for_tcp_and_udp(self):
        tcp = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        tcp.bind(("127.0.0.1", 0))
        tcp.listen(1)
        tcp_port = tcp.getsockname()[1]
        self.assertTrue(manager.port_open(tcp_port))
        tcp.close()
        self.assertFalse(manager.port_open(tcp_port))
        udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        udp.bind(("0.0.0.0", 0))
        udp_port = udp.getsockname()[1]
        self.assertTrue(manager.udp_port_in_use(udp_port))
        udp.close()
        self.assertFalse(manager.udp_port_in_use(udp_port))

    def test_unknown_service_is_rejected(self):
        response = self.client.post("/api/start/not-a-service", headers=self.headers)
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
