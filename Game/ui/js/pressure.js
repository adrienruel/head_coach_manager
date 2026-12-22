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
function prsSet(i,k,v){
  const r=PRS.design.rushers[i];r[k]=v;
  if(k==="path"&&v!=="free"&&PRS.design.run)delete PRS.design.run[r.who];      // un rusher tient le trou de son chemin
  prsDraw();
}
/* run fit : contre la course, un ou deux trous (fort / faible) et une technique par joueur, ou roam */
function prsRunSet(who,k,v){
  const run=PRS.design.run=PRS.design.run||{};
  const row=run[who]=run[who]||{gaps:[],tech:"penetrate"};
  if(k==="tech"){
    row.tech=v;
    if(v==="roam")row.gaps=[];else if(!row.gaps.length)row.gaps=[Object.keys(PRS.meta.run_gaps)[0]];
    if(!PRS.meta.two_gap_techniques.includes(v))row.gaps=row.gaps.slice(0,1);
  }else{
    const i=+k.slice(3),gaps=row.gaps.slice();
    if(v)gaps[i]=v;else gaps.splice(i,1);
    row.gaps=gaps.filter((g,j)=>g&&gaps.indexOf(g)===j);
  }
  prsDraw();
}
function prsRunClear(who){if(PRS.design.run)delete PRS.design.run[who];prsDraw()}
function prsRunPreset(name){
  if(!name)return;
  const rush=new Set(PRS.design.rushers.filter(r=>r.path!=="free").map(r=>r.who));
  PRS.design.run={};
  for(const [who,row] of Object.entries(PRS.meta.run_preset_values[name]))if(!rush.has(who))PRS.design.run[who]=JSON.parse(JSON.stringify(row));
  prsDraw();
}
function prsHoles(){
  const d=PRS.design,run=d.run||{},held=new Set();
  if(!Object.keys(run).length)return [];
  for(const r of d.rushers)if(r.path!=="free"){const g=r.path.split("_")[0];held.add(g+"_strong");held.add(g+"_weak")}
  for(const row of Object.values(run))for(const g of row.gaps)held.add(g);
  const out=[];
  for(const side of ["strong","weak"])for(const g of ["a","b","c"])if(!held.has(g+"_"+side))out.push(g.toUpperCase()+" "+side);
  return out;
}
async function prsSave(){
  try{PRS.meta.saved=(await api("/api/pressure_save",{name:PRS.name,design:PRS.design})).saved;toast("Pressure saved");prsDraw()}catch(e){toast(e.message,true)}
}
async function prsDelete(i){
  try{PRS.meta.saved=(await api("/api/pressure_delete",{name:PRS.meta.saved[i].name})).saved;prsDraw()}catch(e){toast(e.message,true)}
}
async function prsOpen(i){
  const f=PRS.meta.saved[i];
  try{PRS.meta=await api("/api/pressure?personnel="+encodeURIComponent(f.personnel));PRS.name=f.name;PRS.design={personnel:f.personnel,rushers:JSON.parse(JSON.stringify(f.rushers)),run:JSON.parse(JSON.stringify(f.run||{}))};prsDraw()}catch(e){toast(e.message,true)}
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
  const same=r.personnel===PRS.design.personnel&&JSON.stringify(r.rushers)===JSON.stringify(PRS.design.rushers)&&JSON.stringify(r.run||{})===JSON.stringify(PRS.design.run||{});
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.run.toFixed(1)}</td><td>${x.best_run.toFixed(1)}</td><td>${x.pass.toFixed(1)}</td><td>${x.best_pass.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: the offense's best answer is shut down.</b>`,bad:`<b class="warn">Weak: it gives up clearly more than no blitz.</b>`,ok:`<b class="good">Balanced.</b>`}[r.verdict];
  return `<div class="card"><h2>Pressure test</h2>${same?"":`<p class="warn">You changed the pressure since this test.</p>`}<p>${word}</p>
    <table><thead><tr><th>Yards allowed per snap</th><th>Runs</th><th>Best run</th><th>Passes</th><th>Best pass</th></tr></thead><tbody>${row("Your pressure",r.custom)}${row("No blitz",r.base)}</tbody></table>
    <p class="muted fs12">Same players, base front, Cover 3. An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
function prsRunHtml(){
  const m=PRS.meta,d=PRS.design,run=d.run||{};
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const pathOf=Object.fromEntries(d.rushers.map(r=>[r.who,r.path]));
  const rows=m.players.filter(p=>["DL","LB"].includes(p[1])&&(pathOf[p[0]]===undefined||pathOf[p[0]]==="free")).map(([who])=>{
    const row=run[who],two=row&&m.two_gap_techniques.includes(row.tech),roam=row&&row.tech==="roam";
    const gap=i=>`<select onchange="prsRunSet('${who}','gap${i}',this.value)">${i?`<option value="">-</option>`:""}${Object.entries(m.run_gaps).map(([k,v])=>opt(k,v,row&&row.gaps[i])).join("")}</select>`;
    return `<tr><td><b>${who.toUpperCase()}</b></td>`+(row?`<td>${roam?`<span class="muted">no gap: reads and goes to the ball</span>`:gap(0)}</td><td>${two&&!roam?gap(1):""}</td>
      <td><select onchange="prsRunSet('${who}','tech',this.value)">${Object.entries(m.run_techniques).map(([k,v])=>opt(k,v,row.tech)).join("")}</select></td><td><button class="btn" onclick="prsRunClear('${who}')">✕</button></td>`
      :`<td colspan="3"><span class="muted">plays as before</span></td><td><button class="btn" onclick="prsRunSet('${who}','tech','penetrate')">Assign</button></td>`)+`</tr>`;
  }).join("");
  const holes=prsHoles();
  const pathRows=d.rushers.filter(r=>r.path!=="free").map(r=>`<span class="pill">${r.who.toUpperCase()} holds ${esc(m.paths[r.path])} (penetrate)</span>`).join(" ");
  return `<h3 style="font-size:13px">Run fit</h3>
    <p class="muted fs12">Against the run, each player holds one gap (one-gap) or two (two-gap: control, fold, scrape, cutback), always <b>strong</b> or <b>weak</b> side: the strong side is the tight end side, otherwise the receivers. A linebacker with no gap roams: he reads and goes to the ball, useful behind a two-gap line. A player who rushes through a gap holds that gap. Players with no assignment play as before.</p>
    <div class="row mb8"><label class="muted">Start from <select onchange="prsRunPreset(this.value);this.value=''"><option value="">Preset...</option>${Object.entries(m.run_presets).map(([k,v])=>opt(k,v,"")).join("")}</select></label>
      <button class="btn" onclick="PRS.design.run={};prsDraw()">Clear</button></div>
    ${pathRows?`<p class="fs12">${pathRows}</p>`:""}
    <table><thead><tr><th>Player</th><th>Gap</th><th>Second gap</th><th>Technique</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    ${holes.length?`<p class="warn fs12">Nobody holds: ${holes.join(", ")}. A run there is open.</p>`:""}`;
}
function prsDraw(){
  const m=PRS.meta,d=PRS.design;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const rows=d.rushers.map((r,i)=>`<tr><td><b>${r.who.toUpperCase()}</b></td><td><select onchange="prsSet(${i},'path',this.value)">${Object.entries(m.paths).map(([k,v])=>opt(k,v,r.path)).join("")}</select></td>
    <td><select onchange="prsSet(${i},'timing',this.value)">${Object.entries(m.timings).map(([k,v])=>opt(k,v,r.timing)).join("")}</select></td><td><button class="btn" onclick="prsToggle('${r.who}')">✕</button></td></tr>`).join("");
  custMain().innerHTML=`<div class="card"><h2>Create a pressure</h2>
    <p class="muted fs12">Click a defender to make him rush (red) or drop (blue): from 0 to 11. Everyone else plays the coverage you call against the pass. A new or changed pressure starts unlearned. Saved pressures can be called in a live match.</p>
    <div class="row mb8"><label class="muted">Personnel <select onchange="prsPersonnel(this.value)">${m.personnel.map(x=>opt(x,x,d.personnel)).join("")}</select></label>
      <button class="btn" onclick="prsAll(false)">Nobody</button> <button class="btn" onclick="prsAll(true)">All 11</button> <b>${d.rushers.length} rusher${d.rushers.length>1?"s":""}</b></div>
    ${prsSvg()}
    ${rows?`<table><thead><tr><th>Player</th><th>Path</th><th>Start</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:`<p class="muted">Nobody rushes: all eleven cover.</p>`}
    ${prsRunHtml()}
    <div class="row" style="margin-top:10px"><button class="btn" onclick="prsTest()">Test this pressure</button>
      <input placeholder="Name your pressure" maxlength="30" value="${esc(PRS.name)}" oninput="PRS.name=this.value" style="width:170px">
      <button class="btn primary" onclick="prsSave()">Save</button></div>
    <h3 style="font-size:13px">My pressures</h3>${m.saved.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · ${x.rushers.length} rushers · known ${x.mastery==null?"?":Math.round(x.mastery)} / 100</span><span class="ml-auto"><button class="btn" onclick="prsOpen(${i})">Open</button> <button class="btn" onclick="prsDelete(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No pressure of your own yet.</p>`}
  </div>${prsResult()}`;
}
