import os, sys, json, secrets, threading, subprocess, time, re, hashlib, webbrowser, tempfile, shutil
from pathlib import Path
from queue import Queue, Empty
from flask import Flask, request, jsonify, send_from_directory, send_file
import requests

APP_VERSION = "1.1.0"
REPO = "Kallekalsong/Minecraft-education-server-manager"
BASE = Path(sys.executable).parent if getattr(sys, "frozen", False) else Path(__file__).parent
RESOURCE_DIR = Path(getattr(sys, "_MEIPASS", BASE))
CONFIG_FILE = BASE / "config.json"
DEFAULTS = {"server_dir": r"C:\EduMinecraft", "java": r"C:\Program Files\Eclipse Adoptium\jdk-25.0.5.10002-hotspot\bin\java.exe", "paper_jar": "paper-26.3-277.jar", "geyser_dir": r"C:\EduMinecraft\EduGeyser", "geyser_jar": "EduGeyser-Standalone.jar"}
def load_config():
    try: c=json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
    except Exception: c={}
    for k,v in DEFAULTS.items(): c.setdefault(k,v)
    c.setdefault("token", secrets.token_urlsafe(32))
    CONFIG_FILE.write_text(json.dumps(c,indent=2),encoding="utf-8")
    return c
cfg=load_config()
app=Flask(__name__, static_folder=None)
app.config["MAX_CONTENT_LENGTH"]=100*1024*1024
processes={"paper":None,"geyser":None}
logs={"paper":[],"geyser":[]}
log_sequence={"paper":0,"geyser":0}
lock=threading.RLock()
MAX_LOG=500
def addlog(which,line):
    with lock:
        log_sequence[which]+=1
        logs[which].append({"seq":log_sequence[which],"time":time.strftime("%H:%M:%S"),"text":line.rstrip()})
        del logs[which][:-MAX_LOG]
def pump(which,p):
    try:
        for line in iter(p.stdout.readline,""):
            addlog(which,line)
    finally:
        addlog(which,"Process exited.")
def alive(which):
    p=processes.get(which)
    return bool(p and p.poll() is None)
def port_open(port):
    import socket
    try:
        with socket.create_connection(("127.0.0.1",port),timeout=0.25): return True
    except OSError: return False
def udp_port_in_use(port):
    import socket
    sock=socket.socket(socket.AF_INET,socket.SOCK_DGRAM)
    try:
        sock.bind(("0.0.0.0",port))
        return False
    except OSError:
        return True
    finally:
        sock.close()
def auth():
    supplied=request.headers.get("X-Manager-Token") or request.args.get("token","")
    return secrets.compare_digest(str(supplied),str(cfg["token"]))
@app.before_request
def guard():
    if request.path.startswith("/api/") and request.path not in ("/api/health","/api/session"):
        if request.method=="OPTIONS": return ("",204)
        if not auth(): return jsonify(error="Unauthorized. Reconnect from the server PC or enter the access key from config.json."),401
@app.after_request
def cors(resp):
    origin=request.headers.get("Origin","")
    allowed=("http://127.0.0.1:8765","http://localhost:8765","https://kallekalsong.github.io")
    if origin in allowed:
        resp.headers["Access-Control-Allow-Origin"]=origin
        resp.headers["Vary"]="Origin"
        resp.headers["Access-Control-Allow-Headers"]="Content-Type, X-Manager-Token"
        resp.headers["Access-Control-Allow-Methods"]="GET, POST, OPTIONS"
    return resp
@app.get("/")
def home(): return send_from_directory(RESOURCE_DIR/"docs","index.html")
@app.get("/<path:path>")
def static_files(path): return send_from_directory(RESOURCE_DIR/"docs",path)
@app.get("/desktop")
def desktop_home(): return send_file(RESOURCE_DIR/"desktop"/"home.html")
@app.get("/api/health")
def health(): return jsonify(ok=True,version=APP_VERSION)
@app.get("/api/session")
def session():
    if request.remote_addr not in ("127.0.0.1","::1") or request.host.split(":",1)[0] not in ("127.0.0.1","localhost","[::1]"): return jsonify(error="Local session only"),403
    return jsonify(token=cfg["token"])

