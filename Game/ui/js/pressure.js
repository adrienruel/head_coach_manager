/* ---------- Pressure designer : qui rushe, par où, quand (Game/pressure_designer.py) ---------- */
let PRS=null;                                     // survit au rafraîchissement qui suit un test
async function vPressure(){
  try{
    if(!PRS||PRS.team!==S.team){const m=await api("/api/pressure");PRS={team:S.team,meta:m,design:m.design,name:""}}
    else{const m=await api("/api/pressure?personnel="+encodeURIComponent(PRS.design.personnel));PRS.meta.saved=m.saved}
    PRS.result=await api("/api/pressure_result");
  }catch(e){toast(e.message,true);return}
  prsDraw();
}
async function prsPersonnel(p){
  try{PRS.meta=await api("/api/pressure?personnel="+encodeURIComponent(p));PRS.design=PRS.meta.design;prsDraw()}catch(e){toast(e.message,true)}
}
function prsToggle(who){
  const r=PRS.design.rushers,i=r.findIndex(x=>x.who===who);
  if(i>=0)r.splice(i,1);else r.push({who,path:"free",timing:"snap"});
  const order=PRS.meta.players.map(x=>x[0]);r.sort((a,b)=>order.indexOf(a.who)-order.indexOf(b.who));prsDraw();
}
function prsAll(on){PRS.design.rushers=on?PRS.meta.players.map(x=>({who:x[0],path:"free",timing:"snap"})):[];prsDraw()}
function prsSet(i,k,v){PRS.design.rushers[i][k]=v;prsDraw()}
async function prsSave(){
  try{PRS.meta.saved=(await api("/api/pressure_save",{name:PRS.name,design:PRS.design})).saved;toast("Pressure saved");prsDraw()}catch(e){toast(e.message,true)}
}
async function prsDelete(i){
  try{PRS.meta.saved=(await api("/api/pressure_delete",{name:PRS.meta.saved[i].name})).saved;prsDraw()}catch(e){toast(e.message,true)}
}
async function prsOpen(i){
  const f=PRS.meta.saved[i];
  try{PRS.meta=await api("/api/pressure?personnel="+encodeURIComponent(f.personnel));PRS.name=f.name;PRS.design={personnel:f.personnel,rushers:JSON.parse(JSON.stringify(f.rushers))};prsDraw()}catch(e){toast(e.message,true)}
}
async function prsTest(){try{await api("/api/pressure_test",{design:PRS.design});watchJob()}catch(e){toast(e.message,true)}}

