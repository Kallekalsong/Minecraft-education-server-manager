#!/usr/bin/env python3
"""BlockPilot Linux: hosted multi-world Paper + EduGeyser manager."""
import json,os,re,secrets,shutil,socket,subprocess,threading,time,signal
from pathlib import Path,PurePosixPath
from datetime import timedelta
from werkzeug.security import generate_password_hash,check_password_hash
import tempfile
import yaml
from flask import Flask,request,jsonify,send_from_directory,send_file,session
ROOT=Path(os.environ.get("BLOCKPILOT_HOME","/var/lib/blockpilot")).resolve(); WORLDS=ROOT/"worlds"; JARS=ROOT/"jars"; BACKUPS=ROOT/"backups"; CFGFILE=ROOT/"config.json"; WEB=Path(__file__).parent/"web"
for p in (ROOT,WORLDS,JARS,BACKUPS): p.mkdir(parents=True,exist_ok=True)
if not CFGFILE.exists(): CFGFILE.write_text(json.dumps({"token":secrets.token_urlsafe(32),"listen_host":"127.0.0.1"},indent=2))
CFG=json.loads(CFGFILE.read_text())
def write_config_file():
 tmp=CFGFILE.with_name(f"config.json.{os.getpid()}.{threading.get_ident()}.tmp")
 fd=os.open(tmp,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 with os.fdopen(fd,"w") as stream:
  stream.write(json.dumps(CFG,indent=2)); stream.flush(); os.fsync(stream.fileno())
 os.replace(tmp,CFGFILE); os.chmod(CFGFILE,0o600)
if "session_key" not in CFG:
 CFG["session_key"]=secrets.token_hex(32)
 write_config_file()
app=Flask(__name__,static_folder=None); app.secret_key=CFG["session_key"]
app.config.update(MAX_CONTENT_LENGTH=512*1024*1024,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Strict",SESSION_COOKIE_SECURE=bool(CFG.get("secure_cookies",False)),PERMANENT_SESSION_LIFETIME=timedelta(hours=12))
LOCK=threading.RLock(); PAPER={}; BRIDGE={}; LOGS={}; PLAYERS={}; PLAYER_HISTORY={}; STARTING=set(); AUTH_FAILURES={}
NAME=re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,31}$"); SLUG=re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$"); PLUGIN_FILE=re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,123}\.jar$",re.I)
@app.before_request
def auth():
 if not request.path.startswith("/api/") or request.path in ("/api/health","/api/auth/status","/api/auth/setup","/api/auth/login"): return
 token=request.headers.get("X-BlockPilot-Token","")
 token_ok=bool(token) and secrets.compare_digest(token,CFG["token"])
 session_ok=bool(session.get("authenticated"))
 if not token_ok and not session_ok: return jsonify(error="Authentication required. Sign in to BlockPilot."),401
 if session_ok and not token_ok and request.method in ("POST","PUT","PATCH","DELETE"):
  if not secrets.compare_digest(request.headers.get("X-CSRF-Token",""),session.get("csrf","")): return jsonify(error="Security token expired. Refresh the page and try again."),403

def persist_config():
 write_config_file()

def auth_limited():
 now=time.time(); ip=request.remote_addr or "unknown"
 attempts=[t for t in AUTH_FAILURES.get(ip,[]) if now-t<900]
 AUTH_FAILURES[ip]=attempts
 return len(attempts)>=5

def auth_failed():
 ip=request.remote_addr or "unknown"; AUTH_FAILURES.setdefault(ip,[]).append(time.time())

def establish_session():
 session.clear(); session.permanent=True; session["authenticated"]=True; session["csrf"]=secrets.token_urlsafe(32)
 return session["csrf"]

@app.get("/api/auth/status")
def auth_status():
 return jsonify(setup_required=not bool(CFG.get("admin_password_hash")),authenticated=bool(session.get("authenticated")),csrf=session.get("csrf") if session.get("authenticated") else None)

@app.post("/api/auth/setup")
def auth_setup():
 if CFG.get("admin_password_hash"): return jsonify(error="Administrator account is already configured. Sign in instead."),409
 if auth_limited(): return jsonify(error="Too many attempts. Wait 15 minutes and try again."),429
 bootstrap=request.headers.get("X-BlockPilot-Token","")
 if not bootstrap or not secrets.compare_digest(bootstrap,CFG["token"]):
  auth_failed(); return jsonify(error="Enter the installer setup token to claim this BlockPilot host."),401
 password=str((request.get_json(silent=True) or {}).get("password",""))
 if len(password)<12 or len(password)>256: auth_failed(); return jsonify(error="Choose a password between 12 and 256 characters."),400
 CFG["admin_password_hash"]=generate_password_hash(password); persist_config()
 csrf=establish_session()
 return jsonify(ok=True,csrf=csrf),201

@app.post("/api/auth/login")
def auth_login():
 if not CFG.get("admin_password_hash"): return jsonify(error="Complete first-run administrator setup first."),409
 if auth_limited(): return jsonify(error="Too many attempts. Wait 15 minutes and try again."),429
 password=str((request.get_json(silent=True) or {}).get("password",""))
 if not check_password_hash(CFG["admin_password_hash"],password):
  auth_failed(); return jsonify(error="Incorrect password."),401
 AUTH_FAILURES.pop(request.remote_addr or "unknown",None)
 csrf=establish_session()
 return jsonify(ok=True,csrf=csrf)

@app.post("/api/auth/logout")
def auth_logout():
 session.clear()
 return jsonify(ok=True)

@app.post("/api/auth/password")
def auth_change_password():
 d=request.get_json(silent=True) or {}; current=str(d.get("current_password","")); new=str(d.get("new_password",""))
 if not check_password_hash(CFG.get("admin_password_hash",""),current): return jsonify(error="Current password is incorrect."),401
 if len(new)<12 or len(new)>256: return jsonify(error="New password must be between 12 and 256 characters."),400
 CFG["admin_password_hash"]=generate_password_hash(new); persist_config()
 csrf=establish_session()
 return jsonify(ok=True,csrf=csrf)