PAPER_API="https://fill.papermc.io/v3"
PAPER_UA="BlockPilot/1.1.0 (https://github.com/Kallekalsong/Minecraft-education-server-manager)"
def paper_api_json(url):
    response=requests.get(url,headers={"User-Agent":PAPER_UA,"Accept":"application/json"},timeout=20)
    response.raise_for_status()
    return response.json()
def paper_versions():
    data=paper_api_json(PAPER_API+"/projects/paper")
    groups=data.get("versions",{})
    versions=[v for group in groups.values() if isinstance(group,list) for v in group if isinstance(v,str) and re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",v)] if isinstance(groups,dict) else []
    return sorted(set(versions),key=lambda v:tuple(int(x) for x in v.split(".")),reverse=True)[:50]
@app.get("/api/software/paper/versions")
def paper_version_list():
    try:return jsonify(versions=paper_versions())
    except Exception as e:return jsonify(error="Could not load Paper versions: "+str(e)),502
@app.post("/api/software/paper/install")
def paper_install():
    folder=Path(cfg["server_dir"]).resolve()
    if alive("paper") or alive("geyser") or port_open(25565) or port_open(19132) or udp_port_in_use(19132):
        return jsonify(error="Stop Paper and EduGeyser completely before installing or replacing Paper."),409
    version=str((request.get_json(silent=True) or {}).get("version","")).strip()
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+){1,3}",version):return jsonify(error="Choose a valid Minecraft version."),400
    try:
        if version not in paper_versions():return jsonify(error="That Paper version is not listed by PaperMC."),400
        builds=paper_api_json(PAPER_API+"/projects/paper/versions/"+version+"/builds")
        build=next((b for b in builds if isinstance(b,dict) and b.get("channel")=="STABLE" and isinstance(b.get("downloads",{}).get("server:default"),dict)),None) if isinstance(builds,list) else None
        if not build:return jsonify(error="No stable Paper build is available for this version."),409
        asset=build["downloads"]["server:default"];url=asset.get("url","");expected=asset.get("checksums",{}).get("sha256","")
        from urllib.parse import urlparse
        if urlparse(url).scheme!="https" or urlparse(url).hostname!="fill-data.papermc.io" or not re.fullmatch(r"[a-fA-F0-9]{64}",str(expected)):
            raise RuntimeError("PaperMC download metadata failed its security checks.")
        folder.mkdir(parents=True,exist_ok=True);target=folder/"paper.jar"
        fd,tmp=tempfile.mkstemp(prefix=".paper-",suffix=".jar",dir=folder);digest=hashlib.sha256();total=0
        try:
            with os.fdopen(fd,"wb") as out:
                response=requests.get(url,headers={"User-Agent":PAPER_UA,"Accept-Encoding":"identity"},timeout=90,stream=True)
                response.raise_for_status()
                for chunk in response.iter_content(1024*1024):
                    if not chunk:continue
                    total+=len(chunk)
                    if total>250*1024*1024:raise RuntimeError("Paper download exceeded the 250 MB safety limit.")
                    digest.update(chunk);out.write(chunk)
                out.flush();os.fsync(out.fileno())
            if total<1000000 or digest.hexdigest().lower()!=expected.lower():
                raise RuntimeError("Paper JAR failed SHA-256 verification; existing installation was not changed.")
            if target.exists():
                backup=folder/("paper.jar.backup-"+time.strftime("%Y%m%d-%H%M%S"))
                shutil.copy2(target,backup)
            os.replace(tmp,target)
        finally:
            try:os.unlink(tmp)
            except FileNotFoundError:pass
        cfg["paper_jar"]="paper.jar"
        CONFIG_FILE.write_text(json.dumps(cfg,indent=2),encoding="utf-8")
        return jsonify(ok=True,message="Installed verified Paper "+version+" build "+str(build.get("id"))+".",version=version,build=build.get("id"),sha256=expected)
    except requests.RequestException as e:return jsonify(error="PaperMC download failed: "+str(e)),502
    except Exception as e:return jsonify(error="Paper install failed: "+str(e)),502


# Independent Windows world instances. Each world owns its process, logs and extensions.
world_processes={}
world_logs={}
def safe_world(slug):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}",str(slug)): return None
    root=(Path(cfg["server_dir"])/"worlds").resolve()
    path=(root/slug).resolve()
    return path if path.parent==root else None