/* attaque en bas, défense en haut ; les rushers sont en rouge avec leur chemin */
function prsSvg(){
  const f=PRS.meta.field,W=f.width,top=15,bot=8,gaps={a:.75,b:2.25,c:3.9,wide:7};
  const X=dy=>W-(f.mid+dy),Y=dx=>top-dx;
  let o=`<svg viewBox="6 0 ${W-12} ${top+bot}" style="width:100%;max-width:720px;user-select:none;border-radius:8px"><rect x="0" width="${W}" height="${top+bot}" fill="#0f2a1c"/>`;
  o+=`<line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="#2f81ff" stroke-width=".2"/><circle cx="${X(0)}" cy="${Y(-5)}" r=".7" fill="#fff"/>`;
  for(const [lab,dx,dy] of f.ol)o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r=".7" fill="#8793a6"/>`;
  for(const r of PRS.design.rushers){
    const [,,dx,dy]=PRS.meta.players.find(x=>x[0]===r.who);
    let via="";
    if(r.path!=="free"){const [g,side]=r.path.split("_");via=`L${X(gaps[g]*(side==="left"?1:-1))} ${Y(-1)}`}
    o+=`<path d="M${X(dy)} ${Y(dx)}${via}L${X(0)} ${Y(-5)}" fill="none" stroke="#ff5c5c" stroke-width=".18" ${r.timing==="delayed"?'stroke-dasharray=".6 .5"':""}/>`;
  }
  for(const [who,g,dx,dy] of PRS.meta.players){
    const on=PRS.design.rushers.some(x=>x.who===who);
    o+=`<g onclick="prsToggle('${who}')" style="cursor:pointer"><circle r="1.6" cx="${X(dy)}" cy="${Y(dx)}" fill="transparent"/><circle cx="${X(dy)}" cy="${Y(dx)}" r=".95" fill="${on?"#ff5c5c":"#8ab4ff"}"/><text x="${X(dy)}" y="${Y(dx)+.3}" font-size=".8" font-weight="700" text-anchor="middle" fill="#0a0e14">${who.toUpperCase()}</text></g>`;
  }
  return o+"</svg>";
}
function prsResult(){
  const r=PRS.result;if(!r||!r.custom)return "";
  const same=r.personnel===PRS.design.personnel&&JSON.stringify(r.rushers)===JSON.stringify(PRS.design.rushers);
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.run.toFixed(1)}</td><td>${x.best_run.toFixed(1)}</td><td>${x.pass.toFixed(1)}</td><td>${x.best_pass.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: the offense's best answer is shut down.</b>`,bad:`<b class="warn">Weak: it gives up clearly more than no blitz.</b>`,ok:`<b class="good">Balanced.</b>`}[r.verdict];
  return `<div class="card"><h2>Pressure test</h2>${same?"":`<p class="warn">You changed the pressure since this test.</p>`}<p>${word}</p>
    <table><thead><tr><th>Yards allowed per snap</th><th>Runs</th><th>Best run</th><th>Passes</th><th>Best pass</th></tr></thead><tbody>${row("Your pressure",r.custom)}${row("No blitz",r.base)}</tbody></table>
    <p class="muted fs12">Same players, base front, Cover 3. An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
function prsDraw(){
  const m=PRS.meta,d=PRS.design;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const rows=d.rushers.map((r,i)=>`<tr><td><b>${r.who.toUpperCase()}</b></td><td><select onchange="prsSet(${i},'path',this.value)">${Object.entries(m.paths).map(([k,v])=>opt(k,v,r.path)).join("")}</select></td>
    <td><select onchange="prsSet(${i},'timing',this.value)">${Object.entries(m.timings).map(([k,v])=>opt(k,v,r.timing)).join("")}</select></td><td><button class="btn" onclick="prsToggle('${r.who}')">✕</button></td></tr>`).join("");
  custMain().innerHTML=`<div class="card"><h2>Create a pressure</h2>
    <p class="muted fs12">Click a defender to make him rush (red) or drop (blue): from 0 to 11. Everyone else plays the coverage you call. A new or changed pressure starts unlearned. Saved pressures can be called in a live match.</p>
    <div class="row mb8"><label class="muted">Personnel <select onchange="prsPersonnel(this.value)">${m.personnel.map(x=>opt(x,x,d.personnel)).join("")}</select></label>
      <button class="btn" onclick="prsAll(false)">Nobody</button> <button class="btn" onclick="prsAll(true)">All 11</button> <b>${d.rushers.length} rusher${d.rushers.length>1?"s":""}</b></div>
    ${prsSvg()}
    ${rows?`<table><thead><tr><th>Player</th><th>Path</th><th>Start</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:`<p class="muted">Nobody rushes: all eleven cover.</p>`}
    <div class="row" style="margin-top:10px"><button class="btn" onclick="prsTest()">Test this pressure</button>
      <input placeholder="Name your pressure" maxlength="30" value="${esc(PRS.name)}" oninput="PRS.name=this.value" style="width:170px">
      <button class="btn primary" onclick="prsSave()">Save</button></div>
    <h3 style="font-size:13px">My pressures</h3>${m.saved.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · ${x.rushers.length} rushers · known ${x.mastery==null?"?":Math.round(x.mastery)} / 100</span><span class="ml-auto"><button class="btn" onclick="prsOpen(${i})">Open</button> <button class="btn" onclick="prsDelete(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No pressure of your own yet.</p>`}
  </div>${prsResult()}`;
}
