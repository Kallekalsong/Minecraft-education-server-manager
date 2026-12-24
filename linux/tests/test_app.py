import os,tempfile,unittest,sys
from pathlib import Path
class Tests(unittest.TestCase):
 @classmethod
 def setUpClass(c):
  c.tmp=tempfile.TemporaryDirectory(); os.environ["BLOCKPILOT_HOME"]=c.tmp.name; sys.path.insert(0,str(Path(__file__).resolve().parents[1])); import app
  c.app=app; c.client=app.app.test_client(); c.h={"X-BlockPilot-Token":app.CFG["token"]}
 @classmethod
 def tearDownClass(c): c.tmp.cleanup()
 def test_health(self): self.assertEqual(self.client.get("/api/health").status_code,200)
 def test_auth(self): self.assertEqual(self.client.get("/api/worlds").status_code,401)
 def test_create_world(self):
  r=self.client.post("/api/worlds",headers=self.h,json={"name":"Test World","port":25671}); self.assertEqual(r.status_code,201,r.json)
  self.assertFalse(r.json["world"]["eula_accepted"]); self.assertTrue((Path(self.tmp.name)/"worlds"/r.json["world"]["id"]/"server.properties").exists())
 def test_duplicate_port(self):
  r=self.client.post("/api/worlds",headers=self.h,json={"name":"Other","port":25671}); self.assertEqual(r.status_code,409)
 def test_invalid_name(self):
  r=self.client.post("/api/worlds",headers=self.h,json={"name":"../bad","port":25672}); self.assertEqual(r.status_code,400)
 def test_eula(self):
  w=self.client.get("/api/worlds",headers=self.h).json["worlds"][0]
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/eula",headers=self.h,json={"accepted":False}).status_code,400)
  self.assertEqual(self.client.post(f"/api/worlds/{w['id']}/eula",headers=self.h,json={"accepted":True}).status_code,200)
 def test_delete_confirmation(self):
  w=self.client.get("/api/worlds",headers=self.h).json["worlds"][0]
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":"bad"}).status_code,400)
  self.assertEqual(self.client.delete(f"/api/worlds/{w['id']}",headers=self.h,json={"confirm":w["id"]}).status_code,200)
if __name__=="__main__": unittest.main()