@app.get("/")
def index(): return send_from_directory(WEB,"index.html")
@app.get("/<path:p>")
def static(p): return send_from_directory(WEB,p)
@app.get("/api/health")
def health(): return jsonify(ok=True,version="0.2.0")
def folder(slug):
 if not SLUG.fullmatch(slug): raise ValueError()
 p=(WORLDS/slug).resolve()
 if p.parent!=WORLDS.resolve(): raise ValueError()
 return p
def meta(slug):
 p=folder(slug); f=p/"blockpilot.json"
 if not f.exists(): raise FileNotFoundError()
 return p,json.loads(f.read_text())
def alive(pool,slug):
 p=pool.get(slug); return bool(p and p.poll() is None)

def proc_start_ticks(pid):
 try:
  raw=Path(f"/proc/{int(pid)}/stat").read_text()
  return int(raw[raw.rfind(")")+2:].split()[19])
 except (OSError,ValueError,IndexError): return None

class RecoveredProcess:
 """Signal-only handle for a child surviving a BlockPilot restart."""
 def __init__(self,pid,start_ticks,expected):
  self.pid=int(pid); self.start_ticks=int(start_ticks); self.expected=expected; self.stdin=None
 def poll(self):
  if proc_start_ticks(self.pid)!=self.start_ticks: return 0
  try:
   cmd=Path(f"/proc/{self.pid}/cmdline").read_bytes().replace(bytes([0]),b" ").decode(errors="replace")
   if self.expected not in cmd: return 0
   os.kill(self.pid,0); return None
  except (OSError,ValueError): return 0
 def send_signal(self,sig):
  if self.poll() is None: os.kill(self.pid,sig)
 def wait(self,timeout=None):
  end=None if timeout is None else time.monotonic()+timeout
  while self.poll() is None:
   if end is not None and time.monotonic()>=end: raise subprocess.TimeoutExpired("recovered-process",timeout)
   time.sleep(.1)
  return 0
 def terminate(self): self.send_signal(signal.SIGTERM)
 def kill(self): self.send_signal(signal.SIGKILL)

def save_runtime(slug,kind,proc):
 pid=getattr(proc,"pid",None)
 if not isinstance(pid,int): return
 with LOCK:
  try: p,m=meta(slug)
  except Exception: return
  m[kind+"_pid"]=pid; m[kind+"_start_ticks"]=proc_start_ticks(pid)
  tmp=p/f"blockpilot.json.{os.getpid()}.{threading.get_ident()}.tmp"
  tmp.write_text(json.dumps(m,indent=2)); tmp.replace(p/"blockpilot.json")

def clear_runtime(slug,kind,pid=None):
 with LOCK:
  try: p,m=meta(slug)
  except Exception: return
  if pid is not None and m.get(kind+"_pid")!=pid: return
  m.pop(kind+"_pid",None); m.pop(kind+"_start_ticks",None)
  tmp=p/f"blockpilot.json.{os.getpid()}.{threading.get_ident()}.tmp"
  tmp.write_text(json.dumps(m,indent=2)); tmp.replace(p/"blockpilot.json")

def recover_processes():
 if not Path("/proc").is_dir(): return
 for f in WORLDS.glob("*/blockpilot.json"):
  slug=f.parent.name
  try: p,m=meta(slug)
  except Exception: continue
  for kind,pool,expected in (("paper",PAPER,str(JARS/"paper.jar")),("bridge",BRIDGE,str(p/"edugeyser"/"EduGeyser-Standalone.jar"))):
   pid=m.get(kind+"_pid"); ticks=m.get(kind+"_start_ticks")
   if not isinstance(pid,int) or not isinstance(ticks,int): continue
   handle=RecoveredProcess(pid,ticks,expected)
   if handle.poll() is None:
    pool[slug]=handle; addlog(slug,f"Recovered running {kind} process (PID {pid}) after BlockPilot restart.",kind=="bridge")
   else: clear_runtime(slug,kind,pid)
def worlds():
 out=[]
 for f in WORLDS.glob("*/blockpilot.json"):
  try:
   d=json.loads(f.read_text()); slug=f.parent.name
   out.append({**d,"id":slug,"running":alive(PAPER,slug),"bridge_running":alive(BRIDGE,slug)})
  except Exception: pass
 return sorted(out,key=lambda x:x.get("created",""))
def addlog(slug,line,bridge=False):
 with LOCK:
  bucket=LOGS.setdefault(slug,{"paper":[],"bridge":[]})["bridge" if bridge else "paper"]
  clean=line.rstrip(); bucket.append(time.strftime("%H:%M:%S")+"  "+clean); del bucket[:-500]
  if not bridge:
   match=re.search(r"(?:^|[\s\]])(\+?[A-Za-z0-9_]{1,16}) (joined|left) the game(?:$|[.!])",clean)
   if match:
    name,event=match.groups(); online=PLAYERS.setdefault(slug,set()); history=PLAYER_HISTORY.setdefault(slug,{})
    now=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()); entry=history.setdefault(name,{"first_seen":now,"last_seen":now})
    entry["last_seen"]=now
    if event=="joined": online.add(name)
    else: online.discard(name)
   listed=re.search(r"There are \d+ of a max of \d+ players online:\s*(.*)$",clean)
   if listed:
    names=[n.strip() for n in listed.group(1).split(",") if n.strip()]
    online=PLAYERS.setdefault(slug,set()); online.clear(); online.update(names)
    history=PLAYER_HISTORY.setdefault(slug,{})
    now=time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime())
    for name in names:
     entry=history.setdefault(name,{"first_seen":now,"last_seen":now}); entry["last_seen"]=now
def pump(slug,p,bridge=False):
 try:
  for line in iter(p.stdout.readline,""): addlog(slug,line,bridge)
 finally:
  addlog(slug,"Process exited.",bridge)
  clear_runtime(slug,"bridge" if bridge else "paper",getattr(p,"pid",None))
