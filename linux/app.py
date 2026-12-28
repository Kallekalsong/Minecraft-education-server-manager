#!/usr/bin/env python3
"""BlockPilot Linux: hosted multi-world Paper + EduGeyser manager."""
import json,os,re,secrets,shutil,socket,subprocess,threading,time,signal,hashlib,urllib.request,urllib.error,tempfile
from pathlib import Path
import yaml
from flask import Flask,request,jsonify,send_from_directory,send_file,session
ROOT=Path(os.environ.get("BLOCKPILOT_HOME","/var/lib/blockpilot")).resolve(); WORLDS=ROOT/"worlds"; JARS=ROOT/"jars"; WEB=Path(__file__).parent/"web"
for p in (ROOT,WORLDS,JARS): p.mkdir(parents=True,exist_ok=True); p.chmod(0o750)
AUTHFILE=ROOT/"auth.json"; KEYFILE=ROOT/"session.key"; SETUPFILE=ROOT/"setup.key"
def create_private_file(path,value):
 try: fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_NOFOLLOW",0),0o600)
 except FileExistsError: return
 with os.fdopen(fd,"w") as f: f.write(value); f.flush(); os.fsync(f.fileno())
create_private_file(KEYFILE,secrets.token_hex(32))
KEYFILE.chmod(0o600)
if not AUTHFILE.exists(): create_private_file(SETUPFILE,secrets.token_urlsafe(32))
if SETUPFILE.exists(): SETUPFILE.chmod(0o600)
if AUTHFILE.exists(): AUTHFILE.chmod(0o600)
app=Flask(__name__,static_folder=None); app.secret_key=KEYFILE.read_text().strip()
if len(app.secret_key)<64: raise RuntimeError("BlockPilot session key is invalid; preserve a 64-character session.key.")
app.config.update(MAX_CONTENT_LENGTH=512*1024*1024,SESSION_COOKIE_HTTPONLY=True,SESSION_COOKIE_SAMESITE="Strict",SESSION_COOKIE_SECURE=os.environ.get("BLOCKPILOT_COOKIE_SECURE","0")=="1",PERMANENT_SESSION_LIFETIME=43200,SESSION_REFRESH_EACH_REQUEST=False,SESSION_COOKIE_NAME="blockpilot_session")
LOCK=threading.RLock(); AUTH_LOCK=threading.Lock(); LOGIN_LOCK=threading.Lock(); LOGIN_ATTEMPTS={}; PAPER={}; BRIDGE={}; LOGS={}; STARTING=set()
NAME=re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,31}$"); SLUG=re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$"); USERNAME=re.compile(r"^[A-Za-z0-9_.-]{3,32}$")
def account():
 try: data=json.loads(AUTHFILE.read_text())
 except FileNotFoundError: return None
 if not isinstance(data,dict) or not isinstance(data.get("username"),str) or not isinstance(data.get("password_hash"),str):
  raise RuntimeError("Administrator account file is invalid. Restore auth.json from backup or use the documented local recovery procedure.")
 if not isinstance(data.get("session_version"),str) or len(data["session_version"])<32:
  data["session_version"]=secrets.token_urlsafe(32)
  save_account(data)
 return data
def session_valid(data):
 return bool(data and session.get("username")==data.get("username") and secrets.compare_digest(session.get("session_version",""),data.get("session_version","")))
def setup_code_valid(value):
 try: expected=SETUPFILE.read_text().strip()
 except FileNotFoundError: return False
 return bool(expected and isinstance(value,str) and len(value)==len(expected) and secrets.compare_digest(value,expected))
def save_account(data):
 tmp=ROOT/(".auth-"+secrets.token_hex(8)+".tmp")
 try:
  create_private_file(tmp,json.dumps(data,indent=2))
  os.replace(tmp,AUTHFILE)
 finally: tmp.unlink(missing_ok=True)
@app.after_request
def security_headers(response):
 response.headers["X-Content-Type-Options"]="nosniff"
 response.headers["X-Frame-Options"]="DENY"
 response.headers["Referrer-Policy"]="strict-origin-when-cross-origin"
 response.headers["Permissions-Policy"]="camera=(), microphone=(), geolocation=()"
 response.headers["Content-Security-Policy"]="default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
 if request.path.startswith("/api/"): response.headers["Cache-Control"]="no-store"
 if app.config["SESSION_COOKIE_SECURE"]: response.headers["Strict-Transport-Security"]="max-age=31536000"
 return response
