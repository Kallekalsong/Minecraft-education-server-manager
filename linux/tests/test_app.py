import os,tempfile,unittest,sys,io,json
from pathlib import Path
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(c):
  c.tmp=tempfile.TemporaryDirectory(); os.environ["BLOCKPILOT_HOME"]=c.tmp.name
  sys.path.insert(0,str(Path(__file__).resolve().parents[1])); import app
  c.app=app; setup_client=app.app.test_client()
  c.initial_status=setup_client.get("/api/auth/status").json
  c.setup_code=(Path(c.tmp.name)/"setup.key").read_text().strip()
  c.setup_response=setup_client.post("/api/auth/setup",json={"setup_code":c.setup_code,"username":"admin","password":"correct-horse-battery"})
  c.setup_client=setup_client
 @classmethod
 def tearDownClass(c): c.tmp.cleanup()
 def setUp(self):
  self.client=self.app.app.test_client()
  login=self.client.post("/api/auth/login",json={"username":"admin","password":"correct-horse-battery"})
  self.assertEqual(login.status_code,200,login.json)
  self.h={"X-CSRF-Token":login.json["csrf"]}
 def create(self,name,port):
  return self.client.post("/api/worlds",headers=self.h,json={"name":name,"port":port,"bedrock_port":19132+(port-25671)})
 def test_desktop_connection_hub_is_served(self):
  import importlib,types
  from unittest.mock import patch
  with patch.dict(sys.modules,{"webview":types.SimpleNamespace()}):
   importlib.import_module("desktop")
  response=self.client.get("/desktop")
  self.assertEqual(response.status_code,200)
  self.assertIn(b"Remote server",response.data)
 def test_desktop_close_sends_graceful_shutdown_commands(self):
  import importlib,types
  from unittest.mock import patch
  with patch.dict(sys.modules,{"webview":types.SimpleNamespace()}):
   desktop=importlib.import_module("desktop")
  class FakePaper:
   def __init__(self): self.stdin=io.StringIO(); self.done=False
   def poll(self): return 0 if self.done else None
   def wait(self,timeout=None): self.done=True; return 0
  class FakeBridge:
   def __init__(self): self.signalled=False; self.done=False; self.terminated=False
   def poll(self): return 0 if self.done else None
   def send_signal(self,sig): self.signalled=True
   def wait(self,timeout=None): self.done=True; return 0
   def terminate(self): self.terminated=True; self.done=True
  slug="desktop-shutdown-test"; paper=FakePaper(); bridge=FakeBridge()
  self.app.PAPER[slug]=paper; self.app.BRIDGE[slug]=bridge
  try:
   desktop.shutdown_managed_servers()
   self.assertEqual(paper.stdin.getvalue(),"stop\n")
   self.assertTrue(bridge.signalled)
   self.assertTrue(paper.done)
  finally:
   self.app.PAPER.pop(slug,None); self.app.BRIDGE.pop(slug,None)
 def test_update_check_reports_new_release(self):
  from unittest.mock import patch
  class FakeResponse:
   def __enter__(self): return self
   def __exit__(self,*args): return False
   def read(self,limit): return json.dumps({"tag_name":"v1.2.0","html_url":"https://github.com/Kallekalsong/Minecraft-education-server-manager/releases/tag/v1.2.0"}).encode()
  with patch.object(self.app.urllib.request,"urlopen",return_value=FakeResponse()):
   response=self.client.get("/api/update/check")
  self.assertEqual(response.status_code,200)
  self.assertEqual(response.json["current"],"1.1.0")
  self.assertEqual(response.json["latest"],"1.2.0")
  self.assertTrue(response.json["update_available"])
 def test_health(self):
  self.assertEqual(self.client.get("/api/desktop/setup-code").status_code,404)
  response=self.client.get("/api/health")
  self.assertEqual(response.status_code,200)
  self.assertEqual(response.headers.get("X-Frame-Options"),"DENY")
  self.assertIn("Content-Security-Policy",response.headers)
 def test_login_cookie_security(self):
  client=self.app.app.test_client()
  response=client.post("/api/auth/login",json={"username":"admin","password":"correct-horse-battery"})
  cookie=response.headers.get("Set-Cookie","")
  self.assertEqual(response.status_code,200)
  self.assertIn("HttpOnly",cookie)
  self.assertIn("SameSite=Strict",cookie)
  self.assertIn("blockpilot_session=",cookie)
  self.assertEqual(self.client.get("/api/worlds").headers.get("Cache-Control"),"no-store")
 def test_auth(self): self.assertEqual(self.app.app.test_client().get("/api/worlds").status_code,401)
 def test_initial_setup_and_account_security(self):
  self.assertTrue(self.initial_status["setup_required"])
  self.assertEqual(self.setup_response.status_code,200)
  stored=json.loads((Path(self.tmp.name)/"auth.json").read_text())
  self.assertNotIn("password",stored)
  self.assertNotEqual(stored["password_hash"],"correct-horse-battery")
  self.assertEqual((Path(self.tmp.name)/"session.key").stat().st_size,64)
  self.assertEqual((Path(self.tmp.name)/"session.key").stat().st_mode & 0o777,0o600)
  self.assertEqual((Path(self.tmp.name)/"auth.json").stat().st_mode & 0o777,0o600)
  self.assertFalse((Path(self.tmp.name)/"setup.key").exists())
  self.assertEqual(self.setup_client.post("/api/auth/setup",json={"setup_code":self.setup_code,"username":"second","password":"another-long-password"}).status_code,409)
 def test_invalid_setup_credentials(self):
  from unittest.mock import patch
  client=self.app.app.test_client()
  with patch.object(self.app,"account",return_value=None), patch.object(self.app,"setup_code_valid",return_value=True), patch.object(self.app,"save_account") as save:
   self.assertEqual(client.post("/api/auth/setup",json={"username":"x","password":"short"}).status_code,400)
   self.assertEqual(client.post("/api/auth/setup",json={"username":"validuser","password":"short"}).status_code,400)
   save.assert_not_called()
 def test_setup_rejects_missing_or_wrong_code(self):
  from unittest.mock import patch
  client=self.app.app.test_client()
  with patch.object(self.app,"account",return_value=None):
   self.assertEqual(client.post("/api/auth/setup",json={"username":"validuser","password":"long-enough-password"}).status_code,403)
   self.assertEqual(client.post("/api/auth/setup",json={"setup_code":"incorrect","username":"validuser","password":"long-enough-password"}).status_code,403)
 def test_login_rejects_wrong_password(self):
  client=self.app.app.test_client()
  self.assertEqual(client.post("/api/auth/login",json={"username":"admin","password":"wrong-password"}).status_code,401)
 def test_login_rate_limit(self):
  client=self.app.app.test_client()
  ip="198.51.100.7"
  for _ in range(5):
   self.assertEqual(client.post("/api/auth/login",json={"username":"admin","password":"wrong-password"},environ_base={"REMOTE_ADDR":ip}).status_code,401)
  self.assertEqual(client.post("/api/auth/login",json={"username":"admin","password":"wrong-password"},environ_base={"REMOTE_ADDR":ip}).status_code,429)
  self.app.LOGIN_ATTEMPTS.pop(ip,None)
 def test_logout_revokes_session(self):
  client=self.app.app.test_client()
  login=client.post("/api/auth/login",json={"username":"admin","password":"correct-horse-battery"}).json
  response=client.post("/api/auth/logout",headers={"X-CSRF-Token":login["csrf"]})
  self.assertEqual(response.status_code,200)
  self.assertEqual(client.get("/api/worlds").status_code,401)
 def test_logout_revokes_other_active_sessions(self):
  first=self.app.app.test_client(); second=self.app.app.test_client()
  one=first.post("/api/auth/login",json={"username":"admin","password":"correct-horse-battery"}).json
  two=second.post("/api/auth/login",json={"username":"admin","password":"correct-horse-battery"}).json
  self.assertEqual(first.post("/api/auth/logout",headers={"X-CSRF-Token":one["csrf"]}).status_code,200)
  self.assertEqual(second.get("/api/worlds").status_code,401)
 def test_removed_account_invalidates_existing_session(self):
  from unittest.mock import patch
  with patch.object(self.app,"account",return_value=None):
   response=self.client.get("/api/worlds")
  self.assertEqual(response.status_code,401)
 def test_csrf_required_for_changes(self):
  client=self.app.app.test_client()
  self.assertEqual(client.post("/api/worlds",json={"name":"No CSRF","port":25701,"bedrock_port":19132}).status_code,401)
  login=client.post("/api/auth/login",json={"username":"admin","password":"correct-horse-battery"}).json
  response=client.post("/api/worlds",json={"name":"No CSRF","port":25701,"bedrock_port":19132})
  self.assertEqual(response.status_code,403)
 def test_create_world(self):
  r=self.create("Test World",25671); self.assertEqual(r.status_code,201,r.json)
  self.assertFalse(r.json["world"]["eula_accepted"]); self.assertTrue((Path(self.tmp.name)/"worlds"/r.json["world"]["id"]/"server.properties").exists())
 def test_duplicate_port(self):
  self.assertEqual(self.create("Port Owner",25672).status_code,201)
  self.assertEqual(self.create("Port Conflict",25672).status_code,409)
 def test_invalid_name(self): self.assertEqual(self.create("../bad",25673).status_code,400)
 def test_eula_explicit(self):
  w=self.create("Eula Test",25674).json["world"]
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/eula",headers=self.h,json={"accepted":False}).status_code,400)
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/eula",headers=self.h,json={"accepted":True}).status_code,200)
 def test_java_bedrock_port_collision(self):
  self.assertEqual(self.create("Port Pair",25680).status_code,201)
  r=self.client.post("/api/worlds",headers=self.h,json={"name":"Cross Collision","port":19141,"bedrock_port":20000})
  self.assertEqual(r.status_code,409)
 def test_same_java_and_bedrock_port_rejected(self):
  r=self.client.post("/api/worlds",headers=self.h,json={"name":"Same Port","port":25681,"bedrock_port":25681})
  self.assertEqual(r.status_code,400)
 def test_bridge_route_returns_not_found_instead_of_server_error(self):
  r=self.client.post("/api/worlds/no-such-world/bridge/start",headers=self.h)
  self.assertEqual(r.status_code,404)
 def test_logs_endpoint(self):
  w=self.create("Logs Test",25682).json["world"]
  self.assertEqual(self.client.get(f"/api/worlds/{w['id']}/logs",headers=self.h).status_code,200)
  self.assertEqual(self.client.get("/api/worlds/invalid!/logs",headers=self.h).status_code,400)
 def test_console_logs_survive_manager_restart(self):
  w=self.create("Persistent Logs",25987).json["world"]
  self.app.addlog(w["id"],"A saved server log line")
  self.app.LOGS.pop(w["id"],None)
  response=self.client.get(f"/api/worlds/{w['id']}/logs",headers=self.h)
  self.assertEqual(response.status_code,200)
  self.assertTrue(any("A saved server log line" in line for line in response.json["paper"]))
  self.assertTrue((self.app.folder(w["id"])/"logs"/"server.log").is_file())
 def test_command_validation(self):
  w=self.create("Command Test",25683).json["world"]
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":""}).status_code,400)
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":"list"}).status_code,409)
 def test_plugin_upload_and_duplicate(self):
  w=self.create("Plugin Test",25684).json["world"]
  endpoint=f"/api/worlds/{w['id']}/plugins"
  r=self.client.post(endpoint,headers=self.h,data={"file":(io.BytesIO(b"plugin"),"floodgate.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  r=self.client.post(endpoint,headers=self.h,data={"file":(io.BytesIO(b"plugin"),"floodgate.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,409)
 def test_plugin_upload_rejects_non_jar(self):
  w=self.create("Bad Plugin",25685).json["world"]
  r=self.client.post(f"/api/worlds/{w['id']}/plugins",headers=self.h,data={"file":(io.BytesIO(b"x"),"plugin.txt")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,400)
 def test_asset_upload_validation(self):
  r=self.client.post("/api/assets/not-real",headers=self.h)
  self.assertEqual(r.status_code,404)
  r=self.client.post("/api/assets/paper",headers=self.h,data={"file":(io.BytesIO(b"tiny"),"paper.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,400)
  r=self.client.post("/api/assets/config",headers=self.h,data={"file":(io.BytesIO(b"java: []\nbedrock: {}\n"),"config.yml")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,400)
 def test_valid_shared_asset_uploads(self):
  r=self.client.post("/api/assets/paper",headers=self.h,data={"file":(io.BytesIO(b"x"*1000001),"paper.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  r=self.client.post("/api/assets/edugeyser",headers=self.h,data={"file":(io.BytesIO(b"x"*1000001),"EduGeyser-Standalone.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  r=self.client.post("/api/assets/key",headers=self.h,data={"file":(io.BytesIO(b"k"*128),"key.pem")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  config=b"java:\n  address: 127.0.0.1\n  port: 25565\nbedrock:\n  address: 0.0.0.0\n  port: 19132\n"
  r=self.client.post("/api/assets/config",headers=self.h,data={"file":(io.BytesIO(config),"config.yml")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  self.assertTrue(all(self.app.assets_state().values()))
  for filename in ("paper.jar","EduGeyser-Standalone.jar","key.pem","edugeyser-config.yml"):
   (self.app.JARS/filename).unlink(missing_ok=True)
 def test_paper_start_command_and_graceful_stop(self):
  w=self.create("Lifecycle Test",25689).json["world"]
  self.client.post(f"/api/worlds/{w['id']}/eula",headers=self.h,json={"accepted":True})
  (self.app.JARS/"paper.jar").write_bytes(b"x"*1000001)
  class FakeProc:
   def __init__(self):
    self.stdin=io.StringIO(); self.stdout=io.StringIO()
   def poll(self): return None
   def send_signal(self,sig): pass
   def wait(self,timeout=None): return 0
   def terminate(self): pass
  fake=FakeProc()
  from unittest.mock import patch
  try:
   with patch.object(self.app,"port_free",return_value=True), patch.object(self.app.subprocess,"Popen",return_value=fake), patch.object(self.app,"wait_then_bridge",lambda *args:None):
    r=self.client.post(f"/api/worlds/{w['id']}/start",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    r=self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":"list"})
    self.assertEqual(r.status_code,200,r.json)
    r=self.client.post(f"/api/worlds/{w['id']}/stop",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    self.assertIn("list\nstop\n",fake.stdin.getvalue())
  finally:
   self.app.PAPER.pop(w["id"],None)
   (self.app.JARS/"paper.jar").unlink(missing_ok=True)
 def test_forge_world_start_uses_run_script_and_java17(self):
  world_id="minecraft-earth"
  root=Path(self.tmp.name)/"worlds"/world_id
  root.mkdir(parents=True,exist_ok=True)
  (root/"run.sh").write_text("#!/bin/bash"+chr(10)+"echo forge"+chr(10))
  (root/"eula.txt").write_text("# accepted"+chr(10)+"eula=true"+chr(10))
  (root/"blockpilot.json").write_text(json.dumps({"name":"Minecraft Earth","type":"forge","port":25565,"bedrock_port":19132,"gamemode":"survival","eula_accepted":True,"created":"2026-01-01"}))
  class FakeProc:
   def __init__(self): self.stdin=io.StringIO(); self.stdout=io.StringIO()
   def poll(self): return None
  fake=FakeProc()
  from unittest.mock import patch
  try:
   with patch.object(self.app,"port_free",return_value=True), patch.object(self.app.subprocess,"Popen",return_value=fake) as popen:
    r=self.client.post(f"/api/worlds/{world_id}/start",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    self.assertEqual(r.json["server_type"],"forge")
    args,kwargs=popen.call_args
    self.assertEqual(args[0],["/bin/bash","./run.sh","--nogui"])
    self.assertEqual(kwargs["cwd"],root)
    self.assertIsNotNone(kwargs["env"])
    if Path("/usr/lib/jvm/java-17-openjdk-amd64/bin/java").is_file(): self.assertEqual(kwargs["env"]["JAVA_HOME"],"/usr/lib/jvm/java-17-openjdk-amd64")
    listed=self.client.get("/api/worlds",headers=self.h).json["worlds"]
    self.assertEqual(next(w for w in listed if w["id"]==world_id)["server_type"],"forge")
  finally: self.app.PAPER.pop(world_id,None)
 def test_forge_console_command_and_graceful_stop(self):
  world_id="forge-console-test"
  root=Path(self.tmp.name)/"worlds"/world_id
  root.mkdir(parents=True,exist_ok=True)
  (root/"run.sh").write_text("#!/bin/bash\necho forge\n")
  (root/"eula.txt").write_text("eula=true\n")
  (root/"blockpilot.json").write_text(json.dumps({"name":"Forge Console","type":"forge","port":25791,"bedrock_port":19191,"eula_accepted":True,"created":"2026-01-02"}))
  class FakeProc:
   def __init__(self): self.stdin=io.StringIO(); self.stdout=io.StringIO()
   def poll(self): return None
  fake=FakeProc()
  from unittest.mock import patch
  try:
   with patch.object(self.app,"port_free",return_value=True), patch.object(self.app.subprocess,"Popen",return_value=fake):
    started=self.client.post(f"/api/worlds/{world_id}/start",headers=self.h)
    self.assertEqual(started.status_code,200,started.json)
    command=self.client.post(f"/api/worlds/{world_id}/command",headers=self.h,json={"command":"list"})
    self.assertEqual(command.status_code,200,command.json)
    stopped=self.client.post(f"/api/worlds/{world_id}/stop",headers=self.h)
    self.assertEqual(stopped.status_code,200,stopped.json)
    self.assertIn("list\nstop\n",fake.stdin.getvalue())
    self.assertIn("server graceful",stopped.json["message"])
  finally:
   self.app.PAPER.pop(world_id,None)
   import shutil
   shutil.rmtree(root,ignore_errors=True)
 def test_start_requires_paper(self):
  w=self.create("No Paper",25686).json["world"]
  (self.app.JARS/"paper.jar").unlink(missing_ok=True)
  r=self.client.post(f"/api/worlds/{w['id']}/start",headers=self.h)
  self.assertEqual(r.status_code,409)
 def test_start_requires_eula(self):
  w=self.create("No Eula",25687).json["world"]
  (self.app.JARS/"paper.jar").write_bytes(b"x"*1000001)
  r=self.client.post(f"/api/worlds/{w['id']}/start",headers=self.h)
  self.assertEqual(r.status_code,409)
  self.assertIn("EULA",r.json["error"])
  (self.app.JARS/"paper.jar").unlink(missing_ok=True)
 def test_bridge_start_configures_world_and_stops_cleanly(self):
  w=self.create("Bridge Lifecycle",25690).json["world"]
  world=self.app.folder(w["id"])
  (world/"plugins").mkdir(exist_ok=True)
  (world/"plugins"/"floodgate-test.jar").write_bytes(b"plugin")
  (self.app.JARS/"EduGeyser-Standalone.jar").write_bytes(b"jar")
  (self.app.JARS/"key.pem").write_bytes(b"key")
  (self.app.JARS/"edugeyser-config.yml").write_text("java:\n  address: 127.0.0.1\n  port: 25565\nbedrock:\n  address: 0.0.0.0\n  port: 19132\n")
  class FakeProc:
   def __init__(self):
    self.stdin=io.StringIO(); self.stdout=io.StringIO(); self.signals=[]
   def poll(self): return None
   def send_signal(self,sig): self.signals.append(sig)
   def wait(self,timeout=None): return 0
   def terminate(self): pass
  class FakeConn:
   def __enter__(self): return self
   def __exit__(self,*args): return False
  paper=FakeProc(); bridge=FakeProc(); self.app.PAPER[w["id"]]=paper
  from unittest.mock import patch
  try:
   with patch.object(self.app.socket,"create_connection",return_value=FakeConn()), patch.object(self.app,"port_free",return_value=True), patch.object(self.app.subprocess,"Popen",return_value=bridge):
    r=self.client.post(f"/api/worlds/{w['id']}/bridge/start",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    self.assertIs(self.app.BRIDGE[w["id"]],bridge)
    cfg=self.app.yaml.safe_load((world/"edugeyser"/"config.yml").read_text())
    self.assertEqual(cfg["java"]["address"],"127.0.0.1")
    self.assertEqual(cfg["java"]["port"],w["port"])
    self.assertEqual(cfg["bedrock"]["address"],"0.0.0.0")
    self.assertEqual(cfg["bedrock"]["port"],w["bedrock_port"])
    self.assertEqual(cfg["auth-type"],"floodgate")
    self.assertEqual((world/"plugins"/"floodgate"/"key.pem").read_bytes(),b"key")
    self.assertEqual((world/"edugeyser"/"key.pem").read_bytes(),b"key")
    r=self.client.post(f"/api/worlds/{w['id']}/stop",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    self.assertTrue(bridge.signals)
    self.assertIn("stop\n",paper.stdin.getvalue())
  finally:
   self.app.PAPER.pop(w["id"],None); self.app.BRIDGE.pop(w["id"],None)
   for filename in ("EduGeyser-Standalone.jar","key.pem","edugeyser-config.yml"):
    (self.app.JARS/filename).unlink(missing_ok=True)
 def test_bridge_start_requires_paper(self):
  w=self.create("Bridge Offline",25688).json["world"]
  r=self.client.post(f"/api/worlds/{w['id']}/bridge/start",headers=self.h)
  self.assertEqual(r.status_code,409)
 def test_bridge_start_rejects_forge_world(self):
  world_id="forge-bridge-blocked"
  root=Path(self.tmp.name)/"worlds"/world_id
  root.mkdir(parents=True,exist_ok=True)
  (root/"run.sh").write_text("#!/bin/bash\n")
  (root/"blockpilot.json").write_text(json.dumps({"name":"Forge bridge blocked","type":"forge","port":25790,"bedrock_port":19190}))
  r=self.client.post(f"/api/worlds/{world_id}/bridge/start",headers=self.h)
  self.assertEqual(r.status_code,409)
  self.assertIn("Forge",r.json["error"])
  import shutil
  shutil.rmtree(root)
 def test_delete_confirmation(self):
  w=self.create("Delete Test",25675).json["world"]
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":"bad"}).status_code,400)
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":w["id"]}).status_code,200)
 def test_download(self):
  w=self.create("Download Test",25676).json["world"]
  r=self.client.get(f"/api/worlds/{w['id']}/download",headers=self.h); self.assertEqual(r.status_code,200)
 def test_paper_versions_endpoint(self):
  from unittest.mock import patch
  with patch.object(self.app,"paper_versions",return_value=["26.3","1.21.11"]):
   r=self.client.get("/api/software/paper/versions",headers=self.h)
  self.assertEqual(r.status_code,200)
  self.assertEqual(r.json["versions"],["26.3","1.21.11"])
 def test_paper_installer_rejects_invalid_version(self):
  r=self.client.post("/api/software/paper/install",headers=self.h,json={"version":"../../etc/passwd"})
  self.assertEqual(r.status_code,400)
 def test_paper_installer_verifies_checksum_before_replace(self):
  import hashlib
  from unittest.mock import patch
  payload=b"paper-jar-content"*70000
  digest=hashlib.sha256(payload).hexdigest()
  class Response:
   status=200
   def __enter__(self): return self
   def __exit__(self,*args): return False
   def read(self,size=-1):
    nonlocal payload
    if not payload: return b""
    part,payload=payload[:size],payload[size:]
    return part
  target=self.app.JARS/"paper.jar"
  target.write_bytes(b"old-paper")
  builds=[{"id":321,"channel":"STABLE","downloads":{"server:default":{"url":"https://fill-data.papermc.io/test.jar","checksums":{"sha256":digest},"name":"paper-test.jar"}}}]
  try:
   with patch.object(self.app,"paper_versions",return_value=["1.21.11"]), patch.object(self.app,"paper_json",return_value=builds), patch.object(self.app.urllib.request,"urlopen",return_value=Response()):
    r=self.client.post("/api/software/paper/install",headers=self.h,json={"version":"1.21.11"})
   self.assertEqual(r.status_code,200,r.json)
   self.assertEqual(hashlib.sha256(target.read_bytes()).hexdigest(),digest)
   self.assertTrue(list(self.app.JARS.glob("paper.jar.backup-*")))
  finally:
   target.unlink(missing_ok=True)
   for backup in self.app.JARS.glob("paper.jar.backup-*"): backup.unlink(missing_ok=True)

 def test_world_files_reports_plugins_for_paper(self):
  w=self.create("File List Paper",25721).json["world"]
  r=self.client.get(f"/api/worlds/{w['id']}/files",headers=self.h)
  self.assertEqual(r.status_code,200)
  self.assertEqual(r.json["kind"],"plugins")
  self.assertEqual(r.json["files"],[])
 def test_forge_mod_upload_and_listing(self):
  world_id="forge-mod-test"; root=Path(self.tmp.name)/"worlds"/world_id
  root.mkdir(parents=True,exist_ok=True)
  (root/"run.sh").write_text("#!/bin/bash\\n")
  (root/"blockpilot.json").write_text(json.dumps({"name":"Forge Mod Test","type":"forge","port":25722,"bedrock_port":19122,"created":"2026-01-03"}))
  try:
   endpoint=f"/api/worlds/{world_id}"
   uploaded=self.client.post(endpoint+"/mods",headers=self.h,data={"file":(io.BytesIO(b"mod jar"),"example-mod.jar")},content_type="multipart/form-data")
   self.assertEqual(uploaded.status_code,200,uploaded.json)
   listed=self.client.get(endpoint+"/files",headers=self.h)
   self.assertEqual(listed.json["kind"],"mods")
   self.assertEqual(listed.json["files"],["example-mod.jar"])
   removed=self.client.delete(endpoint+"/files/mods/example-mod.jar",headers=self.h)
   self.assertEqual(removed.status_code,200,removed.json)
   self.assertFalse((root/"mods"/"example-mod.jar").exists())
  finally:
   import shutil
   shutil.rmtree(root,ignore_errors=True)
 def test_mod_upload_rejects_paper_world(self):
  w=self.create("Paper Reject Mod",25723).json["world"]
  response=self.client.post(f"/api/worlds/{w['id']}/mods",headers=self.h,data={"file":(io.BytesIO(b"mod"),"example.jar")},content_type="multipart/form-data")
  self.assertEqual(response.status_code,409)
 def test_mod_upload_rejects_path_traversal_and_non_jar(self):
  world_id="forge-mod-invalid"; root=Path(self.tmp.name)/"worlds"/world_id
  root.mkdir(parents=True,exist_ok=True)
  (root/"run.sh").write_text("#!/bin/bash\\n")
  (root/"blockpilot.json").write_text(json.dumps({"name":"Forge Invalid","type":"forge","port":25724,"bedrock_port":19124}))
  try:
   for name in ("../escape.jar","not-a-mod.txt"):
    response=self.client.post(f"/api/worlds/{world_id}/mods",headers=self.h,data={"file":(io.BytesIO(b"x"),name)},content_type="multipart/form-data")
    self.assertEqual(response.status_code,400,(name,response.json))
  finally:
   import shutil
   shutil.rmtree(root,ignore_errors=True)

if __name__=="__main__": unittest.main()

# Regression coverage includes explicit EULA endpoint persistence.
