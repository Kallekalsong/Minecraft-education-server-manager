import io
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


class ManagerApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        manager.cfg["token"] = "test-secret"
        manager.cfg["server_dir"] = str(self.root)
        manager.cfg["geyser_dir"] = str(self.root / "geyser")
        manager.processes.update(paper=None, geyser=None)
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

    def test_unknown_service_is_rejected(self):
        response = self.client.post("/api/start/not-a-service", headers=self.headers)
        self.assertEqual(response.status_code, 404)


if __name__ == "__main__":
    unittest.main()
