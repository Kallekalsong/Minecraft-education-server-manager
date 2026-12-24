#!/usr/bin/env python3
import json,os,re,secrets,shutil,socket,subprocess,threading,time
from pathlib import Path
from flask import Flask,request,jsonify,send_from_directory,send_file
ROOT=Path(os.environ.get("BLOCKPILOT_HOME","/var/lib/blockpilot")).resolve(); WORLDS=ROOT/"worlds"; JARS=ROOT/"jars"; CFGFILE=ROOT/"config.json"; WEB=Path(__file__).parent/"web"
for p in (ROOT,WORLDS,JARS): p.mkdir(parents=True,exist_ok=True)
if not CFGFILE.exists(): CFGFILE.write_text(json.dumps({"token":secrets.token_urlsafe(32)},indent=2))
CFG=json.loads(CFGFILE.read_text()); app=Flask(__name__,static_folder=None); app.config["MAX_CONTENT_LENGTH"]=512*1024*1024
LOCK=threading.RLock(); PROCS={}; LOGS={}; NAME=re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _-]{0,31}$"); SLUG=re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
@app.before_request
def auth():
 if request.path.startswith("/api/") and request.path!="/api/health":
  if not secrets.compare_digest(request.headers.get("X-BlockPilot-Token",""),CFG["token"]): return jsonify(error="Unauthorized. Enter the installer access token."),401
@app.get("/")
def index(): return send_from_directory(WEB,"index.html")
@app.get("/<path:p>")
def static(p): return send_from_directory(WEB,p)
@app.get("/api/health")
def health(): return jsonify(ok=True,version="0.1.0")
def folder(slug):
 if not SLUG.fullmatch(slug): raise ValueError()
 p=(WORLDS/slug).resolve()
 if p.parent!=WORLDS.resolve(): raise ValueError()
 return p
def meta(slug):
 p=folder(slug); f=p/"blockpilot.json"
 if not f.exists(): raise FileNotFoundError()
 return p,json.loads(f.read_text())
def isrunning(slug):
 p=PROCS.get(slug); return bool(p and p.poll() is None)
def worlds():
 out=[]
 for f in WORLDS.glob("*/blockpilot.json"):
  try:
   d=json.loads(f.read_text()); p=PROCS.get(f.parent.name)
   out.append({**d,"id":f.parent.name,"running":bool(p and p.poll() is None)})
  except Exception: pass
 return sorted(out,key=lambda x:x.get("created",""))
def addlog(slug,line):
 with LOCK:
  LOGS.setdefault(slug,[]).append(time.strftime("%H:%M:%S")+"  "+line.rstrip()); LOGS[slug]=LOGS[slug][-500:]
def pump(slug,p):
 try:
  for line in iter(p.stdout.readline,""): addlog(slug,line)
 finally: addlog(slug,"Server process exited.")
@app.get("/api/worlds")
def listworlds(): return jsonify(worlds=worlds(),paper_jar=(JARS/"paper.jar").is_file())
@app.post("/api/worlds")
def create():
 d=request.get_json(silent=True) or {}; name=str(d.get("name","")).strip()
 if not NAME.fullmatch(name): return jsonify(error="World name: 1–32 letters, numbers, spaces, _ or -."),400
 try: port=int(d.get("port",25565))
 except Exception: return jsonify(error="Port must be numeric."),400
 if not 1024<=port<=65535 or any(w["port"]==port for w in worlds()): return jsonify(error="Port is invalid or already assigned."),409
 slug=re.sub(r"[^a-z0-9]+","-",name.lower()).strip("-") or "world"; base=slug; i=2
 while (WORLDS/slug).exists(): slug=f"{base}-{i}"; i+=1
 p=folder(slug); p.mkdir(mode=0o750)
 gm=d.get("gamemode") if d.get("gamemode") in ("survival","creative","adventure","spectator") else "survival"
 diff=d.get("difficulty") if d.get("difficulty") in ("peaceful","easy","normal","hard") else "normal"
 seed=str(d.get("seed",""))[:64]
 m={"name":name,"port":port,"gamemode":gm,"difficulty":diff,"seed":seed,"created":time.strftime("%Y-%m-%dT%H:%M:%SZ",time.gmtime()),"eula_accepted":False}
 (p/"blockpilot.json").write_text(json.dumps(m,indent=2)); (p/"eula.txt").write_text("eula=false\n")
 (p/"server.properties").write_text("\n".join(["# BlockPilot",f"server-port={port}","server-ip=",f"motd={name}","online-mode=true","enable-command-block=true",f"gamemode={gm}",f"difficulty={diff}","level-name=world",f"level-seed={seed}","view-distance=8","simulation-distance=6","max-players=20"])+"\n")
 return jsonify(ok=True,world={**m,"id":slug,"running":False}),201