def world_info(path):
    meta=path/"blockpilot-world.json"
    try: data=json.loads(meta.read_text(encoding="utf-8"))
    except Exception: data={}
    forge=data.get("type")=="forge" or (path/"run.bat").is_file()
    jar=data.get("jar") or next((x.name for x in path.glob("*.jar") if x.name.lower().startswith("paper")), "")
    return {"id":path.name,"name":data.get("name",path.name),"type":"forge" if forge else "paper","jar":jar}
def world_alive(slug):
    p=world_processes.get(slug)
    return bool(p and p.poll() is None)
def world_pump(slug,p):
    try:
        for line in iter(p.stdout.readline,""):
            world_logs.setdefault(slug,[]).append({"time":time.strftime("%H:%M:%S"),"text":line.rstrip()})
            del world_logs[slug][:-MAX_LOG]
    finally: world_logs.setdefault(slug,[]).append({"time":time.strftime("%H:%M:%S"),"text":"Process exited."})
@app.get("/api/worlds")
def list_worlds():
    root=Path(cfg["server_dir"])/"worlds"; root.mkdir(parents=True,exist_ok=True)
    items=[]
    # The configured legacy server remains available as the default world.
    items.append({"id":"default","name":"Default server","type":"paper","path":str(Path(cfg["server_dir"])),"running":alive("paper")})
    for path in sorted(root.iterdir()):
        if path.is_dir() and ((path/"run.bat").is_file() or list(path.glob("*.jar")) or (path/"blockpilot-world.json").is_file()):
            info=world_info(path);info.update(running=world_alive(path.name),path=str(path));items.append(info)
    return jsonify(worlds=items)
@app.post("/api/worlds")
def create_world():
    d=request.get_json(force=True);name=str(d.get("name","")).strip();kind=d.get("type","paper")
    if kind not in ("paper","forge") or not name or len(name)>48:return jsonify(error="Enter a world name and choose Paper or Forge."),400
    slug=re.sub(r"[^a-zA-Z0-9_-]+","-",name).strip("-_").lower()
    if not slug:return jsonify(error="World name must contain letters or numbers."),400
    root=Path(cfg["server_dir"])/"worlds";root.mkdir(parents=True,exist_ok=True);path=root/slug
    if path.exists():return jsonify(error="A world with that name already exists."),409
    path.mkdir()
    (path/"blockpilot-world.json").write_text(json.dumps({"name":name,"type":kind},indent=2),encoding="utf-8")
    (path/("mods" if kind=="forge" else "plugins")).mkdir()
    return jsonify(ok=True,world={"id":slug,"name":name,"type":kind,"running":False})
@app.get("/api/worlds/<slug>/files")
def list_world_files(slug):
    if slug=="default":
        path=Path(cfg["server_dir"]);kind="plugins";running=alive("paper") or port_open(25565)
    else:
        path=safe_world(slug)
        if path is None or not path.is_dir():return jsonify(error="World not found."),404
        info=world_info(path);kind="mods" if info["type"]=="forge" else "plugins";running=world_alive(slug)
    folder=path/kind;folder.mkdir(parents=True,exist_ok=True)
    return jsonify(kind=kind,files=sorted(x.name for x in folder.glob("*.jar") if x.is_file()),running=running)
@app.post("/api/worlds/<slug>/files")
def upload_world_file(slug):
    if slug=="default":
        path=Path(cfg["server_dir"]);kind="plugins";running=alive("paper") or port_open(25565)
    else:
        path=safe_world(slug)
        if path is None or not path.is_dir():return jsonify(error="World not found."),404
        info=world_info(path);kind="mods" if info["type"]=="forge" else "plugins";running=world_alive(slug)
    if running:return jsonify(error="Stop this world before changing its mods or plugins."),409
    f=request.files.get("file")
    if not f or not f.filename or Path(f.filename).name!=f.filename or not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._ -]{0,180}\\.jar",f.filename,re.I):return jsonify(error="Choose a valid .jar file."),400
    folder=path/kind;folder.mkdir(parents=True,exist_ok=True);target=folder/f.filename
    if target.exists():return jsonify(error="A file with that name already exists."),409
    f.save(target)
    if target.stat().st_size==0:target.unlink(missing_ok=True);return jsonify(error="The uploaded file is empty."),400
    return jsonify(ok=True,message=f"Added {f.filename} to this world's {kind} folder.",file=f.filename)
