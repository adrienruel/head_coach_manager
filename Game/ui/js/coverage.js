/* ---------- Coverage designer : qui couvre, quelle mission, quelle règle (Game/coverage_designer.py) ---------- */
let CVG=null;                                     // survit au rafraîchissement qui suit un test
async function vCoverage(){
  try{
    if(!CVG||CVG.team!==S.team){const m=await api("/api/coverage");CVG={team:S.team,meta:m,design:m.design,name:""}}
    else{const m=await api("/api/coverage?personnel="+encodeURIComponent(CVG.design.personnel));CVG.meta.saved=m.saved}
    CVG.result=await api("/api/coverage_result");
  }catch(e){toast(e.message,true);return}
  cvgDraw();
}
async function cvgPersonnel(p){
  try{CVG.meta=await api("/api/coverage?personnel="+encodeURIComponent(p));CVG.design=CVG.meta.design;cvgDraw()}catch(e){toast(e.message,true)}
}
const cvgCopy=x=>JSON.parse(JSON.stringify(x));
function cvgPreset(n){
  CVG.design.players=cvgCopy(CVG.meta.presets[n]);
  const r=CVG.meta.read_rules[n.toLowerCase()];
  CVG.design.reads=r?{left:cvgCopy(r),right:cvgCopy(r)}:{};
  cvgDraw();
}
/* style d'un côté : le corner et le safety prennent leurs missions ; le reste ne bouge pas */
function cvgSide(side,style){
  const i=side==="left"?1:2,mine=["cb"+i,"s"+i],order=CVG.meta.players.map(x=>x[0]);
  const p=CVG.design.players.filter(x=>!mine.includes(x.who)).concat(cvgCopy(CVG.meta.styles[side][style]));
  CVG.design.players=p.sort((a,b)=>order.indexOf(a.who)-order.indexOf(b.who));
  if(CVG.meta.read_rules[style])CVG.design.reads={...(CVG.design.reads||{}),[side]:cvgCopy(CVG.meta.read_rules[style])};
  cvgDraw();
}
function cvgTake(side,c,role,v){
  CVG.design.reads=CVG.design.reads||{};
  const r=CVG.design.reads[side]=CVG.design.reads[side]||cvgCopy(CVG.meta.read_rules.quarters);
  r[c][role]=v;cvgDraw();
}
function cvgTake3(side,c,v){
  CVG.design.reads=CVG.design.reads||{};
  const r=CVG.design.reads[side]=CVG.design.reads[side]||cvgCopy(CVG.meta.read_rules.quarters);
  r.three={...CVG.meta.three,...(r.three||{}),[c]:v};cvgDraw();
}
function cvgReads3(){
  const m=CVG.meta;
  return ["left","right"].filter(side=>CVG.design.players.some(x=>x.job==="read_third_"+side)).map(side=>{
    const three={...m.three,...(((CVG.design.reads||{})[side]||{}).three||{})};
    return `<h3 style="font-size:13px">#3 rule, offense ${side}</h3><table><thead><tr><th>When</th><th>Underneath defender</th></tr></thead><tbody>${Object.entries(m.cases3).map(([c,l])=>`<tr><td>${l}</td><td><select onchange="cvgTake3('${side}','${c}',this.value)">${Object.entries(m.takes3).map(([k,v])=>`<option value="${k}" ${three[c]===k?"selected":""}>${v}</option>`).join("")}</select></td></tr>`).join("")}</tbody></table>`;
  }).join("");
}
function cvgReads(){
  const m=CVG.meta;
  return ["left","right"].filter(side=>CVG.design.players.some(x=>x.job==="read_out_"+side||x.job==="read_in_"+side)).map(side=>{
    const rule=(CVG.design.reads||{})[side]||m.read_rules.quarters;
    const sel=(c,i)=>`<select onchange="cvgTake('${side}','${c}',${i},this.value)">${Object.entries(m.takes).map(([k,v])=>`<option value="${k}" ${rule[c][i]===k?"selected":""}>${v}</option>`).join("")}</select>`;
    return `<h3 style="font-size:13px">Rule, offense ${side}</h3><table><thead><tr><th>When</th><th>Outside defender</th><th>Inside defender</th></tr></thead><tbody>${Object.entries(m.cases).map(([c,l])=>`<tr><td>${l}</td><td>${sel(c,0)}</td><td>${sel(c,1)}</td></tr>`).join("")}</tbody></table>`;
  }).join("");
}
const cvgRead=job=>job.startsWith("read_")||job.startsWith("poach_");
const cvgFirst=job=>job.startsWith("man_")?"off":cvgRead(job)?"read":"sit";
function cvgJob(who,job){
  const p=CVG.design.players.filter(x=>x.who!==who),order=CVG.meta.players.map(x=>x[0]);
  if(job)p.push({who,job,rule:cvgFirst(job)});
  CVG.design.players=p.sort((a,b)=>order.indexOf(a.who)-order.indexOf(b.who));cvgDraw();
}
function cvgRule(who,rule){CVG.design.players.find(x=>x.who===who).rule=rule;cvgDraw()}
async function cvgSave(){
  try{CVG.meta.saved=(await api("/api/coverage_save",{name:CVG.name,design:CVG.design})).saved;toast("Coverage saved");cvgDraw()}catch(e){toast(e.message,true)}
}
async function cvgDelete(i){
  try{CVG.meta.saved=(await api("/api/coverage_delete",{name:CVG.meta.saved[i].name})).saved;cvgDraw()}catch(e){toast(e.message,true)}
}
async function cvgOpen(i){
  const f=CVG.meta.saved[i];
  try{CVG.meta=await api("/api/coverage?personnel="+encodeURIComponent(f.personnel));CVG.name=f.name;CVG.design={personnel:f.personnel,players:cvgCopy(f.players),reads:cvgCopy(f.reads||{})};cvgDraw()}catch(e){toast(e.message,true)}
}
async function cvgTest(){try{CVG.tested=JSON.stringify(CVG.design);await api("/api/coverage_test",{design:CVG.design});watchJob()}catch(e){toast(e.message,true)}}

