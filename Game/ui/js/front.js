/* ---------- Front designer : votre ligne, vos linebackers et, au choix, vos corners et safeties (Game/front_designer.py) ---------- */
let FRT=null;                                     // survit au rafraîchissement qui suit un test
async function vFronts(){
  try{
    if(!FRT||FRT.team!==S.team){const m=await api("/api/front");FRT={team:S.team,meta:m,design:m.design,name:""}}
    else{const m=await api("/api/front?personnel="+encodeURIComponent(FRT.design.personnel));FRT.meta.saved=m.saved;FRT.meta.fronts=m.fronts}
    FRT.result=await api("/api/front_result");
  }catch(e){toast(e.message,true);return}
  await frtPreview();
}
async function frtPreview(){
  try{FRT.prev=await api("/api/front_preview",{design:FRT.design});if(!FRT.prev.error)FRT.design=FRT.prev.design}catch(e){toast(e.message,true)}
  if(FRT.prev)frtDraw();
}
async function frtStart(personnel,front){
  try{const m=await api(`/api/front?personnel=${encodeURIComponent(personnel)}&front=${front}`);FRT.meta=m;FRT.design=m.design;frtPreview()}catch(e){toast(e.message,true)}
}
/* stack : chaque linebacker derrière un lineman (le plus proche en largeur, un lineman par linebacker quand il y en a assez) */
function frtStack(){
  const sp=FRT.design.spots,dl=sp.filter(s=>s[1]==="DL").sort((a,b)=>a[3]-b[3]),lb=sp.filter(s=>s[1]==="LB").sort((a,b)=>a[3]-b[3]);
  if(!dl.length||!lb.length)return;
  const used=new Set();
  lb.forEach((l,i)=>{
    let k=lb.length>1?Math.round(i*(dl.length-1)/(lb.length-1)):Math.floor(dl.length/2);
    if(dl.length>=lb.length&&used.has(k)){const free=dl.map((_,j)=>j).filter(j=>!used.has(j)).sort((x,y)=>Math.abs(dl[x][3]-l[3])-Math.abs(dl[y][3]-l[3]));k=free[0]}
    used.add(k);l[3]=dl[k][3];l[2]=4.5;
  });
  frtPreview();
}
async function frtSave(){
  try{FRT.meta.saved=(await api("/api/front_save",{name:FRT.name,design:FRT.design})).saved;toast("Front saved");frtDraw()}catch(e){toast(e.message,true)}
}
async function frtDelete(i){
  try{FRT.meta.saved=(await api("/api/front_delete",{name:FRT.meta.saved[i].name})).saved;frtDraw()}catch(e){toast(e.message,true)}
}
function frtOpen(i){const f=FRT.meta.saved[i];FRT.name=f.name;FRT.design={personnel:f.personnel,spots:JSON.parse(JSON.stringify(f.spots))};frtStartList(f.personnel)}
async function frtStartList(personnel){
  try{FRT.meta.fronts=(await api("/api/front?personnel="+encodeURIComponent(personnel))).fronts;frtPreview()}catch(e){toast(e.message,true)}
}
const FRT_BACKS=["CB","S"],FRT_COLOR={DL:"#f2b84b",LB:"#3ddc97",CB:"#5aa9ff",S:"#c58bff"};
const frtTop=()=>FRT.design.spots.some(s=>FRT_BACKS.includes(s[1]))?20:12;
function frtBacks(){                                /* avec ou sans defensive backs : sans eux, la couverture les place */
  const sp=FRT.design.spots;
  if(sp.some(s=>FRT_BACKS.includes(s[1])))FRT.design.spots=sp.filter(s=>!FRT_BACKS.includes(s[1]));
  else FRT.design.spots=sp.concat(JSON.parse(JSON.stringify(FRT.meta.backs)));
  frtPreview();
}
async function frtTest(){try{await api("/api/front_test",{design:FRT.design});watchJob()}catch(e){toast(e.message,true)}}