@app.delete("/api/worlds/<slug>/files/<filename>")
def remove_world_file(slug,filename):
    if slug=="default":
        path=Path(cfg["server_dir"]);kind="plugins";running=alive("paper") or port_open(25565)
    else:
        path=safe_world(slug)
        if path is None or not path.is_dir():return jsonify(error="World not found."),404
        info=world_info(path);kind="mods" if info["type"]=="forge" else "plugins";running=world_alive(slug)
    if running:return jsonify(error="Stop this world before changing its mods or plugins."),409
    if Path(filename).name!=filename or not filename.lower().endswith(".jar"):return jsonify(error="Invalid file name."),400
    target=path/kind/filename
    if not target.is_file():return jsonify(error="File not found."),404
    target.unlink();return jsonify(ok=True,message="Removed "+filename+".")
@app.post("/api/worlds/<slug>/start")
def start_world(slug):
    if slug=="default":return start("paper")
    path=safe_world(slug)
    if path is None or not path.is_dir():return jsonify(error="World not found."),404
    info=world_info(path)
    if world_alive(slug):return jsonify(error="World is already running."),409
    if info["type"]=="forge":
        launcher=path/"run.bat"
        if not launcher.is_file():return jsonify(error="Forge run.bat was not found in this world folder."),409
        cmd=["cmd.exe","/c","run.bat","nogui"]
    else:
        jar=path/info["jar"] if info["jar"] else None
        if not jar or not jar.is_file():return jsonify(error="No Paper server JAR found in this world folder."),409
        java=cfg["java"]
        if not Path(java).is_file():return jsonify(error="Java executable not found. Check config.json."),409
        cmd=[java,"-Xms1G","-Xmx2G","-jar",str(jar),"--nogui"]
    try:
        p=subprocess.Popen(cmd,cwd=str(path),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,creationflags=getattr(subprocess,"CREATE_NEW_PROCESS_GROUP",0))
        world_processes[slug]=p;world_logs[slug]=[]
        threading.Thread(target=world_pump,args=(slug,p),daemon=True).start()
        return jsonify(ok=True,message="Started "+info["name"]+".")
    except Exception as e:return jsonify(error="Could not start world: "+str(e)),500
@app.post("/api/worlds/<slug>/stop")
def stop_world(slug):
    if slug=="default":return stop("paper")
    p=world_processes.get(slug)
    if not p or p.poll() is not None:return jsonify(ok=True,message="World is not running.")
    try:p.stdin.write("stop\\n");p.stdin.flush();return jsonify(ok=True,message="Graceful stop sent. The world will save before closing.")
    except Exception as e:return jsonify(error=str(e)),500

@app.get("/api/status")
def status():
    with lock: return jsonify(version=APP_VERSION,paper=alive("paper"),geyser=alive("geyser"),paper_external=(not alive("paper") and port_open(25565)),geyser_external=(not alive("geyser") and (port_open(19132) or udp_port_in_use(19132))),paper_ready=port_open(25565),geyser_ready=(port_open(19132) and udp_port_in_use(19132)),players=[],logs={k:v[-100:] for k,v in logs.items()},server_dir=cfg["server_dir"])
def launch(which):
    with lock:
        if alive(which): return False,"Already running"
        if which=="paper":
            folder=Path(cfg["server_dir"]); jar=folder/cfg["paper_jar"]
            cmd=[cfg["java"],"-Xms1G","-Xmx2G","-jar",str(jar),"--nogui"]
        else:
            folder=Path(cfg["geyser_dir"]); jar=folder/cfg["geyser_jar"]
            cmd=[cfg["java"],"-jar",str(jar)]
        port=25565 if which=="paper" else 19132
        busy=port_open(port) if which=="paper" else (port_open(port) or udp_port_in_use(port))
        if busy:
            return False,f"Port {port} is already in use. Stop the server already running in another window before starting it here."
        if not Path(cmd[0]).exists(): return False,"Java executable not found. Set its path in config.json."
        if not jar.exists(): return False,f"JAR not found: {jar}"
        try:
            p=subprocess.Popen(cmd,cwd=str(folder),stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,encoding="utf-8",errors="replace",bufsize=1,creationflags=getattr(subprocess,"CREATE_NEW_PROCESS_GROUP",0))
            processes[which]=p
            threading.Thread(target=pump,args=(which,p),daemon=True).start()
            addlog(which,"Started by Minecraft Server Manager.")
            return True,"Started"
        except Exception as e: return False,str(e)
