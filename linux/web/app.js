const $=s=>document.querySelector(s);let token="",csrfToken="",authMode="login",authResolve=null,active=null,pending=null,poll=null,lastPlayerLoad=0;
function toast(t){let e=$("#toast");e.textContent=t;e.classList.add("show");setTimeout(()=>e.classList.remove("show"),3000)}
async function api(path,opts={}){let h={...(opts.headers||{})},method=(opts.method||"GET").toUpperCase();if(token)h["X-BlockPilot-Token"]=token;if(csrfToken&&["POST","PUT","PATCH","DELETE"].includes(method))h["X-CSRF-Token"]=csrfToken;if(!(opts.body instanceof FormData))h["Content-Type"]="application/json";let r=await fetch(path,{...opts,credentials:"same-origin",headers:h}),d=await r.json().catch(()=>({error:"Bad response"}));if(!r.ok)throw Error(d.error||r.statusText);return d}
async function auth(){
 let r=await fetch("/api/auth/status",{credentials:"same-origin"}),d=await r.json();
 if(d.authenticated){csrfToken=d.csrf||"";$("#authGate").classList.add("hidden");return}
 authMode=d.setup_required?"setup":"login";
 $("#authTitle").textContent=authMode==="setup"?"Create administrator account":"Sign in to BlockPilot";
 $("#authHelp").textContent=authMode==="setup"?"Choose a strong password. It will be stored as a one-way hash.":"Enter your administrator password to continue.";
 $("#authPasswordLabel").firstChild.textContent=authMode==="setup"?"Administrator password":"Password";
 $("#authPassword").autocomplete=authMode==="setup"?"new-password":"current-password";
 $("#authPassword").placeholder=authMode==="setup"?"At least 12 characters":"Administrator password";
 $("#bootstrapTokenLabel").classList.toggle("hidden",authMode!=="setup");
 $("#bootstrapToken").required=authMode==="setup";
 $("#authSubmit").textContent=authMode==="setup"?"Create administrator password":"Sign in";
 $("#authGate").classList.remove("hidden");
 return new Promise(resolve=>{authResolve=resolve});
}
$("#authForm").onsubmit=async e=>{
 e.preventDefault();let password=$("#authPassword").value;
 try{
  let endpoint=authMode==="setup"?"/api/auth/setup":"/api/auth/login";
  let headers={"Content-Type":"application/json"};
  if(authMode==="setup")headers["X-BlockPilot-Token"]=$("#bootstrapToken").value.trim();
  let r=await fetch(endpoint,{method:"POST",credentials:"same-origin",headers,body:JSON.stringify({password})});
  let d=await r.json().catch(()=>({error:"Bad response"}));if(!r.ok)throw Error(d.error||r.statusText);
  csrfToken=d.csrf||"";token="";$("#authPassword").value="";$("#bootstrapToken").value="";$("#authGate").classList.add("hidden");toast(authMode==="setup"?"Administrator account created":"Signed in");
  if(authResolve){authResolve();authResolve=null}
 }catch(err){toast(err.message)}
};
$("#logout").onclick=async()=>{try{await api("/api/auth/logout",{method:"POST"});location.reload()}catch(e){toast(e.message)}};
$("#passwordForm").onsubmit=async e=>{
 e.preventDefault();
 try{let d=await api("/api/auth/password",{method:"POST",body:JSON.stringify({current_password:$("#currentPassword").value,new_password:$("#newPassword").value})});csrfToken=d.csrf;$("#passwordForm").reset();toast("Administrator password updated")}
 catch(err){toast(err.message)}
};
function card(w){let e=document.createElement("article");e.className="card";let top=document.createElement("div");top.className="cardtop";let ico=document.createElement("div");ico.className="worldicon";ico.textContent="⛏";let state=document.createElement("span");state.className="state "+(w.running?"on":"");state.textContent=w.bridge_running?"● EDUCATION ONLINE":w.running?"● PAPER RUNNING":"○ STOPPED";top.append(ico,state);let h=document.createElement("h3");h.textContent=w.name;let p=document.createElement("p");p.textContent="Java "+w.port+" · Education "+w.bedrock_port+" · "+w.gamemode;let actions=document.createElement("div");actions.className="actions";let add=(txt,fn,cl="action")=>{let b=document.createElement("button");b.className=cl;b.textContent=txt;b.onclick=fn;actions.append(b)};add(w.running?"Open console":"Start world",()=>w.running?open(w):start(w));if(w.running&&!w.bridge_running)add("Start Education bridge",()=>startBridge(w),"action");if(w.running||w.bridge_running)add("Stop safely",()=>stop(w),"action stop");add("Manage",()=>open(w),"action ghost");add("Download",()=>download(w),"action ghost");e.append(top,h,p,actions);return e}
async function refresh(){try{let d=await api("/api/worlds");syncBackupWorlds(d.worlds);$("#count").textContent=d.worlds.length;$("#running").textContent=d.worlds.filter(w=>w.running).length;$("#jar").textContent=d.assets.paper?"READY":"MISSING";$("#paperAsset").textContent=d.assets.paper?"Uploaded":"Not uploaded";$("#geyserAsset").textContent=d.assets.edugeyser?"Uploaded":"Not uploaded";$("#keyAsset").textContent=d.assets.key?"Uploaded":"Not uploaded";$("#configAsset").textContent=d.assets.config?"Uploaded":"Not uploaded";$("#grid").replaceChildren();if(!d.worlds.length){let e=document.createElement("div");e.className="empty";e.textContent="No worlds yet. Create your first world below.";$("#grid").append(e)}else d.worlds.forEach(w=>$("#grid").append(card(w)));if(active){let w=d.worlds.find(x=>x.id===active.id);if(!w)close();else{active=w;$("#info").textContent="Port "+w.port+" · "+(w.running?"Running":"Stopped")}}}catch(e){if(token)toast(e.message)}}
async function start(w){if(!w.eula_accepted){pending=w;$("#agree").checked=false;$("#accept").disabled=true;$("#eula").classList.remove("hidden");return}try{let d=await api("/api/worlds/"+w.id+"/start",{method:"POST"});toast(d.message);open(w);refresh()}catch(e){toast(e.message)}}
async function startBridge(w){try{let d=await api("/api/worlds/"+w.id+"/bridge/start",{method:"POST"});toast(d.message);refresh()}catch(e){toast(e.message)}}
async function stop(w){try{let d=await api("/api/worlds/"+w.id+"/stop",{method:"POST"});toast(d.message);refresh()}catch(e){toast(e.message)}}
function open(w){active=w;$("#title").textContent=w.name;$("#info").textContent="Port "+w.port+" · "+(w.running?"Running":"Stopped");$("#modal").classList.remove("hidden");$("#playerPanel").classList.add("hidden");$("#pluginPanel").classList.add("hidden");$("#instanceSettings").classList.add("hidden");actions();logs();if(poll)clearInterval(poll);poll=setInterval(logs,1800)}
function close(){active=null;$("#modal").classList.add("hidden");if(poll)clearInterval(poll)}
function actions(){let a=$("#actions");a.replaceChildren();let add=(t,fn,c="action")=>{let b=document.createElement("button");b.className=c;b.textContent=t;b.onclick=fn;a.append(b)};if(active.running||active.bridge_running)add("Stop safely",()=>stop(active),"action stop");else add("Start world",()=>start(active));if(active.running&&!active.bridge_running)add("Start Education bridge",()=>startBridge(active));add("Settings",loadSettings,"action ghost");add("Players",()=>loadPlayers(true),"action ghost");add("Install plugin",pluginPicker);add("Manage plugins",loadPlugins,"action ghost");add("Delete world",del,"action ghost")}
async function logs(){if(!active)return;try{let d=await api("/api/worlds/"+active.id+"/logs");let type=$("#logType").value;$("#console").textContent=(d[type]||[]).join("\n")||"No output yet.";$("#console").scrollTop=$("#console").scrollHeight;let w=(await api("/api/worlds")).worlds.find(x=>x.id===active.id);if(w){active=w;actions();$("#info").textContent="Java "+w.port+" · Education "+w.bedrock_port+" · "+(w.running?"Running":"Stopped");if(!$("#playerPanel").classList.contains("hidden")&&Date.now()-lastPlayerLoad>5000)loadPlayers(false)}}catch(e){toast(e.message)}}
$("#close").onclick=close;$("#modal").onclick=e=>{if(e.target.id==="modal")close()};
$("#cmdForm").onsubmit=async e=>{e.preventDefault();if(!active)return;let input=$("#cmd"),command=input.value.trim();if(!command)return;try{await api("/api/worlds/"+active.id+"/command",{method:"POST",body:JSON.stringify({command})});input.value=""}catch(err){toast(err.message)}};
$("#agree").onchange=e=>$("#accept").disabled=!e.target.checked;$("#cancel").onclick=()=>{$("#eula").classList.add("hidden");pending=null};$("#accept").onclick=async()=>{if(!pending||!$("#agree").checked)return;try{await api("/api/worlds/"+pending.id+"/eula",{method:"POST",body:JSON.stringify({accepted:true})});let w=pending;pending=null;$("#eula").classList.add("hidden");start({...w,eula_accepted:true})}catch(e){toast(e.message)}};
$("#createForm").onsubmit=async e=>{e.preventDefault();let d=Object.fromEntries(new FormData(e.target).entries());d.port=Number(d.port);try{await api("/api/worlds",{method:"POST",body:JSON.stringify(d)});toast("World created");e.target.reset();refresh()}catch(err){toast(err.message)}};
async function uploadAsset(kind,input){let f=input.files[0];if(!f)return;let d=new FormData();d.append("file",f);try{let r=await api("/api/assets/"+kind,{method:"POST",body:d});$("#jarMessage").textContent=r.message;toast(r.message);refresh()}catch(err){$("#jarMessage").textContent=err.message;toast(err.message)}input.value=""}
$("#jarFile").onchange=e=>uploadAsset("paper",e.target);$("#edugeyserFile").onchange=e=>uploadAsset("edugeyser",e.target);$("#keyFile").onchange=e=>uploadAsset("key",e.target);$("#configFile").onchange=e=>uploadAsset("config",e.target);$("#logType").onchange=logs;
$("#backupWorld").onchange=loadBackupList;$("#createBackup").onclick=createBackup;
function syncBackupWorlds(worlds){
 let sel=$("#backupWorld"),previous=sel.value;
 sel.replaceChildren();
 if(!worlds.length){let o=document.createElement("option");o.textContent="No worlds";o.value="";sel.append(o);$("#createBackup").disabled=true;$("#backupList").textContent="Create a world before making backups.";return}
 $("#createBackup").disabled=false;
 worlds.forEach(w=>{let o=document.createElement("option");o.value=w.id;o.textContent=w.name;sel.append(o)});
 if(worlds.some(w=>w.id===previous))sel.value=previous;
 if(sel.value!==previous)loadBackupList();
}
async function loadBackupList(){
 let id=$("#backupWorld").value,list=$("#backupList");list.replaceChildren();
 if(!id){list.textContent="Select a world to view its backups.";return}
 try{
  let d=await api("/api/worlds/"+id+"/backups");
  if(!d.backups.length){let e=document.createElement("div");e.className="empty";e.textContent="No backups yet. Stop the world and create the first backup.";list.append(e);return}
  d.backups.forEach(b=>{
   let row=document.createElement("div");row.className="backupRow";
   let details=document.createElement("div"),name=document.createElement("strong"),meta=document.createElement("small");
   name.textContent=b.id;meta.textContent=new Date(b.created).toLocaleString()+" · "+formatBytes(b.size);details.append(name,meta);
   let actions=document.createElement("div");actions.className="actions";
   let add=(label,fn,cls="action")=>{let btn=document.createElement("button");btn.className=cls;btn.textContent=label;btn.onclick=fn;actions.append(btn)};
   add("Download",()=>downloadBackup(id,b.id),"action ghost");
   add("Restore",()=>restoreBackup(id,b.id),"action");
   add("Delete",()=>deleteBackup(id,b.id),"action stop");
   row.append(details,actions);list.append(row);
  });
 }catch(e){let empty=document.createElement("div");empty.className="empty";empty.textContent=e.message;list.append(empty)}
}
function formatBytes(n){if(n<1024)return n+" B";let u=["KB","MB","GB","TB"],i=-1;do{n/=1024;i++}while(n>=1024&&i<u.length-1);return n.toFixed(1)+" "+u[i]}
async function createBackup(){
 let id=$("#backupWorld").value;if(!id)return;
 let btn=$("#createBackup");btn.disabled=true;
 try{let d=await api("/api/worlds/"+id+"/backups",{method:"POST"});toast("Backup created: "+d.backup.id);await loadBackupList()}
 catch(e){toast(e.message)}finally{btn.disabled=false}
}
async function downloadBackup(id,bid){
 try{let r=await fetch("/api/worlds/"+id+"/backups/"+bid+"/download",{headers:{"X-BlockPilot-Token":token}});if(!r.ok){let d=await r.json().catch(()=>({}));throw Error(d.error||"Backup download failed")}
 let blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=id+"-"+bid+".zip";a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);toast("Backup download started")
 }catch(e){toast(e.message)}
}
async function restoreBackup(id,bid){
 if(!confirm("Restore this backup? Current instance files will be replaced. BlockPilot will first create a separate safety backup."))return;
 try{let d=await api("/api/worlds/"+id+"/backups/"+bid+"/restore",{method:"POST",body:JSON.stringify({confirm:"restore:"+bid})});toast("Restored. Safety backup: "+d.safety_backup.id);await loadBackupList();refresh()}
 catch(e){toast(e.message)}
}
async function deleteBackup(id,bid){
 if(!confirm("Permanently delete backup "+bid+"?"))return;
 try{await api("/api/worlds/"+id+"/backups/"+bid,{method:"DELETE",body:JSON.stringify({confirm:bid})});toast("Backup deleted");await loadBackupList()}
 catch(e){toast(e.message)}
}

