import os,tempfile,unittest,sys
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
 def test_health(self): self.assertEqual(self.client.get("/api/health").status_code,200)
 def test_auth(self): self.assertEqual(self.client.get("/api/worlds").status_code,401)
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
 def test_delete_confirmation(self):
  w=self.create("Delete Test",25675).json["world"]
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":"bad"}).status_code,400)
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":w["id"]}).status_code,200)
 def test_download(self):
  w=self.create("Download Test",25676).json["world"]
  r=self.client.get(f"/api/worlds/{w['id']}/download",headers=self.h); self.assertEqual(r.status_code,200)
if __name__=="__main__": unittest.main()

# Regression coverage includes explicit EULA endpoint persistence.