@app.post("/api/start/<which>")
def start(which):
    if which not in processes:return jsonify(error="Unknown service"),404
    ok,msg=launch(which); return (jsonify(ok=ok,message=msg),200 if ok else 409)
@app.post("/api/stop/<which>")
def stop(which):
    if which not in processes:return jsonify(error="Unknown service"),404
    with lock:
        p=processes.get(which)
        if not p or p.poll() is not None:
            external=port_open(25565) if which=="paper" else (port_open(19132) or udp_port_in_use(19132))
            if external:return jsonify(error=f"{which.title()} is running in another console. Stop it there first; this app cannot safely control it."),409
            return jsonify(ok=True,message="Not running")
        try:
            p.stdin.write("stop\n" if which=="paper" else "geyser shutdown\n"); p.stdin.flush()
            return jsonify(ok=True,message="Stop command sent; waiting for graceful shutdown.")
        except Exception as e:return jsonify(error=str(e)),500
@app.post("/api/command")
def command():
    data=request.get_json(force=True); which=data.get("service","paper"); cmd=str(data.get("command","")).strip()
    if which not in processes or not cmd or len(cmd)>300:return jsonify(error="Invalid command"),400
    p=processes.get(which)
    if not p or p.poll() is not None:return jsonify(error="Service is not running under this app."),409
    if any(x in cmd for x in ("\n","\r","\0")):return jsonify(error="One command at a time."),400
    p.stdin.write(cmd+"\n");p.stdin.flush()
    return jsonify(ok=True)
@app.post("/api/player")
def player():
    d=request.get_json(force=True); action=d.get("action"); name=str(d.get("name","")).strip()
    if not re.fullmatch(r"[A-Za-z0-9_+.-]{1,40}",name):return jsonify(error="Invalid player name"),400
    commands={"whitelist":f"whitelist add {name}","unwhitelist":f"whitelist remove {name}","ban":f"ban {name}","pardon":f"pardon {name}","op":f"op {name}","deop":f"deop {name}"}
    if action not in commands:return jsonify(error="Unknown action"),400
    return send_command(commands[action])
def send_command(cmd):
    with lock:
        p=processes.get("paper")
        if not p or p.poll() is not None:return jsonify(error="Paper must be started by this app to send commands. Stop any separately launched Paper instance, then start it here."),409
        try:
            p.stdin.write(cmd+"\n");p.stdin.flush()
            return jsonify(ok=True,command=cmd)
        except Exception as e:return jsonify(error=str(e)),409
@app.post("/api/upload")
def upload():
    if alive("paper") or port_open(25565):
        return jsonify(error="Stop Paper completely before uploading plugins. This avoids changing JAR files while the server is using them."),409
    f=request.files.get("file")
    if not f or not f.filename or not f.filename.lower().endswith(".jar"):return jsonify(error="Choose a .jar plugin file."),400
    if Path(f.filename).name!=f.filename:return jsonify(error="Invalid filename"),400
    dest=Path(cfg["server_dir"])/"plugins";dest.mkdir(parents=True,exist_ok=True)
    target=dest/f.filename
    if target.exists():return jsonify(error="A plugin with that filename already exists. Rename/remove it first."),409
    f.save(target);return jsonify(ok=True,message=f"Uploaded {f.filename} to plugins. Restart Paper to load it.")
@app.post("/api/open-plugins")
def open_plugins():
    folder=Path(cfg["server_dir"])/"plugins"
    folder.mkdir(parents=True,exist_ok=True)
    try:
        os.startfile(str(folder))
        return jsonify(ok=True,message="Opened the plugins folder.")
    except Exception as e:return jsonify(error=str(e)),500