/* l'attaque est en bas, la défense en haut ; gauche de l'attaque à gauche de l'écran */
function frtSvg(){
  const f=FRT.meta.field,W=f.width,top=frtTop(),bot=5;
  const X=dy=>W-(f.mid+dy),Y=dx=>top-dx;
  let o=`<svg id="frtfield" viewBox="6 0 ${W-12} ${top+bot}" style="width:100%;max-width:720px;touch-action:none;user-select:none;border-radius:8px"><rect x="0" width="${W}" height="${top+bot}" fill="#0f2a1c"/>`;
  o+=`<line x1="0" x2="${W}" y1="${Y(0)}" y2="${Y(0)}" stroke="#2f81ff" stroke-width=".2"/>`;
  for(const [lab,dx,dy] of f.ol)o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r=".7" fill="#8793a6"/>`;
  FRT.design.spots.forEach(([lab,g,dx,dy],i)=>{
    o+=`<g data-i="${i}" transform="translate(${X(dy)} ${Y(dx)})" style="cursor:grab"><circle r="1.6" fill="transparent"/><circle r=".85" fill="${FRT_COLOR[g]}"/><text y=".3" font-size=".7" font-weight="700" text-anchor="middle" fill="#0a0e14">${g}</text></g>`;
  });
  return o+"</svg>";
}
function frtDrag(){
  const svg=$("#frtfield");if(!svg)return;
  let g=null;
  const at=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
  svg.onpointerdown=e=>{g=e.target.closest("g[data-i]");if(g){svg.setPointerCapture(e.pointerId);e.preventDefault()}};
  svg.onpointermove=e=>{if(g){const q=at(e);g.setAttribute("transform",`translate(${q.x} ${q.y})`)}};
  svg.onpointerup=e=>{
    if(!g)return;
    const q=at(e),f=FRT.meta.field,s=FRT.design.spots[+g.dataset.i],half=v=>Math.round(v*2)/2,cl=(v,a,b)=>Math.max(a,Math.min(b,v));g=null;
    const [low,high]={DL:[0.5,2],LB:[1,8],CB:[0.5,15],S:[1,20]}[s[1]],wide=s[1]==="DL"?8:FRT_BACKS.includes(s[1])?20:14;
    s[2]=cl(half(frtTop()-q.y),low,high);s[3]=cl(half(f.width-q.x-f.mid),-wide,wide);frtPreview();
  };
}
function frtResult(){
  const r=FRT.result;if(!r||!r.custom)return "";
  const same=r.personnel===FRT.design.personnel&&JSON.stringify(r.spots)===JSON.stringify(FRT.design.spots);
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.run.toFixed(1)}</td><td>${x.best_run.toFixed(1)}</td><td>${x.pass.toFixed(1)}</td><td>${x.best_pass.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: even the offense's best answer gains much less than against the base front.</b>`,bad:`<b class="warn">Weak: it gives up clearly more than the base front.</b>`,ok:`<b class="good">Balanced.</b>`}[r.verdict];
  return `<div class="card"><h2>Front test</h2>${same?"":`<p class="warn">You changed the front since this test.</p>`}<p>${word}</p>
    <table><thead><tr><th>Yards allowed per snap</th><th>Runs</th><th>Best run</th><th>Passes</th><th>Best pass</th></tr></thead><tbody>${row("Your front",r.custom)}${row("Base front",r.base)}</tbody></table>
    <p class="muted fs12">Same players, Cover 3, no blitz. An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
function frtDraw(){
  const m=FRT.meta,d=FRT.design,p=FRT.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const names={one_gap:"one gap",two_gap:"two gap",edge:"edge rush"};
  const gaps=p.error?"":["left","right"].map(side=>`<tr><td>${side}</td>${p.gaps.filter(g=>g.side===side).map(g=>`<td class="${g.line+g.backers?"":"bad"}">${g.line+g.backers?[g.line?g.line+" DL":"",g.backers?g.backers+" LB":""].filter(Boolean).join(" + "):"open"}</td>`).join("")}</tr>`).join("");
  custMain().innerHTML=`<div class="card"><h2>Create a front</h2>
    <p class="muted fs12">Drag your linemen (yellow), linebackers (green) and, if you choose to place them, corners (blue) and safeties (purple): a safety in the box, deeper or shallower corners... The coverage you call still gives them their job (zone, man, deep half...). Without them, the coverage places the backs. A new or moved front starts unlearned. Saved fronts can be called in a live match; simulated games ignore them.</p>
    <div class="row mb8"><label class="muted">Personnel <select onchange="frtStart(this.value,'base')">${m.personnel.map(x=>opt(x,x,d.personnel)).join("")}</select></label>
      <label class="muted">Start from <select onchange="frtStart(FRT.design.personnel,this.value)"><option value="">custom</option>${m.fronts.map(x=>opt(x.id,x.label,"")).join("")}</select></label><button class="btn" title="Put each linebacker right behind a lineman (a 3-3 stack, an odd stack...)" onclick="frtStack()">Stack the linebackers</button>
      <button class="btn" title="Choose where the corners and safeties line up (a safety in the box, press or off corners). Off: the coverage places them." onclick="frtBacks()">${d.spots.some(s=>FRT_BACKS.includes(s[1]))?"Let the coverage place the backs":"Place the corners and safeties"}</button></div>
    ${frtSvg()}
    ${p.error?`<p class="bad">${esc(p.error)}</p>`:`<table><thead><tr><th>Offense side</th><th>A gap</th><th>B gap</th><th>C gap</th><th>Wide</th></tr></thead><tbody>${gaps}</tbody></table><p class="muted fs12">Line technique practised: ${names[p.technique]}. ${p.box.placed?`In the box: ${p.box.total} defenders (${p.box.safeties} safet${p.box.safeties===1?"y":"ies"})${p.box.total>=8?" · loaded box: runs are stopped, deep passes are exposed":""}.`:`In the box: ${p.box.total} defenders (safeties come from the coverage).`}</p>`}
    <div class="row" style="margin-top:10px"><button class="btn" onclick="frtTest()" ${p.error?"disabled":""}>Test this front</button>
      <input placeholder="Name your front" maxlength="30" value="${esc(FRT.name)}" oninput="FRT.name=this.value" style="width:170px">
      <button class="btn primary" onclick="frtSave()" ${p.error?"disabled":""}>Save</button></div>
    <h3 style="font-size:13px">My fronts</h3>${m.saved.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · known ${x.mastery==null?"?":Math.round(x.mastery)} / 100</span><span class="ml-auto"><button class="btn" onclick="frtOpen(${i})">Open</button> <button class="btn" onclick="frtDelete(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No front of your own yet.</p>`}
  </div>${frtResult()}`;
  frtDrag();
}