/* attaque en bas (formation 2x2 d'exemple), défense en haut ; zones en cercles, individuelles en traits */
function cvgSvg(){
  const f=CVG.meta.field,W=f.width,top=20,bot=8;
  const X=dy=>W-(f.mid+dy),Y=dx=>top-dx;
  const recv={man_left_1:[-.8,21],man_left_2:[-.8,11],man_right_1:[-.8,-21],man_right_2:[-.8,-11],man_back:[-5,2.5]};
  let o=`<svg viewBox="0 0 ${W} ${top+bot}" style="width:100%;max-width:720px;user-select:none;border-radius:8px"><rect width="${W}" height="${top+bot}" fill="#0f2a1c"/>`;
  o+=`<line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="#2f81ff" stroke-width=".2"/><circle cx="${X(0)}" cy="${Y(-5)}" r=".7" fill="#fff"/>`;
  for(const [lab,dx,dy] of f.ol)o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r=".7" fill="#8793a6"/>`;
  for(const side of ["left","right"])if(CVG.design.players.some(x=>x.job.endsWith("third_"+side)||x.job==="poach_"+side||x.job==="man_"+side+"_3"))recv["man_"+side+"_3"]=[-.8,side==="left"?7:-7];
  for(const [dx,dy] of Object.values(recv))o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r=".8" fill="#e8ecf2"/>`;
  for(const r of CVG.design.players){
    const [,g,dx,dy]=CVG.meta.players.find(x=>x[0]===r.who);
    const z=CVG.meta.zones[r.job];
    if(z){
      const [depth,frac]=z,cx=frac===null?X(0):X(W*frac-f.mid),dash=r.rule==="match"?'stroke-dasharray=".7 .5"':"";
      o+=`<ellipse cx="${cx}" cy="${Y(depth)}" rx="${depth>=14?6:4.5}" ry="${depth>=14?3:2.2}" fill="#8ab4ff22" stroke="#8ab4ff" stroke-width=".15" ${dash}/><line x1="${X(dy)}" y1="${Y(dx)}" x2="${cx}" y2="${Y(depth)}" stroke="#8ab4ff" stroke-width=".12"/>`;
    }else if(recv[r.job]){
      const [tx,ty]=recv[r.job];
      o+=`<line x1="${X(dy)}" y1="${Y(dx)}" x2="${X(ty)}" y2="${Y(tx)}" stroke="#ffd166" stroke-width="${r.rule==="press"?.35:.15}"/>`;
    }else if(cvgRead(r.job)){
      const [tx,ty]=recv[(r.job.endsWith("left")?"man_left_":"man_right_")+(r.job.startsWith("read_third")||r.job.startsWith("poach")?3:2)];
      o+=`<line x1="${X(dy)}" y1="${Y(dx)}" x2="${X(ty)}" y2="${Y(tx)}" stroke="#c792ea" stroke-width=".15" stroke-dasharray=".7 .5"/>`;
    }
  }
  for(const [who,g,dx,dy] of CVG.meta.players){
    const r=CVG.design.players.find(x=>x.who===who);
    o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r=".95" fill="${!r?"#56627a":r.job.startsWith("man_")?"#ffd166":cvgRead(r.job)?"#c792ea":"#8ab4ff"}"/><text x="${X(dy)}" y="${Y(dx)+.3}" font-size=".8" font-weight="700" text-anchor="middle" fill="#0a0e14">${who.toUpperCase()}</text>`;
  }
  return o+"</svg>";
}
function cvgResult(){
  const r=CVG.result;if(!r||!r.custom)return "";
  const same=!CVG.tested||CVG.tested===JSON.stringify(CVG.design);
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.run.toFixed(1)}</td><td>${x.best_run.toFixed(1)}</td><td>${x.pass.toFixed(1)}</td><td>${x.best_pass.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: the offense's best answer is shut down.</b>`,bad:`<b class="warn">Weak: it gives up clearly more than Cover 3.</b>`,ok:`<b class="good">Balanced.</b>`}[r.verdict];
  return `<div class="card"><h2>Coverage test</h2>${same?"":`<p class="warn">You changed the coverage since this test.</p>`}<p>${word}</p>
    <table><thead><tr><th>Yards allowed per snap</th><th>Runs</th><th>Best run</th><th>Passes</th><th>Best pass</th></tr></thead><tbody>${row("Your coverage",r.custom)}${row("Cover 3",r.base)}</tbody></table>
    <p class="muted fs12">Same players, base front, no blitz${r.look==="trips"?", offense in trips":""}. An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
function cvgDraw(){
  const m=CVG.meta,d=CVG.design;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const rows=m.players.map(([who])=>{
    const r=d.players.find(x=>x.who===who);
    return `<tr><td><b>${who.toUpperCase()}</b></td><td><select onchange="cvgJob('${who}',this.value)">${opt("","Not in coverage",r?r.job:"")}${Object.entries(m.jobs).map(([k,v])=>opt(k,v,r&&r.job)).join("")}</select></td>
      <td>${r&&cvgRead(r.job)?`<span class="muted">side rule</span>`:r?`<select onchange="cvgRule('${who}',this.value)">${Object.entries(r.job.startsWith("man_")?m.man_rules:m.zone_rules).map(([k,v])=>opt(k,v,r.rule)).join("")}</select>`:""}</td></tr>`}).join("");
  $("#main").innerHTML=`<div class="card"><h2>Coverage designer</h2>
    <p class="muted fs12">Choose who covers and give each one a zone or a man, with a rule. The pressure you call decides who rushes: a rusher leaves his assignment empty, and a player with no assignment who does not rush sits in a short zone. Receivers are counted from the sideline in; if there is nobody at that number, the defender plays the short zone on that side. A new or changed coverage starts unlearned.</p>
    <div class="row mb8"><label class="muted">Personnel <select onchange="cvgPersonnel(this.value)">${m.personnel.map(x=>opt(x,x,d.personnel)).join("")}</select></label>
      <label class="muted">Start from <select onchange="if(this.value)cvgPreset(this.value)"><option value="">…</option>${Object.keys(m.presets).map(x=>opt(x,x,"")).join("")}</select></label>
      <b>${d.players.length} in coverage</b></div>
    <div class="row mb8">${["left","right"].map(side=>`<span class="muted">Offense ${side}:</span> ${["man","zone","palms","quarters"].map(st=>`<button class="btn" onclick="cvgSide('${side}','${st}')">${st[0].toUpperCase()+st.slice(1)}</button>`).join(" ")}`).join("</div><div class=\"row mb8\">")}</div>
    ${cvgSvg()}
    ${cvgReads()}${cvgReads3()}
    <table><thead><tr><th>Player</th><th>Assignment</th><th>Rule</th></tr></thead><tbody>${rows}</tbody></table>
    <div class="row" style="margin-top:10px"><button class="btn" onclick="cvgTest()">Test this coverage</button>
      <input placeholder="Name your coverage" maxlength="30" value="${esc(CVG.name)}" oninput="CVG.name=this.value" style="width:170px">
      <button class="btn primary" onclick="cvgSave()">Save</button></div>
    <h3 style="font-size:13px">My coverages</h3>${m.saved.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · ${x.players.length} in coverage · known ${x.mastery==null?"?":Math.round(x.mastery)} / 100</span><span class="ml-auto"><button class="btn" onclick="cvgOpen(${i})">Open</button> <button class="btn" onclick="cvgDelete(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No coverage of your own yet.</p>`}
  </div>${cvgResult()}`;
}