function pluginPicker(){if(!confirm("Plugin JARs execute code with Minecraft server permissions. Only upload plugins from sources you trust. Continue?"))return;let i=document.createElement("input");i.type="file";i.accept=".jar";i.onchange=async()=>{let f=i.files[0];if(!f||!active)return;let d=new FormData();d.append("file",f);try{let r=await api("/api/worlds/"+active.id+"/plugins",{method:"POST",body:d});toast(r.message);loadPlugins()}catch(e){toast(e.message)}};i.click()}
async function loadPlugins(){
 if(!active)return;let panel=$("#pluginPanel"),list=$("#pluginList");panel.classList.remove("hidden");list.replaceChildren();
 try{
  let d=await api("/api/worlds/"+active.id+"/plugins");
  if(!d.plugins.length){let empty=document.createElement("div");empty.className="empty";empty.textContent="No plugin JARs installed.";list.append(empty);return}
  d.plugins.forEach(p=>{
   let row=document.createElement("div");row.className="pluginRow";
   let info=document.createElement("div"),name=document.createElement("strong"),meta=document.createElement("small");
   name.textContent=p.name;meta.textContent=formatBytes(p.size)+" · "+new Date(p.modified).toLocaleString();info.append(name,meta);
   let remove=document.createElement("button");remove.className="action stop";remove.textContent="Remove";remove.onclick=async()=>{if(!confirm("Remove "+p.name+"? The world must be stopped."))return;try{await api("/api/worlds/"+active.id+"/plugins/"+encodeURIComponent(p.name),{method:"DELETE",body:JSON.stringify({confirm:p.name})});toast("Plugin removed");loadPlugins()}catch(e){toast(e.message)}};
   row.append(info,remove);list.append(row);
  });
 }catch(e){let empty=document.createElement("div");empty.className="empty";empty.textContent=e.message;list.append(empty)}
}
$("#refreshPlugins").onclick=loadPlugins;
async function loadSettings(){
 if(!active)return;let panel=$("#instanceSettings"),form=$("#instanceSettingsForm");panel.classList.remove("hidden");
 try{let d=await api("/api/worlds/"+active.id+"/settings");let values=d.settings;
  $("#memoryInfo").textContent="Host RAM: "+formatBytes(values.total_memory_mb*1024*1024)+" total · "+formatBytes(values.available_memory_mb*1024*1024)+" currently available.";
  Object.entries(values).forEach(([key,value])=>{let input=form.elements[key];if(!input)return;if(input.type==="checkbox")input.checked=!!value;else input.value=value??""});
 }catch(e){toast(e.message)}
}
$("#instanceSettingsForm").onsubmit=async e=>{
 e.preventDefault();if(!active)return;let form=e.target,body={};
 ["name","gamemode","difficulty","seed"].forEach(k=>body[k]=form.elements[k].value);
 ["port","bedrock_port","max_players","memory_min_mb","memory_max_mb","view_distance","simulation_distance"].forEach(k=>body[k]=Number(form.elements[k].value));
 ["pvp","allow_flight","spawn_monsters","command_blocks"].forEach(k=>body[k]=form.elements[k].checked);
 try{let d=await api("/api/worlds/"+active.id+"/settings",{method:"PUT",body:JSON.stringify(body)});toast(d.message);active.name=body.name;$("#title").textContent=body.name;refresh()}
 catch(err){toast(err.message)}
};
async function loadPlayers(requestRefresh=false){
 if(!active)return;let panel=$("#playerPanel"),list=$("#playerList");panel.classList.remove("hidden");
 if(requestRefresh&&active.running){try{await api("/api/worlds/"+active.id+"/players/refresh",{method:"POST"})}catch(e){toast(e.message)}}
 try{
  let d=await api("/api/worlds/"+active.id+"/players");lastPlayerLoad=Date.now();list.replaceChildren();
  if(!d.players.length){let empty=document.createElement("div");empty.className="empty";empty.textContent=d.available?"No player join events recorded yet. Refresh the list or wait for a player to join.":"Start Paper to track players.";list.append(empty);return}
  d.players.forEach(p=>{
   let row=document.createElement("div");row.className="pluginRow";
   let info=document.createElement("div"),name=document.createElement("strong"),meta=document.createElement("small");
   name.textContent=p.name+" · "+(p.online?"ONLINE":"OFFLINE");meta.textContent="First seen "+(p.first_seen||"—")+" · Last seen "+(p.last_seen||"—");info.append(name,meta);
   let select=document.createElement("button");select.className="action ghost";select.textContent="Select";select.onclick=()=>{$("#playerTarget").value=p.name};
   row.append(info,select);list.append(row);
  });
 }catch(e){let empty=document.createElement("div");empty.className="empty";empty.textContent=e.message;list.replaceChildren(empty)}
}
$("#refreshPlayers").onclick=()=>loadPlayers(true);
$("#playerAction").onchange=()=>{
 let action=$("#playerAction").value;
 $("#playerGamemodeLabel").classList.toggle("hidden",action!=="gamemode");
 $("#playerDetailLabel").classList.toggle("hidden",!["kick","ban","private_message"].includes(action));
 $("#playerDetail").placeholder=action==="private_message"?"Message to player":"Reason (optional)";
};
$("#playerActionForm").onsubmit=async e=>{
 e.preventDefault();if(!active)return;
 let action=$("#playerAction").value,player=$("#playerTarget").value.trim(),detail=$("#playerDetail").value;
 if(!player){toast("Enter the exact Paper player name.");return}
 if(["kill","clear_inventory"].includes(action)&&!confirm("This action is destructive. Continue with "+action+" for "+player+"?"))return;
 let body={action,player,reason:detail,message:detail,gamemode:$("#playerGamemode").value};
 if(["kill","clear_inventory"].includes(action))body.confirm=action+":"+player;
 try{let d=await api("/api/worlds/"+active.id+"/players/action",{method:"POST",body:JSON.stringify(body)});toast(d.message);loadPlayers(false)}
 catch(err){toast(err.message)}
};

async function del(){if(!active||!confirm("Permanently delete "+active.name+" and all its world files?"))return;try{await api("/api/worlds/"+active.id,{method:"DELETE",body:JSON.stringify({confirm:active.id})});toast("World deleted");close();refresh()}catch(e){toast(e.message)}}
async function download(w){try{let r=await fetch("/api/worlds/"+w.id+"/download",{headers:{"X-BlockPilot-Token":token}});if(!r.ok)throw Error("Download failed ("+r.status+")");let blob=await r.blob(),url=URL.createObjectURL(blob),a=document.createElement("a");a.href=url;a.download=w.id+".zip";a.click();setTimeout(()=>URL.revokeObjectURL(url),1500);toast("World download started")}catch(e){toast(e.message)}}
auth().then(()=>{refresh();setInterval(()=>{if(!document.hidden)refresh()},5000)}).catch(e=>toast(e.message));