def port_free(port,udp=False,host="127.0.0.1"):
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as s:
  try: s.bind((host,int(port))); return True
  except OSError: return False
def assets_state():
 return {"paper":(JARS/"paper.jar").is_file(),"edugeyser":(JARS/"EduGeyser-Standalone.jar").is_file(),"key":(JARS/"key.pem").is_file(),"config":(JARS/"edugeyser-config.yml").is_file()}
@app.get("/api/worlds")
def listworlds(): return jsonify(worlds=worlds(),assets=assets_state())
@app.post("/api/worlds")
def create():
 d=request.get_json(silent=True) or {}; name=str(d.get("name","")).strip()
 if not NAME.fullmatch(name): return jsonify(error="World name: 1–32 letters, numbers, spaces, _ or -."),400
 try: port=int(d.get("port",25565)); bedport=int(d.get("bedrock_port",19132))
 except Exception: return jsonify(error="Ports must be numeric."),400
 if not 1024<=port<=65535 or not 1024<=bedport<=65535: return jsonify(error="Choose ports from 1024 to 65535."),400
 if port==bedport: return jsonify(error="Java and Bedrock ports must be different."),400
 if any(port in (w["port"],w["bedrock_port"]) or bedport in (w["port"],w["bedrock_port"]) for w in worlds()): return jsonify(error="A Java or Bedrock port is already assigned to another world."),409
 slug=re.sub(r"[^a-z0-9]+","-",name.lower()).strip("-") or "world"; base=slug; i=2
 while (WORLDS/slug).exists(): slug=f"{base}-{i}"; i+=1
 gm=d.get("gamemode") if d.get("gamemode") in ("survival","creative","adventure","spectator") else "survival"
 diff=d.get("difficulty") if d.get("difficulty") in ("peaceful","easy","normal","hard") else "normal"
 seed=str(d.get("seed",""))[:64]
 total_memory,_=system_memory_mb()
 default_memory_min,default_memory_max=default_java_memory()
 try: memory_min=int(d.get("memory_min_mb",default_memory_min)); memory_max=int(d.get("memory_max_mb",default_memory_max))
 except (TypeError,ValueError): return jsonify(error="Memory allocation must be a whole number of megabytes."),400
 if memory_min<512 or memory_max<memory_min or memory_max>min(32768,int(total_memory*.9)): return jsonify(error="Choose at least 512 MB minimum, a maximum no smaller than minimum, and stay below 90% of host RAM."),400
 p=folder(slug); p.mkdir(mode=0o750)
 m={"name":name,"port":port,"bedrock_port":bedport,"gamemode":gm,"difficulty":diff,"seed":seed,"memory_min_mb":memory_min,"memory_max_mb":memory_max,"created":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"eula_accepted":False}
 (p/"blockpilot.json").write_text(json.dumps(m,indent=2)); (p/"eula.txt").write_text("eula=false\n")
 # Paper is loopback-only; Education clients enter through EduGeyser/Floodgate.
 props=["# Managed by BlockPilot",f"server-port={port}","server-ip=127.0.0.1",f"motd={name}","online-mode=false","enable-command-block=true",f"gamemode={gm}",f"difficulty={diff}","level-name=world",f"level-seed={seed}","view-distance=8","simulation-distance=6","max-players=20"]
 (p/"server.properties").write_text("\n".join(props)+"\n")
 return jsonify(ok=True,world={**m,"id":slug,"running":False,"bridge_running":False}),201