@app.get("/api/players")
def get_players():
    p=processes.get("paper")
    if not p or p.poll() is not None:return jsonify(error="Start Paper using this app before refreshing players."),409
    with lock: start_seq=log_sequence["paper"]
    try:
        p.stdin.write("list\n");p.stdin.flush()
    except Exception as e:return jsonify(error=f"Could not query Paper: {e}"),409
    deadline=time.monotonic()+3.0
    pattern=re.compile(r"There are ([0-9]+) of a max of [0-9]+ players online:?(.*)",re.I)
    while time.monotonic()<deadline:
        with lock: lines=[x["text"] for x in logs["paper"] if x["seq"]>start_seq]
        for line in reversed(lines):
            m=pattern.search(line)
            if m:
                names=[n.strip() for n in m.group(2).split(",") if n.strip()]
                return jsonify(count=int(m.group(1)),players=names)
        time.sleep(0.1)
    return jsonify(error="Paper did not return a player list within 3 seconds. Try again."),504
@app.get("/api/logs")
def getlogs():
    with lock:return jsonify(logs=logs)
@app.post("/api/logs/clear")
def clear_logs():
    with lock:
        logs["paper"].clear()
        logs["geyser"].clear()
    return jsonify(ok=True,message="Console logs cleared.")
@app.get("/api/update")
def update_check():
    try:
        r=requests.get(f"https://api.github.com/repos/{REPO}/releases/latest",timeout=12); 
        if r.status_code==404:return jsonify(current=APP_VERSION,latest=None,message="No published release yet.")
        r.raise_for_status(); d=r.json(); tag=d.get("tag_name","").lstrip("v")
        assets=[{"name":a["name"],"url":a["browser_download_url"],"digest":a.get("digest")} for a in d.get("assets",[])]
        return jsonify(current=APP_VERSION,latest=tag,html_url=d.get("html_url"),assets=assets,update_available=bool(tag and tag!=APP_VERSION))
    except Exception as e:return jsonify(error=str(e)),502
@app.post("/api/update/download")
def update_download():
    d=requests.get(f"https://api.github.com/repos/{REPO}/releases/latest",timeout=15);d.raise_for_status()
    desktop_mode=bool(app.config.get("DESKTOP_MODE",False))
    asset_name="BlockPilotDesktop.exe" if desktop_mode else "MinecraftServerManager.exe"
    asset=next((a for a in d.json().get("assets",[]) if a["name"].lower()==asset_name.lower()),None)
    if not asset:return jsonify(error=f"No {asset_name} release asset found."),404
    data=requests.get(asset["browser_download_url"],timeout=60);data.raise_for_status()
    digest=asset.get("digest","")
    expected=digest.split(":",1)[1].lower() if digest.startswith("sha256:") else ""
    if not expected:
        checksum_asset=next((a for a in d.json().get("assets",[]) if a["name"].lower()==(asset_name+".sha256").lower()),None)
        if checksum_asset:
            checksum=requests.get(checksum_asset["browser_download_url"],timeout=20);checksum.raise_for_status()
            match=re.search(r"([0-9a-fA-F]{64})",checksum.text)
            expected=match.group(1).lower() if match else ""
    if not expected:return jsonify(error="Release has no usable SHA-256 checksum. Update not installed."),400
    if hashlib.sha256(data.content).hexdigest()!=expected:return jsonify(error="SHA-256 verification failed. Download rejected."),400
    out=BASE/(asset_name.removesuffix(".exe")+"-update.exe");out.write_bytes(data.content)
    return jsonify(ok=True,path=str(out),message=f"Verified update downloaded. Close this app and replace the old EXE with {out.name}.")
if __name__=="__main__":
    manager_log=(BASE/"manager.log").open("a",encoding="utf-8")
    sys.stdout=manager_log
    sys.stderr=manager_log
    print("\\nMinecraft Server Manager",APP_VERSION)
    print("Local dashboard: http://127.0.0.1:8765")
    print("Server folder:",cfg["server_dir"])
    threading.Timer(1.2,lambda:webbrowser.open("http://127.0.0.1:8765")).start()
    app.run(host="127.0.0.1",port=8765,threaded=True)