@app.post("/api/jar")
def uploadjar():
 f=request.files.get("file")
 if not f or f.filename!="paper.jar": return jsonify(error="Choose a compatible server JAR renamed to paper.jar."),400
 if any(isrunning(w["id"]) for w in worlds()): return jsonify(error="Stop all worlds before replacing Paper."),409
 tmp=JARS/"paper.jar.tmp"; f.save(tmp)
 if tmp.stat().st_size<1000000: tmp.unlink(missing_ok=True); return jsonify(error="File is too small to be a Paper server JAR."),400
 tmp.replace(JARS/"paper.jar"); return jsonify(ok=True,message="Paper JAR uploaded.")
@app.post("/api/worlds/<slug>/eula")
def eula(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if (request.get_json(silent=True) or {}).get("accepted") is not True: return jsonify(error="Explicit EULA acceptance is required."),400
 m["eula_accepted"]=True; (p/"blockpilot.json").write_text(json.dumps(m,indent=2)); (p/"eula.txt").write_text("eula=true\n")
 return jsonify(ok=True)
@app.post("/api/worlds/<slug>/start")
def start(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 with LOCK:
  if isrunning(slug): return jsonify(error="Already running."),409
  jar=JARS/"paper.jar"
  if not jar.exists(): return jsonify(error="Upload paper.jar in Settings first."),409
  if not m.get("eula_accepted") or (p/"eula.txt").read_text().strip()!="eula=true": return jsonify(error="Accept the Minecraft EULA for this world first."),409
  try:
   with socket.socket() as s: s.bind(("0.0.0.0",m["port"]))
  except OSError: return jsonify(error=f"Port {m['port']} is already in use."),409
  try: proc=subprocess.Popen([os.environ.get("BLOCKPILOT_JAVA","java"),"-Xms1G","-Xmx2G","-jar",str(jar),"--nogui"],cwd=p,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,start_new_session=True)
  except FileNotFoundError: return jsonify(error="Java not found. Install a version compatible with your Paper build."),409
  PROCS[slug]=proc; threading.Thread(target=pump,args=(slug,proc),daemon=True).start(); addlog(slug,"Started by BlockPilot.")
 return jsonify(ok=True,message="World starting.")
@app.post("/api/worlds/<slug>/stop")
def stop(slug):
 with LOCK:
  p=PROCS.get(slug)
  if not p or p.poll() is not None: return jsonify(error="Not running under BlockPilot."),409
  try: p.stdin.write("stop\n"); p.stdin.flush()
  except Exception as e: return jsonify(error=str(e)),500
 return jsonify(ok=True,message="Graceful stop sent; world will save.")
@app.post("/api/worlds/<slug>/command")
def command(slug):
 cmd=str((request.get_json(silent=True) or {}).get("command","")).strip()
 if not cmd or len(cmd)>300 or any(c in cmd for c in "\r\n\0"): return jsonify(error="Enter one command (max 300 characters)."),400
 p=PROCS.get(slug)
 if not p or p.poll() is not None: return jsonify(error="World is not running."),409
 p.stdin.write(cmd+"\n"); p.stdin.flush(); return jsonify(ok=True)
@app.get("/api/worlds/<slug>/logs")
def logs(slug):
 try: folder(slug)
 except Exception: return jsonify(error="Invalid world ID."),400
 return jsonify(lines=LOGS.get(slug,[])[-300:])
@app.post("/api/worlds/<slug>/plugins")
def plugins(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if isrunning(slug): return jsonify(error="Stop world before installing plugins."),409
 f=request.files.get("file")
 if not f or not f.filename or Path(f.filename).name!=f.filename or not f.filename.endswith(".jar"): return jsonify(error="Choose a .jar plugin."),400
 dest=p/"plugins"; dest.mkdir(exist_ok=True); target=dest/f.filename
 if target.exists(): return jsonify(error="File already exists; refusing to overwrite."),409
 f.save(target); return jsonify(ok=True,message="Plugin uploaded.")
@app.delete("/api/worlds/<slug>")
def delete(slug):
 try: p,m=meta(slug)
 except Exception: return jsonify(error="World not found."),404
 if isrunning(slug): return jsonify(error="Stop world before deleting."),409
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
if __name__=="__main__": app.run(host="0.0.0.0",port=int(os.environ.get("BLOCKPILOT_PORT","8765")),threaded=True)
