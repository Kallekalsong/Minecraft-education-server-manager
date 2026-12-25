import os,tempfile,unittest,sys,io
from pathlib import Path
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(c):
  c.tmp=tempfile.TemporaryDirectory(); os.environ["BLOCKPILOT_HOME"]=c.tmp.name
  sys.path.insert(0,str(Path(__file__).resolve().parents[1])); import app
  c.app=app; c.client=app.app.test_client(); c.h={"X-BlockPilot-Token":app.CFG["token"]}
 @classmethod
 def tearDownClass(c): c.tmp.cleanup()
 def create(self,name,port):
  return self.client.post("/api/worlds",headers=self.h,json={"name":name,"port":port,"bedrock_port":19132+(port-25671)})
 def plugin_jar(self):
  import zipfile
  b=io.BytesIO()
  with zipfile.ZipFile(b,"w") as z: z.writestr("plugin.yml","name: TestPlugin\nversion: 1.0\nmain: test.Plugin")
  return b.getvalue()
 def test_health(self): self.assertEqual(self.client.get("/api/health").status_code,200)
 def test_new_install_binds_to_localhost_by_default(self):
  self.assertEqual(self.app.CFG["listen_host"],"127.0.0.1")
 def test_runtime_pid_identity_and_persistence(self):
  w=self.create("Recovery Test",25691).json["world"]
  ticks=self.app.proc_start_ticks(os.getpid())
  self.assertIsNotNone(ticks)
  class CurrentProcess:
   pid=os.getpid()
  self.app.save_runtime(w["id"],"paper",CurrentProcess())
  _,meta=self.app.meta(w["id"])
  self.assertEqual(meta["paper_pid"],os.getpid())
  self.assertEqual(meta["paper_start_ticks"],ticks)
  self.app.clear_runtime(w["id"],"paper",os.getpid())
  expected=str(self.app.JARS/"paper.jar")
  child=self.app.subprocess.Popen([sys.executable,"-c","import time; time.sleep(60)",expected])
  try:
   child_ticks=self.app.proc_start_ticks(child.pid)
   self.assertIsNotNone(child_ticks)
   _,meta=self.app.meta(w["id"])
   meta["paper_pid"]=child.pid; meta["paper_start_ticks"]=child_ticks
   (self.app.folder(w["id"])/"blockpilot.json").write_text(__import__("json").dumps(meta))
   self.app.recover_processes()
   recovered=self.app.PAPER[w["id"]]
   self.assertIsInstance(recovered,self.app.RecoveredProcess)
   self.assertIsNone(recovered.poll())
   command=self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":"list"})
   self.assertEqual(command.status_code,409)
   stopped=self.client.post(f"/api/worlds/{w['id']}/stop",headers=self.h)
   self.assertEqual(stopped.status_code,200,stopped.json)
   self.assertEqual(recovered.poll(),0)
   self.assertNotIn("paper_pid",self.app.meta(w["id"])[1])
  finally:
   if child.poll() is None: child.terminate(); child.wait(timeout=5)
   self.app.PAPER.pop(w["id"],None)
 def test_service_shutdown_gracefully_stops_managed_children(self):
  class FakeProc:
   def __init__(self):
    self.stdin=io.StringIO(); self.signals=[]
   def poll(self): return None
   def wait(self,timeout=None): return 0
   def send_signal(self,sig): self.signals.append(sig)
   def terminate(self): self.signals.append("terminate")
   def kill(self): self.signals.append("kill")
  paper=FakeProc(); bridge=FakeProc()
  self.app.PAPER["shutdown-test"]=paper
  self.app.BRIDGE["shutdown-test"]=bridge
  self.app.shutdown_all()
  self.assertEqual(paper.stdin.getvalue(),"stop"+chr(10))
  self.assertTrue(bridge.signals)
  self.assertNotIn("shutdown-test",self.app.PAPER)
  self.assertNotIn("shutdown-test",self.app.BRIDGE)
 def test_auth(self): self.assertEqual(self.client.get("/api/worlds").status_code,401)
 def test_password_setup_login_logout_password_change_and_csrf(self):
  client=self.app.app.test_client()
  status=client.get("/api/auth/status").json
  self.assertTrue(status["setup_required"])
  denied=client.post("/api/auth/setup",json={"password":"a-strong-test-password-123"})
  self.assertEqual(denied.status_code,401)
  setup=client.post("/api/auth/setup",headers={"X-BlockPilot-Token":self.app.CFG["token"]},json={"password":"a-strong-test-password-123"})
  self.assertEqual(setup.status_code,201,setup.json)
  csrf=setup.json["csrf"]
  self.assertNotEqual(self.app.CFG["admin_password_hash"],"a-strong-test-password-123")
  self.assertEqual(os.stat(self.app.CFGFILE).st_mode&0o777,0o600)
  cookie=setup.headers.get("Set-Cookie","")
  self.assertIn("HttpOnly",cookie); self.assertIn("SameSite=Strict",cookie)
  self.assertEqual(self.app.app.permanent_session_lifetime.total_seconds(),12*60*60)
  self.assertEqual(client.get("/api/worlds").status_code,200)
  blocked=client.post("/api/worlds",json={"name":"CSRF Blocked","port":25701,"bedrock_port":19201})
  self.assertEqual(blocked.status_code,403)
  allowed=client.post("/api/worlds",headers={"X-CSRF-Token":csrf},json={"name":"CSRF Allowed","port":25702,"bedrock_port":19202})
  self.assertEqual(allowed.status_code,201,allowed.json)
  logout=client.post("/api/auth/logout",headers={"X-CSRF-Token":csrf})
  self.assertEqual(logout.status_code,200)
  self.assertEqual(client.get("/api/worlds").status_code,401)
  bad=client.post("/api/auth/login",json={"password":"wrong-password"})
  self.assertEqual(bad.status_code,401)
  login=client.post("/api/auth/login",json={"password":"a-strong-test-password-123"})
  self.assertEqual(login.status_code,200,login.json)
  csrf=login.json["csrf"]
  changed=client.post("/api/auth/password",headers={"X-CSRF-Token":csrf},json={"current_password":"a-strong-test-password-123","new_password":"another-strong-password-456"})
  self.assertEqual(changed.status_code,200,changed.json)
  client.post("/api/auth/logout",headers={"X-CSRF-Token":changed.json["csrf"]})
  login=client.post("/api/auth/login",json={"password":"another-strong-password-456"})
  self.assertEqual(login.status_code,200,login.json)
 def test_create_world(self):
  r=self.create("Test World",25671); self.assertEqual(r.status_code,201,r.json)
  self.assertFalse(r.json["world"]["eula_accepted"]); self.assertTrue((Path(self.tmp.name)/"worlds"/r.json["world"]["id"]/"server.properties").exists())
  invalid=self.client.post("/api/worlds",headers=self.h,json={"name":"Too Much RAM","port":25720,"bedrock_port":19220,"memory_max_mb":999999})
  self.assertEqual(invalid.status_code,400)
  self.assertFalse((Path(self.tmp.name)/"worlds"/"too-much-ram").exists())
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
 def test_server_settings_validation_and_unknown_key_preservation(self):
  w=self.create("Settings Test",25698).json["world"]; p=self.app.folder(w["id"])
  props=p/"server.properties"; props.write_text(props.read_text()+"# user setting"+chr(10)+"custom-plugin-setting=keep-me"+chr(10))
  initial=self.client.get(f"/api/worlds/{w['id']}/settings",headers=self.h)
  self.assertEqual(initial.status_code,200)
  payload={"name":"Updated World","port":25710,"bedrock_port":19210,"gamemode":"creative","difficulty":"hard","seed":"Seed_123","max_players":50,"view_distance":12,"simulation_distance":10,"pvp":False,"allow_flight":True,"spawn_monsters":False,"command_blocks":False}
  updated=self.client.put(f"/api/worlds/{w['id']}/settings",headers=self.h,json=payload)
  self.assertEqual(updated.status_code,200,updated.json)
  saved=props.read_text()
  self.assertIn("custom-plugin-setting=keep-me",saved)
  self.assertIn("server-port=25710",saved)
  self.assertIn("max-players=50",saved)
  self.assertIn("pvp=false",saved)
  result=self.client.get(f"/api/worlds/{w['id']}/settings",headers=self.h).json["settings"]
  self.assertEqual(result["name"],"Updated World")
  self.assertEqual(result["bedrock_port"],19210)
  self.assertEqual(result["gamemode"],"creative")
  self.assertFalse(result["pvp"])
  self.assertEqual(result["memory_min_mb"],1024); self.assertEqual(result["memory_max_mb"],2048)
  bad_memory=self.client.put(f"/api/worlds/{w['id']}/settings",headers=self.h,json={"memory_min_mb":4096,"memory_max_mb":2048})
  self.assertEqual(bad_memory.status_code,400)
  invalid=self.client.put(f"/api/worlds/{w['id']}/settings",headers=self.h,json={"max_players":0})
  self.assertEqual(invalid.status_code,400)
  other=self.create("Port Collision",25711).json["world"]
  conflict=self.client.put(f"/api/worlds/{w['id']}/settings",headers=self.h,json={"port":other["port"]})
  self.assertEqual(conflict.status_code,409)
  class Running:
   def poll(self): return None
  self.app.PAPER[w["id"]]=Running()
  try: self.assertEqual(self.client.put(f"/api/worlds/{w['id']}/settings",headers=self.h,json={"name":"Busy"}).status_code,409)
  finally: self.app.PAPER.pop(w["id"],None)
 def test_player_tracking_and_safe_moderation_commands(self):
  w=self.create("Player Actions",25697).json["world"]; slug=w["id"]
  self.app.addlog(slug,"[Server thread/INFO]: +BedrockGuy joined the game")
  players=self.client.get(f"/api/worlds/{slug}/players",headers=self.h)
  self.assertEqual(players.status_code,200)
  self.assertEqual(players.json["players"][0]["name"],"+BedrockGuy")
  self.assertTrue(players.json["players"][0]["online"])
  self.app.addlog(slug,"[Server thread/INFO]: There are 2 of a max of 20 players online: Steve, +BedrockGuy")
  self.assertEqual(len(self.client.get(f"/api/worlds/{slug}/players",headers=self.h).json["players"]),2)
  class Running:
   def __init__(self): self.stdin=io.StringIO()
   def poll(self): return None
  fake=Running(); self.app.PAPER[slug]=fake
  try:
   endpoint=f"/api/worlds/{slug}/players/action"
   r=self.client.post(endpoint,headers=self.h,json={"action":"whitelist_add","player":"+BedrockGuy"})
   self.assertEqual(r.status_code,200,r.json); self.assertIn("whitelist add +BedrockGuy\n",fake.stdin.getvalue())
   self.assertEqual(self.client.post(endpoint,headers=self.h,json={"action":"kill","player":"Steve"}).status_code,400)
   r=self.client.post(endpoint,headers=self.h,json={"action":"kill","player":"Steve","confirm":"kill:Steve"})
   self.assertEqual(r.status_code,200,r.json)
   self.assertEqual(self.client.post(endpoint,headers=self.h,json={"action":"op","player":"Steve\nstop"}).status_code,400)
   self.assertEqual(self.client.post(endpoint,headers=self.h,json={"action":"ban","player":"Steve","reason":"bad\nreason"}).status_code,400)
   self.assertEqual(self.client.post(endpoint,headers=self.h,json={"action":"gamemode","player":"Steve","gamemode":"invalid"}).status_code,400)
   self.assertEqual(self.client.post(endpoint,headers=self.h,json={"action":"private_message","player":"Steve","message":"hi"+chr(10)+"stop"}).status_code,400)
  finally: self.app.PAPER.pop(slug,None)
 def test_command_validation(self):
  w=self.create("Command Test",25683).json["world"]
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":""}).status_code,400)
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":"list"}).status_code,409)
 def test_plugin_upload_and_duplicate(self):
  w=self.create("Plugin Test",25684).json["world"]
  endpoint=f"/api/worlds/{w['id']}/plugins"
  r=self.client.post(endpoint,headers=self.h,data={"file":(io.BytesIO(self.plugin_jar()),"floodgate.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  r=self.client.post(endpoint,headers=self.h,data={"file":(io.BytesIO(b"plugin"),"floodgate.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,409)
 def test_plugin_upload_rejects_non_jar(self):
  w=self.create("Bad Plugin",25685).json["world"]
  r=self.client.post(f"/api/worlds/{w['id']}/plugins",headers=self.h,data={"file":(io.BytesIO(b"x"),"plugin.txt")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,400)
  r=self.client.post(f"/api/worlds/{w['id']}/plugins",headers=self.h,data={"file":(io.BytesIO(b"not-a-jar"),"fake.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,400)
  import zipfile
  malformed=io.BytesIO()
  with zipfile.ZipFile(malformed,"w") as z: z.writestr("plugin.yml","name: [broken")
  r=self.client.post(f"/api/worlds/{w['id']}/plugins",headers=self.h,data={"file":(io.BytesIO(malformed.getvalue()),"malformed.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,400)
 def test_plugin_inventory_and_confirmed_removal(self):
  w=self.create("Plugin Inventory",25696).json["world"]; endpoint=f"/api/worlds/{w['id']}/plugins"
  r=self.client.post(endpoint,headers=self.h,data={"file":(io.BytesIO(self.plugin_jar()),"demo-plugin.jar")},content_type="multipart/form-data")
  self.assertEqual(r.status_code,200,r.json)
  listing=self.client.get(endpoint,headers=self.h)
  self.assertEqual(listing.status_code,200); self.assertEqual(listing.json["plugins"][0]["name"],"demo-plugin.jar")
  self.assertEqual(self.client.delete(endpoint+"/demo-plugin.jar",headers=self.h,json={"confirm":"wrong"}).status_code,400)
  self.assertEqual(self.client.delete(endpoint+"/demo-plugin.jar",headers=self.h,json={"confirm":"demo-plugin.jar"}).status_code,200)
  self.assertEqual(self.client.get(endpoint,headers=self.h).json["plugins"],[])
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
   with patch.object(self.app,"port_free",return_value=True), patch.object(self.app.subprocess,"Popen",return_value=fake) as popen_mock, patch.object(self.app,"wait_then_bridge",lambda *args:None):
    r=self.client.post(f"/api/worlds/{w['id']}/start",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    self.assertIn("-Xms1024M",popen_mock.call_args.args[0]); self.assertIn("-Xmx2048M",popen_mock.call_args.args[0])
    r=self.client.post(f"/api/worlds/{w['id']}/command",headers=self.h,json={"command":"list"})
    self.assertEqual(r.status_code,200,r.json)
    r=self.client.post(f"/api/worlds/{w['id']}/stop",headers=self.h)
    self.assertEqual(r.status_code,200,r.json)
    self.assertIn("list\nstop\n",fake.stdin.getvalue())
  finally:
   self.app.PAPER.pop(w["id"],None)
   (self.app.JARS/"paper.jar").unlink(missing_ok=True)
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
 def test_delete_confirmation(self):
  w=self.create("Delete Test",25675).json["world"]
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":"bad"}).status_code,400)
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":w["id"]}).status_code,200)
 def test_download(self):
  w=self.create("Download Test",25676).json["world"]
  r=self.client.get(f"/api/worlds/{w['id']}/download",headers=self.h); self.assertEqual(r.status_code,200)
 def test_offline_backup_restore_and_private_key_exclusion(self):
  import zipfile
  w=self.create("Backup Test",25692).json["world"]; p=self.app.folder(w["id"])
  (p/"world").mkdir(); (p/"world"/"level.dat").write_text("original-world")
  (p/"plugins"/"floodgate").mkdir(parents=True); (p/"plugins"/"floodgate"/"key.pem").write_text("PRIVATE")
  r=self.client.post(f"/api/worlds/{w['id']}/backups",headers=self.h)
  self.assertEqual(r.status_code,201,r.json); backup=r.json["backup"]["id"]
  archive=self.app.backup_file(w["id"],backup)
  listing=self.client.get(f"/api/worlds/{w['id']}/backups",headers=self.h)
  self.assertEqual(listing.status_code,200); self.assertEqual(listing.json["backups"][0]["id"],backup)
  downloaded=self.client.get(f"/api/worlds/{w['id']}/backups/{backup}/download",headers=self.h)
  self.assertEqual(downloaded.status_code,200)
  with zipfile.ZipFile(archive) as z:
   self.assertTrue(any(n.endswith("level.dat") for n in z.namelist()))
   self.assertFalse(any(n.lower().endswith("key.pem") for n in z.namelist()))
  (p/"world"/"level.dat").write_text("changed-world")
  r=self.client.post(f"/api/worlds/{w['id']}/backups/{backup}/restore",headers=self.h,json={"confirm":"restore:"+backup})
  self.assertEqual(r.status_code,200,r.json)
  self.assertEqual((p/"world"/"level.dat").read_text(),"original-world")
  self.assertEqual((p/"plugins"/"floodgate"/"key.pem").read_text(),"PRIVATE")
  self.assertTrue(self.app.backup_file(w["id"],r.json["safety_backup"]["id"]).is_file())
 def test_backup_requires_stopped_instance(self):
  w=self.create("Busy Backup",25693).json["world"]
  class Running:
   def poll(self): return None
  self.app.PAPER[w["id"]]=Running()
  try:
   r=self.client.post(f"/api/worlds/{w['id']}/backups",headers=self.h)
   self.assertEqual(r.status_code,409)
  finally: self.app.PAPER.pop(w["id"],None)
 def test_restore_rejects_path_traversal(self):
  import zipfile
  w=self.create("Unsafe Restore",25694).json["world"]
  backup="20261225T000000Z-deadbeef"; archive=self.app.backup_file(w["id"],backup)
  with zipfile.ZipFile(archive,"w") as z: z.writestr("../escaped.txt","not allowed")
  r=self.client.post(f"/api/worlds/{w['id']}/backups/{backup}/restore",headers=self.h,json={"confirm":"restore:"+backup})
  self.assertEqual(r.status_code,400,r.json)
  self.assertFalse((Path(self.tmp.name)/"worlds"/"escaped.txt").exists())
 def test_backup_delete_requires_confirmation(self):
  w=self.create("Delete Backup",25695).json["world"]
  created=self.client.post(f"/api/worlds/{w['id']}/backups",headers=self.h)
  self.assertEqual(created.status_code,201)
  backup=created.json["backup"]["id"]
  endpoint=f"/api/worlds/{w['id']}/backups/{backup}"
  self.assertEqual(self.client.delete(endpoint,headers=self.h,json={"confirm":"wrong"}).status_code,400)
  self.assertEqual(self.client.delete(endpoint,headers=self.h,json={"confirm":backup}).status_code,200)
 def test_download_excludes_floodgate_private_keys(self):
  import zipfile
  w=self.create("Secret Export Test",25677).json["world"]
  p=self.app.folder(w["id"])
  (p/"plugins"/"floodgate").mkdir(parents=True)
  (p/"plugins"/"floodgate"/"key.pem").write_text("PRIVATE-FLOODGATE-KEY")
  (p/"edugeyser").mkdir()
  (p/"edugeyser"/"key.pem").write_text("PRIVATE-BRIDGE-KEY")
  (p/"level.dat").write_text("world-data")
  r=self.client.get(f"/api/worlds/{w['id']}/download",headers=self.h)
  self.assertEqual(r.status_code,200)
  with zipfile.ZipFile(io.BytesIO(r.data)) as archive:
   names=archive.namelist()
   self.assertTrue(any(name.endswith("level.dat") for name in names))
   self.assertFalse(any(name.lower().endswith("key.pem") for name in names))
if __name__=="__main__": unittest.main()

# Regression coverage includes explicit EULA endpoint persistence.