@app.before_request
def auth():
 if not request.path.startswith("/api/") or request.path in ("/api/health","/api/auth/status","/api/auth/setup","/api/auth/login","/api/desktop/setup-code"): return None
 data=account()
 if not session_valid(data):
  session.clear()
  return jsonify(error="Please sign in to continue."),401
 if request.method in ("POST","PUT","PATCH","DELETE"):
  supplied=request.headers.get("X-CSRF-Token","")
  expected=session.get("csrf","")
  if not expected or not secrets.compare_digest(supplied,expected): return jsonify(error="Security token expired. Please sign in again."),403
@app.get("/")
def index(): return send_from_directory(WEB,"index.html")
@app.get("/<path:p>")
def static(p): return send_from_directory(WEB,p)
APP_VERSION="1.1.0"
@app.get("/api/health")
def health(): return jsonify(ok=True,version=APP_VERSION)
@app.get("/api/update/check")
def update_check():
 try:
  req=urllib.request.Request("https://api.github.com/repos/Kallekalsong/Minecraft-education-server-manager/releases/latest",headers={"Accept":"application/vnd.github+json","User-Agent":"BlockPilot/"+APP_VERSION})
  with urllib.request.urlopen(req,timeout=12) as response: release=json.loads(response.read(1024*1024))
  latest=str(release.get("tag_name","")).lstrip("v")
  def version_key(value):
   parts=value.split(".")
   if not 2<=len(parts)<=4 or any(not part.isdigit() for part in parts): return ()
   return tuple(int(part) for part in parts)
  current_key=version_key(APP_VERSION); latest_key=version_key(latest)
  available=bool(current_key and latest_key and latest_key>current_key)
  return jsonify(current=APP_VERSION,latest=latest or None,update_available=available,html_url=release.get("html_url"),message="A newer BlockPilot release is available." if available else "BlockPilot is up to date.")
 except Exception as e: return jsonify(error="Could not check BlockPilot updates: "+str(e)),502
@app.get("/desktop")
def desktop_home():
 page=Path(__file__).parent/"desktop-home.html"
 if not page.is_file(): page=Path(__file__).resolve().parents[1]/"desktop"/"home.html"
 if not page.is_file(): return jsonify(error="Desktop connection page is missing."),404
 return send_file(page)
@app.get("/api/desktop/setup-code")
def desktop_setup_code():
 if request.remote_addr not in ("127.0.0.1","::1"): return jsonify(error="Local desktop access only."),403
 if account() is not None: return jsonify(error="Administrator account already exists."),404
 try: return jsonify(setup_code=SETUPFILE.read_text(encoding="utf-8").strip())
 except OSError: return jsonify(error="First-run setup code is unavailable."),404
@app.get("/api/auth/status")
def auth_status():
 data=account()
 if data is not None and session.get("username")!=data.get("username"): session.clear()
 valid=session_valid(data)
 if not valid: session.clear()
 return jsonify(setup_required=data is None,authenticated=valid,username=session.get("username") if valid else None,csrf=session.get("csrf") if valid else None)
@app.post("/api/auth/setup")
def auth_setup():
 with AUTH_LOCK:
  if account() is not None: return jsonify(error="Administrator account already exists. Sign in instead."),409
  d=request.get_json(silent=True)
  d=d if isinstance(d,dict) else {}
  if not setup_code_valid(d.get("setup_code")): return jsonify(error="Invalid one-time setup code."),403
  username=str(d.get("username","")).strip(); password=d.get("password","")
  if len(username)>32 or not USERNAME.fullmatch(username): return jsonify(error="Username must be 3–32 characters: letters, numbers, dot, underscore or hyphen."),400
  if not isinstance(password,str) or len(password)<12 or len(password)>256: return jsonify(error="Password must be at least 12 characters."),400
  from werkzeug.security import generate_password_hash
  data={"username":username,"password_hash":generate_password_hash(password,method="scrypt"),"session_version":secrets.token_urlsafe(32)}
  save_account(data)
  SETUPFILE.unlink(missing_ok=True)
  session.clear(); session.permanent=True; session["username"]=username; session["session_version"]=data["session_version"]; session["csrf"]=secrets.token_urlsafe(32)
  return jsonify(ok=True,username=username,csrf=session["csrf"])