@app.post("/api/worlds/<slug>/eula")
def accept_eula(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if (request.get_json(silent=True) or {}).get("accepted") is not True:
  return jsonify(error="Explicit Minecraft EULA acceptance is required."),400
 m["eula_accepted"]=True
 (p/"blockpilot.json").write_text(json.dumps(m,indent=2))
 (p/"eula.txt").write_text("eula=true\n")
 return jsonify(ok=True,message="EULA acceptance saved for this world.")
@app.post("/api/assets/<kind>")
def upload_asset(kind):
 mapping={"paper":("paper.jar","paper.jar"),"edugeyser":("EduGeyser-Standalone.jar","EduGeyser-Standalone.jar"),"key":("key.pem","key.pem"),"config":("config.yml","edugeyser-config.yml")}
 if kind not in mapping: return jsonify(error="Unknown asset type."),404
 if any(alive(PAPER,w["id"]) or alive(BRIDGE,w["id"]) for w in worlds()): return jsonify(error="Stop all worlds before replacing shared server assets."),409
 expected,target=mapping[kind]; f=request.files.get("file")
 if not f or Path(f.filename or "").name!=f.filename or f.filename!=expected: return jsonify(error=f"Choose a file named {expected}."),400
 tmp=JARS/(target+".upload"); f.save(tmp)
 if kind in ("paper","edugeyser") and tmp.stat().st_size<1000000: tmp.unlink(missing_ok=True); return jsonify(error="File is too small to be a valid server JAR."),400
 if kind=="key" and tmp.stat().st_size<100: tmp.unlink(missing_ok=True); return jsonify(error="Key file is unexpectedly small."),400
 if kind=="config":
  try:
   cfg=yaml.safe_load(tmp.read_text())
   if not isinstance(cfg,dict) or not isinstance(cfg.get("java",{}),dict) or not isinstance(cfg.get("bedrock",{}),dict): raise ValueError()
  except Exception: tmp.unlink(missing_ok=True); return jsonify(error="Config must be a valid EduGeyser YAML config with java and bedrock sections."),400
 tmp.replace(JARS/target); return jsonify(ok=True,message=f"{expected} uploaded.",assets=assets_state())
def launch_bridge(slug):
 p,m=meta(slug)
 needed=assets_state()
 if not all(needed[k] for k in ("edugeyser","key","config")):
  addlog(slug,"Education bridge not started: upload EduGeyser JAR, key.pem and config.yml in Settings.",True); return
 plugins=p/"plugins"
 if not any("floodgate" in x.name.lower() and x.suffix.lower()==".jar" for x in plugins.glob("*.jar")):
  addlog(slug,"Education bridge not started: install the matching Floodgate plugin JAR in this world first.",True); return
 if alive(BRIDGE,slug): return
 if not port_free(m["bedrock_port"],udp=True,host="0.0.0.0") or not port_free(m["bedrock_port"],udp=False,host="0.0.0.0"):
  addlog(slug,f"Bedrock UDP port {m['bedrock_port']} is already in use.",True); return
 dest=p/"edugeyser"; dest.mkdir(exist_ok=True)
 shutil.copy2(JARS/"EduGeyser-Standalone.jar",dest/"EduGeyser-Standalone.jar")
 shutil.copy2(JARS/"key.pem",dest/"key.pem")
 cfg=yaml.safe_load((JARS/"edugeyser-config.yml").read_text())
 cfg.setdefault("java",{})["address"]="127.0.0.1"; cfg["java"]["port"]=m["port"]
 cfg.setdefault("bedrock",{})["address"]="0.0.0.0"; cfg["bedrock"]["port"]=m["bedrock_port"]
 cfg["auth-type"]="floodgate"; cfg["floodgate-key-file"]="key.pem"
 (dest/"config.yml").write_text(yaml.safe_dump(cfg,sort_keys=False,allow_unicode=True))
 try:
  proc=subprocess.Popen([os.environ.get("BLOCKPILOT_JAVA","java"),"-jar",str(dest/"EduGeyser-Standalone.jar")],cwd=dest,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,start_new_session=True)
 except Exception as e: addlog(slug,f"Could not launch EduGeyser: {e}",True); return
 BRIDGE[slug]=proc; save_runtime(slug,"bridge",proc); threading.Thread(target=pump,args=(slug,proc,True),daemon=True).start(); addlog(slug,"EduGeyser bridge launched.",True)
def wait_then_bridge(slug,port):
 deadline=time.monotonic()+90
 while time.monotonic()<deadline:
  p=PAPER.get(slug)
  if not p or p.poll() is not None: return
  try:
   with socket.create_connection(("127.0.0.1",port),timeout=.5): launch_bridge(slug); return
  except OSError: time.sleep(1)
 addlog(slug,"Paper did not become ready within 90 seconds; Education bridge was not started.")
@app.post("/api/worlds/<slug>/start")
def start(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 with LOCK:
  if alive(PAPER,slug): return jsonify(error="Paper is already running."),409
  if not (JARS/"paper.jar").is_file(): return jsonify(error="Upload paper.jar in Settings first."),409
  if not m.get("eula_accepted") or (p/"eula.txt").read_text().strip()!="eula=true": return jsonify(error="Accept the Minecraft EULA for this world first."),409
  # Seed Floodgate with the matching key before Paper loads its plugin.
  if (JARS/"key.pem").is_file():
   floodgate=p/"plugins"/"floodgate"; floodgate.mkdir(parents=True,exist_ok=True); shutil.copy2(JARS/"key.pem",floodgate/"key.pem")
  if not port_free(m["port"],host="127.0.0.1"): return jsonify(error=f"Java port {m['port']} is already in use."),409
  total_memory,_=system_memory_mb()
  other_memory=sum(int(w.get("memory_max_mb",default_java_memory()[1])) for w in worlds() if w["id"]!=slug and w["running"])
  default_min,default_max=default_java_memory(); memory_min=int(m.get("memory_min_mb",default_min)); memory_max=int(m.get("memory_max_mb",default_max))
  if other_memory+memory_max>int(total_memory*.9): return jsonify(error="Starting this world would allocate more than 90% of host RAM across running instances. Reduce another instance's memory allocation first."),409
  try: proc=subprocess.Popen([os.environ.get("BLOCKPILOT_JAVA","java"),f"-Xms{memory_min}M",f"-Xmx{memory_max}M","-jar",str(JARS/"paper.jar"),"--nogui"],cwd=p,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,start_new_session=True)
  except FileNotFoundError: return jsonify(error="Java not found. Install a runtime compatible with your Paper build."),409
  except OSError as e: return jsonify(error=str(e)),500
  PAPER[slug]=proc; save_runtime(slug,"paper",proc); threading.Thread(target=pump,args=(slug,proc),daemon=True).start(); threading.Thread(target=wait_then_bridge,args=(slug,m["port"]),daemon=True).start()
 return jsonify(ok=True,message="Paper starting. EduGeyser will start automatically when Paper is ready and bridge files are installed.")
@app.post("/api/worlds/<slug>/stop")
def stop(slug):
 with LOCK:
  g=BRIDGE.get(slug)
  if g and g.poll() is None:
   try: g.send_signal(signal.SIGINT); g.wait(timeout=10)
   except Exception:
    try: g.terminate()
    except Exception: pass
   finally: clear_runtime(slug,"bridge",getattr(g,"pid",None))
  p=PAPER.get(slug)
  if not p or p.poll() is not None: return jsonify(ok=True,message="EduGeyser stopped; Paper was already stopped.")
  try:
   if p.stdin is not None: p.stdin.write("stop\n"); p.stdin.flush()
   else:
    p.send_signal(signal.SIGINT); p.wait(timeout=30)
    clear_runtime(slug,"paper",getattr(p,"pid",None))
  except Exception as e: return jsonify(error=str(e)),500
 return jsonify(ok=True,message="EduGeyser stopped; Paper graceful save/stop sent.")
@app.post("/api/worlds/<slug>/command")
def command(slug):
 cmd=str((request.get_json(silent=True) or {}).get("command","")).strip()
 if not cmd or len(cmd)>300 or any(c in cmd for c in "\r\n\0"): return jsonify(error="Enter one command (max 300 characters)."),400
 p=PAPER.get(slug)
 if not p or p.poll() is not None: return jsonify(error="Paper is not running."),409
 if p.stdin is None: return jsonify(error="This server survived a BlockPilot restart. Stop it gracefully and start it again to restore interactive console access."),409
 p.stdin.write(cmd+"\n"); p.stdin.flush(); return jsonify(ok=True)
PLAYER_NAME=re.compile(r"^\+?[A-Za-z0-9_]{1,16}$")

def system_memory_mb():
 try:
  values={}
  for line in Path("/proc/meminfo").read_text().splitlines():
   if line.startswith(("MemTotal:","MemAvailable:")):
    parts=line.split(); values[parts[0].rstrip(":")]=int(parts[1])//1024
  return values.get("MemTotal",4096),values.get("MemAvailable",2048)
 except (OSError,ValueError,IndexError): return 4096,2048

def default_java_memory():
 total,_=system_memory_mb()
 maximum=min(2048,max(512,int(total*.5)))
 return min(1024,maximum),maximum

def read_properties(path):
 out={}
 if not path.is_file(): return out
 for line in path.read_text().splitlines():
  stripped=line.strip()
  if stripped and not stripped.startswith("#") and "=" in line:
   key,value=line.split("=",1); out[key.strip()]=value.strip()
 return out

@app.get("/api/worlds/<slug>/settings")
def get_settings(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 props=read_properties(p/"server.properties")
 return jsonify(settings={
  "name":m.get("name",""),"port":m.get("port"),"bedrock_port":m.get("bedrock_port"),
  "memory_min_mb":m.get("memory_min_mb",default_java_memory()[0]),"memory_max_mb":m.get("memory_max_mb",default_java_memory()[1]),
  "total_memory_mb":system_memory_mb()[0],"available_memory_mb":system_memory_mb()[1],
  "gamemode":props.get("gamemode",m.get("gamemode","survival")),
  "difficulty":props.get("difficulty",m.get("difficulty","normal")),
  "seed":props.get("level-seed",m.get("seed","")),
  "max_players":props.get("max-players","20"),
  "view_distance":props.get("view-distance","8"),
  "simulation_distance":props.get("simulation-distance","6"),
  "pvp":props.get("pvp","true").lower()=="true",
  "allow_flight":props.get("allow-flight","false").lower()=="true",
  "spawn_monsters":props.get("spawn-monsters","true").lower()=="true",
  "command_blocks":props.get("enable-command-block","true").lower()=="true"
 })

@app.put("/api/worlds/<slug>/settings")
def update_settings(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop Paper and EduGeyser before changing instance settings."),409
 d=request.get_json(silent=True) or {}; updates={}; meta_updates={}
 name=str(d.get("name",m.get("name",""))).strip()
 if not NAME.fullmatch(name): return jsonify(error="Server name must be 1–32 letters, numbers, spaces, _ or -."),400
 meta_updates["name"]=name
 try:
  memory_min=int(d.get("memory_min_mb",m.get("memory_min_mb",default_java_memory()[0])))
  memory_max=int(d.get("memory_max_mb",m.get("memory_max_mb",default_java_memory()[1])))
 except (TypeError,ValueError): return jsonify(error="Memory allocation must be a whole number of megabytes."),400
 total_memory,_=system_memory_mb()
 if memory_min<512 or memory_max<memory_min or memory_max>min(32768,int(total_memory*.9)): return jsonify(error="Choose at least 512 MB minimum, a maximum no smaller than minimum, and stay below 90% of host RAM."),400
 other_memory=sum(int(w.get("memory_max_mb",2048)) for w in worlds() if w["id"]!=slug and w["running"])
 if other_memory+memory_max>int(total_memory*.9): return jsonify(error="This allocation would exceed 90% of host RAM across running instances."),409
 meta_updates["memory_min_mb"]=memory_min; meta_updates["memory_max_mb"]=memory_max
 for key,meta_key,default in (("port","port",m["port"]),("bedrock_port","bedrock_port",m["bedrock_port"])):
  try: value=int(d.get(key,default))
  except (TypeError,ValueError): return jsonify(error=f"{key} must be a number."),400
  if not 1024<=value<=65535: return jsonify(error=f"{key} must be between 1024 and 65535."),400
  meta_updates[meta_key]=value
 if meta_updates["port"]==meta_updates["bedrock_port"]: return jsonify(error="Java and Bedrock ports must be different."),400
 for w in worlds():
  if w["id"]==slug: continue
  if meta_updates["port"] in (w["port"],w["bedrock_port"]) or meta_updates["bedrock_port"] in (w["port"],w["bedrock_port"]):
   return jsonify(error="One of these ports is already assigned to another world."),409
 for key,allowed,default in (
  ("gamemode",("survival","creative","adventure","spectator"),m.get("gamemode","survival")),
  ("difficulty",("peaceful","easy","normal","hard"),m.get("difficulty","normal"))
 ):
  value=str(d.get(key,default)).lower()
  if value not in allowed: return jsonify(error=f"Invalid {key}."),400
  updates[key]=value; meta_updates[key]=value
 seed=str(d.get("seed",m.get("seed","")))
 if len(seed)>64 or not re.fullmatch(r"[A-Za-z0-9 _-]{0,64}",seed): return jsonify(error="Seed may contain up to 64 letters, numbers, spaces, _ or -."),400
 updates["level-seed"]=seed; meta_updates["seed"]=seed
 try:
  for key,field,low,high,default in (("max-players","max_players",1,1000,20),("view-distance","view_distance",2,32,8),("simulation-distance","simulation_distance",2,32,6)):
   value=int(d.get(field,read_properties(p/"server.properties").get(key,str(default))))
   if not low<=value<=high: return jsonify(error=f"{field} must be between {low} and {high}."),400
   updates[key]=str(value)
 except (TypeError,ValueError): return jsonify(error="Player and distance settings must be whole numbers."),400
 for key,field,default in (("pvp","pvp",True),("allow-flight","allow_flight",False),("spawn-monsters","spawn_monsters",True),("enable-command-block","command_blocks",True)):
  value=d.get(field,read_properties(p/"server.properties").get(key,str(default).lower()))
  if not isinstance(value,bool): return jsonify(error=f"{field} must be true or false."),400
  updates[key]=str(value).lower()
 updates["server-port"]=str(meta_updates["port"])
 updates["motd"]=name
 meta_updates["port"]=meta_updates["port"]; meta_updates["bedrock_port"]=meta_updates["bedrock_port"]
 prop_path=p/"server.properties"; lines=prop_path.read_text().splitlines() if prop_path.exists() else []
 result=[]; seen=set()
 for line in lines:
  stripped=line.strip()
  if stripped and not stripped.startswith("#") and "=" in line:
   key=line.split("=",1)[0].strip()
   if key in updates:
    if key not in seen: result.append(f"{key}={updates[key]}"); seen.add(key)
    continue
  result.append(line)
 for key,value in updates.items():
  if key not in seen: result.append(f"{key}={value}")
 tmp=prop_path.with_name("server.properties.tmp"); tmp.write_text("\n".join(result)+"\n"); tmp.replace(prop_path)
 m.update(meta_updates)
 tmp=p/f"blockpilot.json.{os.getpid()}.{threading.get_ident()}.tmp"
 tmp.write_text(json.dumps(m,indent=2)); tmp.replace(p/"blockpilot.json")
 return jsonify(ok=True,message="Settings saved. Changes take effect the next time Paper starts.",settings=updates)

@app.get("/api/worlds/<slug>/players")
def list_players(slug):
 try: meta(slug)
 except Exception: return jsonify(error="World not found."),404
 online=PLAYERS.get(slug,set()); history=PLAYER_HISTORY.get(slug,{})
 out=[]
 for name,details in history.items():
  out.append({"name":name,"online":name in online,"first_seen":details.get("first_seen"),"last_seen":details.get("last_seen")})
 return jsonify(players=sorted(out,key=lambda x:(not x["online"],x["name"].lower())),available=alive(PAPER,slug))

@app.post("/api/worlds/<slug>/players/refresh")
def refresh_players(slug):
 try: meta(slug)
 except Exception: return jsonify(error="World not found."),404
 p=PAPER.get(slug)
 if not p or p.poll() is not None: return jsonify(error="Paper is not running."),409
 if p.stdin is None: return jsonify(error="Console access is unavailable after a BlockPilot restart. Restart this instance to refresh its player list."),409
 p.stdin.write("list\n"); p.stdin.flush()
 return jsonify(ok=True,message="Player list refresh requested.")

@app.post("/api/worlds/<slug>/players/action")
def player_action(slug):
 try: meta(slug)
 except Exception: return jsonify(error="World not found."),404
 p=PAPER.get(slug)
 if not p or p.poll() is not None: return jsonify(error="Paper is not running."),409
 if p.stdin is None: return jsonify(error="Console access is unavailable after a BlockPilot restart. Restart this instance before sending player actions."),409
 d=request.get_json(silent=True) or {}; action=str(d.get("action","")); player=str(d.get("player",""))
 if not PLAYER_NAME.fullmatch(player): return jsonify(error="Invalid player name. Use the exact Paper name, including a Floodgate + prefix if present."),400
 reason=str(d.get("reason","BlockPilot action")).strip()
 if not reason or len(reason)>120 or any(c in reason for c in "\r\n\0"): return jsonify(error="Reason must be 1–120 characters on one line."),400
 commands={
  "kick":f"kick {player} {reason}",
  "ban":f"ban {player} {reason}",
  "unban":f"pardon {player}",
  "whitelist_add":f"whitelist add {player}",
  "whitelist_remove":f"whitelist remove {player}",
  "op":f"op {player}",
  "deop":f"deop {player}",
  "heal":f"effect give {player} minecraft:instant_health 1 255 true",
  "feed":f"effect give {player} minecraft:saturation 1 255 true",
  "kill":f"kill {player}",
  "clear_inventory":f"clear {player}"
 }
 if action=="gamemode":
  mode=str(d.get("gamemode",""))
  if mode not in ("survival","creative","adventure","spectator"): return jsonify(error="Invalid game mode."),400
  commands[action]=f"gamemode {mode} {player}"
 if action=="private_message":
  message=str(d.get("message",""))
  if not message or len(message)>200 or any(c in message for c in "\r\n\0"): return jsonify(error="Message must be 1–200 characters on one line."),400
  commands[action]=f"tell {player} {message}"
 if action in ("kill","clear_inventory") and d.get("confirm")!=action+":"+player:
  return jsonify(error=f"Confirmation required: {action}:{player}"),400
 command=commands.get(action)
 if not command: return jsonify(error="Unsupported player action."),400
 p.stdin.write(command+"\n"); p.stdin.flush()
 return jsonify(ok=True,message="Command sent. Check the Paper console to verify the server accepted it.",command=command)

@app.get("/api/worlds/<slug>/logs")
def logs(slug):
 try: folder(slug)
 except Exception: return jsonify(error="Invalid world ID."),400
 return jsonify(paper=LOGS.get(slug,{}).get("paper",[])[-300:],bridge=LOGS.get(slug,{}).get("bridge",[])[-300:])
@app.get("/api/worlds/<slug>/plugins")
def list_plugins(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 out=[]
 for f in (p/"plugins").glob("*"):
  if f.suffix.lower()!=".jar" or not f.is_file() or f.is_symlink(): continue
  try:
   st=f.stat(); out.append({"name":f.name,"size":st.st_size,"modified":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(st.st_mtime))})
  except OSError: continue
 return jsonify(plugins=sorted(out,key=lambda x:x["name"].lower()))

@app.post("/api/worlds/<slug>/plugins")
def plugins(slug):
 import zipfile
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop Paper and EduGeyser before installing plugins."),409
 f=request.files.get("file")
 if not f or not f.filename or not PLUGIN_FILE.fullmatch(f.filename) or Path(f.filename).name!=f.filename: return jsonify(error="Choose a plugin JAR with a simple filename (letters, numbers, dot, _ or -)."),400
 if request.content_length and request.content_length>105*1024*1024: return jsonify(error="Plugin upload exceeds the 100 MB limit."),413
 dest=p/"plugins"; dest.mkdir(exist_ok=True); target=dest/f.filename
 if target.exists(): return jsonify(error="File already exists; refusing to overwrite."),409
 tmp=dest/(f.filename+".upload")
 try:
  f.save(tmp)
  if tmp.stat().st_size>100*1024*1024: return jsonify(error="Plugin JAR exceeds the 100 MB upload limit."),413
  with zipfile.ZipFile(tmp) as jar:
   names=set(jar.namelist()); descriptor=next((name for name in ("paper-plugin.yml","plugin.yml") if name in names),None)
   if not descriptor: return jsonify(error="This JAR has no plugin.yml or paper-plugin.yml descriptor; it is not recognized as a Paper plugin."),400
   if jar.getinfo(descriptor).file_size>1024*1024: return jsonify(error="Plugin descriptor exceeds the 1 MB safety limit."),400
   data=yaml.safe_load(jar.read(descriptor))
   if not isinstance(data,dict) or not data.get("name") or not data.get("main") or not data.get("version"):
    return jsonify(error="Plugin descriptor must contain name, main and version fields."),400
  tmp.replace(target)
 except (zipfile.BadZipFile,RuntimeError,KeyError,yaml.YAMLError): return jsonify(error="The uploaded JAR or its plugin descriptor is invalid."),400
 except OSError as e: return jsonify(error=f"Plugin upload failed: {e}"),500
 finally: tmp.unlink(missing_ok=True)
 return jsonify(ok=True,message="Plugin uploaded. It will execute with Minecraft server permissions after the next start. Verify its source and compatibility first.")

@app.delete("/api/worlds/<slug>/plugins/<filename>")
def delete_plugin(slug,filename):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop Paper and EduGeyser before removing plugins."),409
 if not PLUGIN_FILE.fullmatch(filename): return jsonify(error="Invalid plugin filename."),400
 target=(p/"plugins"/filename).resolve()
 if target.parent!=(p/"plugins").resolve() or not target.is_file(): return jsonify(error="Plugin not found."),404
 if (request.get_json(silent=True) or {}).get("confirm")!=filename: return jsonify(error="Confirmation mismatch."),400
 target.unlink()
 return jsonify(ok=True)
@app.delete("/api/worlds/<slug>")
def delete(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop the world before deleting."),409
 if (request.get_json(silent=True) or {}).get("confirm")!=slug: return jsonify(error="Confirmation mismatch."),400
 shutil.rmtree(p); LOGS.pop(slug,None); return jsonify(ok=True)
def backup_folder(slug):
 if not SLUG.fullmatch(slug): raise ValueError()
 base=(BACKUPS/slug).resolve()
 if base.parent!=BACKUPS.resolve(): raise ValueError()
 base.mkdir(parents=True,exist_ok=True)
 return base

def backup_file(slug,backup_id):
 if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}",str(backup_id)): raise ValueError()
 base=backup_folder(slug); target=(base/(backup_id+".zip")).resolve()
 if target.parent!=base: raise ValueError()
 return target

def make_backup(slug,p):
 import zipfile
 backup_id=time.strftime("%Y%m%dT%H%M%SZ",time.gmtime())+"-"+secrets.token_hex(4)
 target=backup_file(slug,backup_id); tmp=target.with_suffix(".zip.tmp")
 try:
  with zipfile.ZipFile(tmp,"w",zipfile.ZIP_DEFLATED,compresslevel=3) as z:
   for f in p.rglob("*"):
    if not f.is_file(): continue
    rel=f.relative_to(p)
    # Backups deliberately omit credentials and manager lifecycle metadata.
    if rel.name.lower()=="key.pem" or rel.as_posix() in ("blockpilot.json","eula.txt") or rel.name.endswith(".upload"): continue
    z.write(f,rel.as_posix())
  tmp.replace(target)
 except Exception:
  tmp.unlink(missing_ok=True)
  raise
 stat=target.stat()
 return {"id":backup_id,"size":stat.st_size,"created":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(stat.st_mtime))}

@app.get("/api/worlds/<slug>/backups")
def list_backups(slug):
 try: meta(slug); folder=backup_folder(slug)
 except Exception: return jsonify(error="World not found."),404
 out=[]
 for f in folder.glob("*.zip"):
  try:
   backup_id=f.stem
   if not re.fullmatch(r"[0-9]{8}T[0-9]{6}Z-[a-f0-9]{8}",backup_id): continue
   st=f.stat(); out.append({"id":backup_id,"size":st.st_size,"created":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime(st.st_mtime))})
  except OSError: continue
 return jsonify(backups=sorted(out,key=lambda x:x["created"],reverse=True))

@app.post("/api/worlds/<slug>/backups")
def create_backup(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop Paper and EduGeyser before creating a backup. Offline backups prevent copying a changing world."),409
 try: result=make_backup(slug,p)
 except OSError as e: return jsonify(error=f"Backup could not be written: {e}"),507
 except Exception: return jsonify(error="Backup failed. Check BlockPilot service logs."),500
 return jsonify(ok=True,backup=result),201

@app.get("/api/worlds/<slug>/backups/<backup_id>/download")
def download_backup(slug,backup_id):
 try: meta(slug); f=backup_file(slug,backup_id)
 except Exception: return jsonify(error="Backup not found."),404
 if not f.is_file(): return jsonify(error="Backup not found."),404
 return send_file(f,mimetype="application/zip",as_attachment=True,download_name=slug+"-"+backup_id+".zip")

@app.delete("/api/worlds/<slug>/backups/<backup_id>")
def delete_backup(slug,backup_id):
 try: meta(slug); f=backup_file(slug,backup_id)
 except Exception: return jsonify(error="Backup not found."),404
 if not f.is_file(): return jsonify(error="Backup not found."),404
 if (request.get_json(silent=True) or {}).get("confirm")!=backup_id: return jsonify(error="Confirmation mismatch."),400
 f.unlink()
 return jsonify(ok=True)

@app.post("/api/worlds/<slug>/backups/<backup_id>/restore")
def restore_backup(slug,backup_id):
 import zipfile,stat
 try: p,m=meta(slug); archive=backup_file(slug,backup_id)
 except Exception: return jsonify(error="World or backup not found."),404
 if not archive.is_file(): return jsonify(error="Backup not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop Paper and EduGeyser before restoring a backup."),409
 if (request.get_json(silent=True) or {}).get("confirm")!="restore:"+backup_id: return jsonify(error="Restore confirmation mismatch."),400
 stage=None; old=None
 try:
  # Create a rollback point before replacing any instance files.
  safety=make_backup(slug,p)
  stage=Path(tempfile.mkdtemp(prefix=".restore-"+slug+"-",dir=WORLDS))
  shutil.copy2(p/"blockpilot.json",stage/"blockpilot.json")
  if (p/"eula.txt").exists(): shutil.copy2(p/"eula.txt",stage/"eula.txt")
  # Keep private Floodgate keys out of archives but preserve the currently installed keys.
  for key in p.rglob("key.pem"):
   if key.is_file():
    dest=stage/key.relative_to(p); dest.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(key,dest)
  with zipfile.ZipFile(archive,"r") as z:
   infos=z.infolist()
   if len(infos)>250000: raise ValueError("Backup contains too many entries.")
   total=0
   for info in infos:
    rel=PurePosixPath(info.filename)
    if rel.is_absolute() or ".." in rel.parts or "\\" in info.filename: raise ValueError("Unsafe path in backup.")
    if not rel.parts: continue
    if rel.as_posix() in ("blockpilot.json","eula.txt") or rel.name.lower()=="key.pem": raise ValueError("Backup contains protected metadata or a private key.")
    mode=(info.external_attr>>16)&0o170000
    if mode==stat.S_IFLNK: raise ValueError("Symbolic links are not allowed in backups.")
    total+=info.file_size
    if total>512*1024*1024*1024: raise ValueError("Backup expands beyond the 512 GiB safety limit.")
   z.extractall(stage)
  old=WORLDS/(".rollback-"+slug+"-"+secrets.token_hex(4))
  os.replace(p,old)
  try: os.replace(stage,p); stage=None
  except Exception: os.replace(old,p); old=None; raise
  shutil.rmtree(old); old=None
  return jsonify(ok=True,message="Backup restored. A safety backup was created first.",safety_backup=safety)
 except (zipfile.BadZipFile,ValueError,OSError) as e:
  return jsonify(error=f"Restore failed safely: {e}"),400
 except Exception:
  return jsonify(error="Restore failed. The original instance directory was preserved where possible."),500
 finally:
  if stage and stage.exists(): shutil.rmtree(stage,ignore_errors=True)
  if old and old.exists() and not p.exists(): os.replace(old,p)

@app.get("/api/worlds/<slug>/download")
def download(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 import io,zipfile
 b=io.BytesIO()
 # Floodgate's key.pem is a private authentication secret, not world data.
 # Never include it in a downloadable world archive.
 with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
  for f in p.rglob("*"):
   if not f.is_file() or f.name.lower()=="key.pem" or f.name.endswith(".upload"): continue
   z.write(f,f.relative_to(p.parent))
 b.seek(0); return send_file(b,mimetype="application/zip",as_attachment=True,download_name=slug+".zip")
def shutdown_all():
 """Gracefully stop managed child processes when BlockPilot itself exits."""
 with LOCK:
  for slug,proc in list(BRIDGE.items()):
   if proc and proc.poll() is None:
    try:
     proc.send_signal(signal.SIGINT)
     proc.wait(timeout=10)
    except Exception:
     try:
      proc.terminate(); proc.wait(timeout=5)
     except Exception:
      try: proc.kill()
      except Exception: pass
   BRIDGE.pop(slug,None)
  for slug,proc in list(PAPER.items()):
   if proc and proc.poll() is None:
    try:
     if proc.stdin is not None: proc.stdin.write("stop\n"); proc.stdin.flush()
     else: proc.send_signal(signal.SIGINT)
     proc.wait(timeout=30)
    except Exception:
     try:
      proc.terminate(); proc.wait(timeout=5)
     except Exception:
      try: proc.kill()
      except Exception: pass
   PAPER.pop(slug,None)

def _handle_shutdown(signum,frame):
 shutdown_all()
 raise SystemExit(0)

@app.post("/api/worlds/<slug>/bridge/start")
def bridge_start(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if not alive(PAPER,slug): return jsonify(error="Start Paper first."),409
 try:
  with socket.create_connection(("127.0.0.1",m["port"]),timeout=1): pass
 except OSError: return jsonify(error="Paper is not accepting local connections yet."),409
 if alive(BRIDGE,slug): return jsonify(error="EduGeyser is already running."),409
 launch_bridge(slug)
 if not alive(BRIDGE,slug): return jsonify(error="EduGeyser could not start. Check the bridge console logs and uploaded config."),409
 return jsonify(ok=True,message="EduGeyser started.")
recover_processes()

if __name__=="__main__":
 import atexit
 atexit.register(shutdown_all)
 signal.signal(signal.SIGTERM,_handle_shutdown)
 signal.signal(signal.SIGINT,_handle_shutdown)
 bind_host=str(CFG.get("listen_host","0.0.0.0")).strip()
 if not bind_host: raise SystemExit("Invalid listen_host in config.json")
 try: app.run(host=bind_host,port=int(os.environ.get("BLOCKPILOT_PORT","8765")),threaded=True)
 finally: shutdown_all()