@app.post("/api/auth/login")
def auth_login():
 ip=request.remote_addr or "unknown"; now=time.time()
 d=request.get_json(silent=True); d=d if isinstance(d,dict) else {}; username=str(d.get("username","")).strip(); password=d.get("password","")
 with LOGIN_LOCK:
  if len(LOGIN_ATTEMPTS)>4096: LOGIN_ATTEMPTS.clear()
  attempts=[t for t in LOGIN_ATTEMPTS.get(ip,[]) if now-t<900]
  if len(attempts)>=5: return jsonify(error="Too many sign-in attempts. Try again in 15 minutes."),429
  attempts.append(now); LOGIN_ATTEMPTS[ip]=attempts
 data=account()
 from werkzeug.security import check_password_hash
 try: valid=bool(data and USERNAME.fullmatch(username) and isinstance(password,str) and len(password)<=256 and secrets.compare_digest(username,data.get("username","")) and check_password_hash(data.get("password_hash",""),password))
 except (ValueError,TypeError): valid=False
 if not valid: return jsonify(error="Incorrect username or password."),401
 with LOGIN_LOCK: LOGIN_ATTEMPTS.pop(ip,None)
 session.clear(); session.permanent=True; session["username"]=data["username"]; session["session_version"]=data["session_version"]; session["csrf"]=secrets.token_urlsafe(32)
 return jsonify(ok=True,username=session["username"],csrf=session["csrf"])
@app.post("/api/auth/logout")
def auth_logout():
 data=account()
 if data:
  data["session_version"]=secrets.token_urlsafe(32)
  save_account(data)
 session.clear(); return jsonify(ok=True)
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
def worlds():
 out=[]
 for f in WORLDS.glob("*/blockpilot.json"):
  try:
   d=json.loads(f.read_text()); slug=f.parent.name; root=f.parent
   forge=d.get("type")=="forge" or (root/"run.sh").is_file()
   out.append({**d,"id":slug,"server_type":"forge" if forge else "paper","running":alive(PAPER,slug),"bridge_running":alive(BRIDGE,slug)})
  except Exception: pass
 return sorted(out,key=lambda x:x.get("created",""))
def addlog(slug,line,bridge=False):
 stamp=time.strftime("%Y-%m-%d %H:%M:%S")
 entry=stamp+"  "+line.rstrip()
 with LOCK:
  bucket=LOGS.setdefault(slug,{"paper":[],"bridge":[]})["bridge" if bridge else "paper"]
  bucket.append(time.strftime("%H:%M:%S")+"  "+line.rstrip()); del bucket[:-500]
  try:
   root=folder(slug); logdir=root/"logs"; logdir.mkdir(exist_ok=True)
   logfile=logdir/("bridge.log" if bridge else "server.log")
   if logfile.exists() and logfile.stat().st_size>5*1024*1024:
    rotated=logfile.with_suffix(logfile.suffix+".1")
    rotated.unlink(missing_ok=True); os.replace(logfile,rotated)
   with logfile.open("a",encoding="utf-8") as stream:
    stream.write(entry+"\\n")
  except (OSError,ValueError):
   pass
def pump(slug,p,bridge=False):
 try:
  for line in iter(p.stdout.readline,""): addlog(slug,line,bridge)
 finally: addlog(slug,"Process exited.",bridge)
def port_free(port,udp=False,host="127.0.0.1"):
 with socket.socket(socket.AF_INET,socket.SOCK_DGRAM if udp else socket.SOCK_STREAM) as s:
  try: s.bind((host,int(port))); return True
  except OSError: return False
def assets_state():
 return {"paper":(JARS/"paper.jar").is_file(),"edugeyser":(JARS/"EduGeyser-Standalone.jar").is_file(),"key":(JARS/"key.pem").is_file(),"config":(JARS/"edugeyser-config.yml").is_file()}
PAPER_API="https://fill.papermc.io/v3"
PAPER_UA="BlockPilot/0.4.0 (https://github.com/Kallekalsong/Minecraft-education-server-manager)"
def paper_json(url):
 req=urllib.request.Request(url,headers={"User-Agent":PAPER_UA,"Accept":"application/json"})
 with urllib.request.urlopen(req,timeout=20) as response:
  if response.status!=200: raise RuntimeError("PaperMC returned an unexpected response.")
  return json.loads(response.read(2*1024*1024))
def paper_versions():
 data=paper_json(PAPER_API+"/projects/paper")
 groups=data.get("versions",{})
 versions=[]
 if isinstance(groups,dict):
  for group in groups.values():
   if isinstance(group,list): versions.extend(v for v in group if isinstance(v,str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",v))
 return sorted(set(versions),key=lambda v:tuple(int(x) for x in v.split(".")),reverse=True)[:40]
@app.get("/api/software/paper/versions")
def paper_version_list():
 try: return jsonify(versions=paper_versions())
 except Exception as e: return jsonify(error="Could not load Paper versions: "+str(e)),502
@app.post("/api/software/paper/install")
def paper_install():
 if any(alive(PAPER,w["id"]) or alive(BRIDGE,w["id"]) for w in worlds()):
  return jsonify(error="Stop every world before installing or replacing the shared Paper server JAR."),409
 version=str((request.get_json(silent=True) or {}).get("version","")).strip()
 if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",version): return jsonify(error="Choose a valid Minecraft version."),400
 try:
  if version not in paper_versions(): return jsonify(error="That Paper version is not currently listed by PaperMC."),400
  builds=paper_json(PAPER_API+"/projects/paper/versions/"+version+"/builds?channel=STABLE")
  if not isinstance(builds,list): raise RuntimeError("PaperMC returned invalid build metadata.")
  build=next((b for b in builds if isinstance(b,dict) and b.get("channel")=="STABLE" and isinstance(b.get("downloads"),dict) and isinstance(b["downloads"].get("server:default"),dict)),None)
  if not build: return jsonify(error="No stable Paper build is available for Minecraft "+version+"."),409
  asset=build["downloads"]["server:default"]; url=asset.get("url",""); expected=asset.get("checksums",{}).get("sha256","")
  if not isinstance(url,str) or not url.startswith("https://fill-data.papermc.io/") or not re.fullmatch(r"[a-fA-F0-9]{64}",str(expected)):
   raise RuntimeError("PaperMC download metadata failed its security checks.")
  req=urllib.request.Request(url,headers={"User-Agent":PAPER_UA,"Accept-Encoding":"identity"})
  digest=hashlib.sha256(); total=0
  fd,tmpname=tempfile.mkstemp(prefix=".paper-",suffix=".jar",dir=JARS)
  try:
   with os.fdopen(fd,"wb") as out,urllib.request.urlopen(req,timeout=60) as response:
    if response.status!=200: raise RuntimeError("PaperMC download failed.")
    while True:
     chunk=response.read(1024*1024)
     if not chunk: break
     total+=len(chunk)
     if total>250*1024*1024: raise RuntimeError("Paper download exceeded the 250 MB safety limit.")
     digest.update(chunk); out.write(chunk)
    out.flush(); os.fsync(out.fileno())
   if total<1000000 or digest.hexdigest().lower()!=expected.lower():
    raise RuntimeError("Paper JAR failed its SHA-256 verification; existing installation was left untouched.")
   target=JARS/"paper.jar"
   if target.exists():
    backup=JARS/("paper.jar.backup-"+time.strftime("%Y%m%d-%H%M%S"))
    shutil.copy2(target,backup)
   os.replace(tmpname,target)
  finally:
   Path(tmpname).unlink(missing_ok=True)
  return jsonify(ok=True,message="Installed verified Paper "+version+" build "+str(build.get("id"))+".",version=version,build=build.get("id"),sha256=expected)
 except urllib.error.HTTPError as e: return jsonify(error="PaperMC download service returned HTTP "+str(e.code)+". Try again later."),502
 except Exception as e: return jsonify(error="Paper install failed: "+str(e)),502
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
 p=folder(slug); p.mkdir(mode=0o750)
 gm=d.get("gamemode") if d.get("gamemode") in ("survival","creative","adventure","spectator") else "survival"
 diff=d.get("difficulty") if d.get("difficulty") in ("peaceful","easy","normal","hard") else "normal"
 seed=str(d.get("seed",""))[:64]
 m={"name":name,"port":port,"bedrock_port":bedport,"gamemode":gm,"difficulty":diff,"seed":seed,"created":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"eula_accepted":False}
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
 # Floodgate and EduGeyser must use the exact same key pair.
 floodgate_dir=plugins/"floodgate"
 floodgate_dir.mkdir(parents=True,exist_ok=True)
 shutil.copy2(JARS/"key.pem",floodgate_dir/"key.pem")
 cfg=yaml.safe_load((JARS/"edugeyser-config.yml").read_text())
 cfg.setdefault("java",{})["address"]="127.0.0.1"; cfg["java"]["port"]=m["port"]
 cfg.setdefault("bedrock",{})["address"]="0.0.0.0"; cfg["bedrock"]["port"]=m["bedrock_port"]
 cfg["auth-type"]="floodgate"; cfg["floodgate-key-file"]="key.pem"
 (dest/"config.yml").write_text(yaml.safe_dump(cfg,sort_keys=False,allow_unicode=True))
 try:
  proc=subprocess.Popen([os.environ.get("BLOCKPILOT_JAVA","java"),"-jar",str(dest/"EduGeyser-Standalone.jar")],cwd=dest,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,start_new_session=True)
 except Exception as e: addlog(slug,f"Could not launch EduGeyser: {e}",True); return
 BRIDGE[slug]=proc; threading.Thread(target=pump,args=(slug,proc,True),daemon=True).start(); addlog(slug,"EduGeyser bridge launched.",True)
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
 forge=m.get("type")=="forge" or (p/"run.sh").is_file()
 with LOCK:
  if alive(PAPER,slug): return jsonify(error="Server is already running."),409
  if not m.get("eula_accepted") or not (p/"eula.txt").is_file() or not any(line.strip().lower()=="eula=true" for line in (p/"eula.txt").read_text(errors="replace").splitlines()):
   return jsonify(error="Accept the Minecraft EULA for this world first."),409
  try: port=int(m["port"])
  except (KeyError,TypeError,ValueError): return jsonify(error="World Java port is missing or invalid."),409
  if not port_free(port,host="127.0.0.1"): return jsonify(error=f"Java port {port} is already in use."),409
  try:
   if forge:
    run_script=p/"run.sh"
    if not run_script.is_file(): return jsonify(error="Forge run.sh is missing from this world."),409
    run_script.write_text(run_script.read_text(errors="replace").replace("\r\n","\n").replace("\r","\n"))
    run_script.chmod(0o750)
    launch_env=os.environ.copy()
    java_home="/usr/lib/jvm/java-17-openjdk-amd64"
    if Path(java_home,"bin","java").is_file():
     launch_env["JAVA_HOME"]=java_home
     launch_env["PATH"]=java_home+"/bin:"+launch_env.get("PATH","")
    cmd=["/bin/bash","./run.sh","--nogui"]
   else:
    if not (JARS/"paper.jar").is_file(): return jsonify(error="Upload paper.jar in Settings first."),409
    cmd=[os.environ.get("BLOCKPILOT_JAVA","java"),"-Xms1G","-Xmx2G","-jar",str(JARS/"paper.jar"),"--nogui"]
    launch_env=None
   proc=subprocess.Popen(cmd,cwd=p,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,start_new_session=True,env=launch_env)
  except FileNotFoundError: return jsonify(error="Required Java runtime or Forge launcher was not found."),409
  except OSError as e: return jsonify(error=f"Could not start server: {e}"),500
  PAPER[slug]=proc
  threading.Thread(target=pump,args=(slug,proc),daemon=True).start()
  if not forge: threading.Thread(target=wait_then_bridge,args=(slug,port),daemon=True).start()
 return jsonify(ok=True,message=("Forge server starting with Java 17. Education bridge is managed separately through ViaProxy." if forge else "Paper starting. EduGeyser will start automatically when Paper is ready and bridge files are installed."),server_type="forge" if forge else "paper")
@app.post("/api/worlds/<slug>/stop")
def stop(slug):
 with LOCK:
  g=BRIDGE.get(slug)
  if g and g.poll() is None:
   try: g.send_signal(signal.SIGINT); g.wait(timeout=10)
   except Exception:
    try: g.terminate()
    except Exception: pass
  p=PAPER.get(slug)
  if not p or p.poll() is not None: return jsonify(ok=True,message="The server was already stopped.")
  try: p.stdin.write("stop\n"); p.stdin.flush()
  except Exception as e: return jsonify(error=str(e)),500
 return jsonify(ok=True,message="Education bridge stopped; server graceful save/stop sent.")
@app.post("/api/worlds/<slug>/command")
def command(slug):
 cmd=str((request.get_json(silent=True) or {}).get("command","")).strip()
 if not cmd or len(cmd)>300 or any(c in cmd for c in "\r\n\0"): return jsonify(error="Enter one command (max 300 characters)."),400
 p=PAPER.get(slug)
 if not p or p.poll() is not None: return jsonify(error="The server is not running."),409
 p.stdin.write(cmd+"\n"); p.stdin.flush(); return jsonify(ok=True)
@app.get("/api/worlds/<slug>/logs")
def logs(slug):
 try: folder(slug)
 except Exception: return jsonify(error="Invalid world ID."),400
 with LOCK:
  current=LOGS.get(slug,{"paper":[],"bridge":[]})
  result={"paper":list(current.get("paper",[]))[-300:],"bridge":list(current.get("bridge",[]))[-300:]}
 if not result["paper"] or not result["bridge"]:
  try:
   root=folder(slug)
   for key,name in (("paper","server.log"),("bridge","bridge.log")):
    if not result[key]:
     path=root/"logs"/name
     if path.is_file():
      lines=path.read_text(encoding="utf-8",errors="replace").splitlines()[-300:]
      result[key]=[line[11:] if len(line)>11 and line[4:5]=="-" else line for line in lines]
  except OSError: pass
 return jsonify(paper=result["paper"],bridge=result["bridge"])
@app.post("/api/worlds/<slug>/plugins")
def plugins(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug): return jsonify(error="Stop world before installing plugins."),409
 f=request.files.get("file")
 if not f or not f.filename or Path(f.filename).name!=f.filename or not f.filename.endswith(".jar"): return jsonify(error="Choose a .jar plugin."),400
 dest=p/"plugins"; dest.mkdir(exist_ok=True); target=dest/f.filename
 if target.exists(): return jsonify(error="File already exists; refusing to overwrite."),409
 f.save(target); return jsonify(ok=True,message="Plugin uploaded. The Floodgate plugin is required for EduGeyser authentication.")

@app.post("/api/worlds/<slug>/addons")
def import_bedrock_addon(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if m.get("type")=="forge" or (p/"run.sh").is_file():
  return jsonify(error="Bedrock add-on import is only available for Paper + EduGeyser worlds. Forge uses a different compatibility path."),409
 if alive(PAPER,slug) or alive(BRIDGE,slug):
  return jsonify(error="Stop the Paper world and Education bridge before importing add-ons."),409
 upload=request.files.get("file")
 if not upload or not upload.filename or Path(upload.filename).name!=upload.filename:
  return jsonify(error="Choose a .mcaddon or .mcpack file."),400
 suffix=Path(upload.filename).suffix.lower()
 if suffix not in (".mcaddon",".mcpack"):
  return jsonify(error="Only .mcaddon and .mcpack files are supported."),400
 import io,zipfile
 raw=upload.read(256*1024*1024+1)
 if not raw or len(raw)>256*1024*1024:
  return jsonify(error="Add-on archive must be between 1 byte and 256 MB."),413
 def inspect_pack(blob):
  try:
   with zipfile.ZipFile(io.BytesIO(blob)) as z:
    infos=z.infolist()
    if len(infos)>10000 or sum(x.file_size for x in infos)>512*1024*1024:
     raise ValueError("Archive contents exceed the safety limit.")
    candidates=[x for x in infos if x.filename.replace("\\","/").endswith("/manifest.json") or x.filename=="manifest.json"]
    if not candidates: return None
    info=min(candidates,key=lambda x:len(x.filename))
    if info.file_size>2*1024*1024: raise ValueError("Pack manifest is unexpectedly large.")
    manifest=json.loads(z.read(info).decode("utf-8-sig"))
    modules=manifest.get("modules",[])
    kinds={x.get("type") for x in modules if isinstance(x,dict)}
    header=manifest.get("header",{})
    return {"name":str(header.get("name") or "Unnamed pack")[:100],
            "uuid":str(header.get("uuid") or ""),
            "resource":"resources" in kinds,"behavior":"data" in kinds}
  except zipfile.BadZipFile: return None
  except (UnicodeDecodeError,json.JSONDecodeError,KeyError,TypeError) as e:
   raise ValueError("A pack contains an invalid manifest.") from e
 entries=[]
 if suffix==".mcpack":
  result=inspect_pack(raw)
  if result: entries.append((upload.filename,raw,result))
 else:
  try:
   with zipfile.ZipFile(io.BytesIO(raw)) as outer:
    infos=outer.infolist()
    if len(infos)>10000 or sum(x.file_size for x in infos)>512*1024*1024:
     raise ValueError("Add-on contents exceed the safety limit.")
    for info in infos:
     if not info.is_dir() and info.filename.lower().endswith(".mcpack"):
      if info.file_size>128*1024*1024: raise ValueError("An embedded pack exceeds the 128 MB safety limit.")
      blob=outer.read(info); result=inspect_pack(blob)
      if result: entries.append((Path(info.filename).name,blob,result))
  except zipfile.BadZipFile:
   return jsonify(error="The .mcaddon file is not a valid ZIP archive."),400
 if not entries: return jsonify(error="No valid Bedrock pack manifest was found in this file."),400
 resource=[x for x in entries if x[2]["resource"]]
 behavior=[x for x in entries if x[2]["behavior"]]
 packs=p/"edugeyser"/"packs"
 packs.mkdir(parents=True,exist_ok=True)
 installed=[]
 for filename,blob,info in resource:
  base=re.sub(r"[^A-Za-z0-9._-]+","-",Path(filename).stem).strip(".-_")[:60] or "resource-pack"
  target=packs/(base+".mcpack")
  if target.exists(): return jsonify(error="A resource pack named "+target.name+" is already installed. Remove or rename it before retrying."),409
  tmp=packs/("."+base+"-"+secrets.token_hex(4)+".tmp")
  try:
   with tmp.open("xb") as stream: stream.write(blob); stream.flush(); os.fsync(stream.fileno())
   os.replace(tmp,target)
  finally: tmp.unlink(missing_ok=True)
  installed.append({"name":info["name"],"file":target.name})
 return jsonify(ok=True,installed=installed,resource_packs=len(installed),
                behavior_packs_detected=len(behavior),behavior_packs_installed=0,
                message=("Installed "+str(len(installed))+" Bedrock resource pack(s) into this world's EduGeyser packs folder. Restart the Education bridge before reconnecting." if installed else "No resource pack was found to send to clients."),
                limitation=("This add-on also contains "+str(len(behavior))+" behavior pack(s). Paper/EduGeyser cannot execute Bedrock behavior packs, so helicopter gameplay is NOT installed." if behavior else "No behavior pack was detected."))

@app.delete("/api/worlds/<slug>")
def delete(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if alive(PAPER,slug) or alive(BRIDGE,slug): return jsonify(error="Stop the world before deleting."),409
 if (request.get_json(silent=True) or {}).get("confirm")!=slug: return jsonify(error="Confirmation mismatch."),400
 shutil.rmtree(p); LOGS.pop(slug,None); return jsonify(ok=True)
@app.get("/api/worlds/<slug>/download")
def download(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 import io,zipfile
 b=io.BytesIO()
 with zipfile.ZipFile(b,"w",zipfile.ZIP_DEFLATED) as z:
  for f in p.rglob("*"):
   if f.is_file(): z.write(f,f.relative_to(p.parent))
 b.seek(0); return send_file(b,mimetype="application/zip",as_attachment=True,download_name=slug+".zip")
@app.post("/api/worlds/<slug>/bridge/start")
def bridge_start(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if m.get("type")=="forge" or (p/"run.sh").is_file():
  return jsonify(error="The Paper Standalone Education bridge cannot be attached to a Forge world. Forge requires the separate ViaProxy + EduGeyser-ViaProxy integration."),409
 if not alive(PAPER,slug): return jsonify(error="Start Paper first."),409
 try:
  with socket.create_connection(("127.0.0.1",m["port"]),timeout=1): pass
 except OSError: return jsonify(error="Paper is not accepting local connections yet."),409
 if alive(BRIDGE,slug): return jsonify(error="EduGeyser is already running."),409
 launch_bridge(slug)
 if not alive(BRIDGE,slug): return jsonify(error="EduGeyser could not start. Check the bridge console logs and uploaded config."),409
 return jsonify(ok=True,message="EduGeyser started.")
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("BLOCKPILOT_PORT","8765")),threaded=True)
