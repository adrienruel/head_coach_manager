/* ---------- Play designer : votre formation, un jeu, les tracés libres (Game/play_designer.py) ---------- */
let DSG=null;                                   // survit au rafraîchissement qui suit un test (cache est alors vidé)
async function vDesigner(){
  try{
    if(!DSG||DSG.team!==S.team){
      const m=await api("/api/designer");
      DSG={team:S.team,meta:m,design:{...m.start,play:"smash",side:"left",choice:0,changes:{}},name:"",fname:""};
    }else{const m=await api("/api/designer?personnel="+DSG.design.personnel);DSG.meta.saved=m.saved;DSG.meta.my_formations=m.my_formations}
    DSG.result=await api("/api/designer_result");
  }catch(e){toast(e.message,true);return}
  await dsgPreview();
}
async function dsgPreview(){
  try{DSG.prev=await api("/api/designer_preview",{design:DSG.design});DSG.design=DSG.prev.design}catch(e){toast(e.message,true);return}
  dsgDraw();
}
function dsgSet(k,v){DSG.design[k]=v;if(k==="play"){DSG.design.changes={};DSG.design.choice=0}if(k==="side")DSG.design.choice=0;dsgPreview()}
function dsgRoute(label,route){if(route)DSG.design.changes[label]=route;else delete DSG.design.changes[label];dsgPreview()}
async function dsgPreset(personnel,formation){
  try{const m=await api(`/api/designer?personnel=${personnel}&formation=${formation}`);DSG.meta=m;Object.assign(DSG.design,m.start,{changes:{}});dsgPreview()}catch(e){toast(e.message,true)}
}
async function dsgTest(){try{await api("/api/designer_test",{design:DSG.design});watchJob()}catch(e){toast(e.message,true)}}
async function dsgSave(){
  try{DSG.meta.saved=(await api("/api/designer_save",{name:DSG.name,design:DSG.design})).saved;delete cache.playbook;toast("Play saved");dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgDelete(i){
  try{DSG.meta.saved=(await api("/api/designer_delete",{name:DSG.meta.saved[i].name})).saved;delete cache.playbook;dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgSaveFormation(){
  try{DSG.meta.my_formations=(await api("/api/designer_formation_save",{name:DSG.fname,design:DSG.design})).my_formations;toast("Formation saved");dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgDeleteFormation(i){
  try{DSG.meta.my_formations=(await api("/api/designer_formation_delete",{name:DSG.meta.my_formations[i].name})).my_formations;dsgDraw()}catch(e){toast(e.message,true)}
}
async function dsgOpenFormation(i){
  const {name,...f}=JSON.parse(JSON.stringify(DSG.meta.my_formations[i]));
  try{const m=await api("/api/designer?personnel="+f.personnel);DSG.meta=m;Object.assign(DSG.design,f,{changes:{}});DSG.fname=name;dsgPreview()}catch(e){toast(e.message,true)}
}
function dsgLoad(i){const {name,...d}=DSG.meta.saved[i];DSG.design=JSON.parse(JSON.stringify(d));DSG.name=name;dsgPreview()}

/* terrain : la gauche de l'attaque (dy > 0) est à gauche de l'écran, l'en-but adverse en haut */
function dsgSvg(){
  const f=DSG.meta.field,d=DSG.design,p=DSG.prev,W=f.width,bot=14;
  const top=Math.max(14,...p.routes.flatMap(r=>r.pts.map(q=>q[0])))+3;
  DSG.view={top,W,mid:f.mid};
  const X=dy=>W-(f.mid+dy), Y=dx=>top-dx;
  let o=`<svg id="dsgfield" viewBox="0 0 ${W} ${top+bot}" style="width:100%;max-width:640px;touch-action:none;user-select:none;border-radius:8px"><rect width="${W}" height="${top+bot}" fill="#0f2a1c"/>`;
  for(let k=-10;k<=top;k+=5)o+=`<line x1="0" x2="${W}" y1="${Y(k)}" y2="${Y(k)}" stroke="${k?"#fff":"#2f81ff"}" stroke-opacity="${k?.08:.8}" stroke-width="${k?.2:.35}"/>`;
  const spot=Object.fromEntries(d.spots.map(s=>[s[0],s]));
  for(const r of p.routes){
    const s=spot[r.label], pts=[[s[2],s[3]],...r.pts], core=r.label in p.core;
    const col=r.kind==="run"?"#3ddc97":r.kind==="block"?"#8793a6":core?"#f2b84b":"#fff";
    o+=`<path d="${pts.map((q,i)=>(i?"L":"M")+X(q[1])+" "+Y(q[0])).join("")}" fill="none" stroke="${col}" stroke-width=".4" ${r.kind==="run"?'stroke-dasharray="1.4 .8"':""}/>`;
    const e=pts[pts.length-1];
    o+=r.kind==="block"||r.settle?`<line x1="${X(e[1])-1}" x2="${X(e[1])+1}" y1="${Y(e[0])}" y2="${Y(e[0])}" stroke="${col}" stroke-width=".6"/>`:`<circle cx="${X(e[1])}" cy="${Y(e[0])}" r=".5" fill="${col}"/>`;
  }
  for(const [lab,dx,dy] of f.ol)o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r="1.05" fill="${GRP_COLOR.OL}"/>`;
  o+=`<circle cx="${X(0)}" cy="${Y(f.qb[d.snap])}" r="1.05" fill="${GRP_COLOR.QB}"/>`;
  for(const [lab,g,dx,dy] of d.spots){
    const covered=p.covered.includes(lab);
    o+=`<g data-lab="${lab}" transform="translate(${X(dy)} ${Y(dx)})" style="cursor:grab"><circle r="2.2" fill="transparent"/><circle r="1.35" fill="${GRP_COLOR[g]}" stroke="${covered?"#ff5c5c":"#0a0e14"}" stroke-width="${covered?.45:.3}"/><text y=".55" font-size="1.4" font-weight="700" text-anchor="middle" fill="#0a0e14">${lab.replace(/\d/g,"")}</text></g>`;
  }
  return o+"</svg>";
}
function dsgDrag(){
  const svg=$("#dsgfield");if(!svg)return;
  let g=null;
  const at=e=>new DOMPoint(e.clientX,e.clientY).matrixTransform(svg.getScreenCTM().inverse());
  svg.onpointerdown=e=>{g=e.target.closest("g[data-lab]");if(g){svg.setPointerCapture(e.pointerId);e.preventDefault()}};
  svg.onpointermove=e=>{if(g){const q=at(e);g.setAttribute("transform",`translate(${q.x} ${q.y})`)}};
  svg.onpointerup=e=>{
    if(!g)return;
    const q=at(e),v=DSG.view,s=DSG.design.spots.find(x=>x[0]===g.dataset.lab);g=null;
    let dx=v.top-q.y; const dy=v.W-q.x-v.mid;
    dx=dx>-0.8?-0.4:dx>-2?-1.2:Math.round(dx*2)/2;             // aimanté : sur la ligne, juste en retrait, sinon au demi-yard
    s[2]=dx;s[3]=Math.round(dy*2)/2;dsgPreview();
  };
}
function dsgResult(){
  const r=DSG.result;if(!r||!r.custom)return "";
  const same=JSON.stringify(r.design)===JSON.stringify(dsgKey());
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.unprepared.toFixed(1)}</td><td>${x.value.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: it still gains against a defense that expects it.</b>`,bad:`<b class="warn">Weak: it gains little even against an unprepared defense.</b>`,ok:`<b class="good">Balanced.</b>`}[r.custom.verdict];
  return `<div class="card"><h2>Play test</h2>${same?"":`<p class="warn">You changed the play since this test.</p>`}<p>${word}</p>
    <table><thead><tr><th>Yards per snap</th><th>Unprepared defense</th><th>Prepared defense</th></tr></thead><tbody>${row("Your play",r.custom)}${row("Original play",r.base)}</tbody></table>
    <p class="muted fs12">An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
/* la conception dans la forme que le serveur renvoie avec le résultat (mêmes clés, même ordre) */
function dsgKey(){const d=DSG.design;return {play:d.play,personnel:d.personnel,snap:d.snap,side:d.side,choice:d.choice,changes:d.changes,spots:d.spots}}
function dsgDraw(){
  const m=DSG.meta,d=DSG.design,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const concepts=[...new Set(p.plays.map(x=>x.concept))];
  const plays=(p.plays.some(x=>x.id===d.play)?"":opt(d.play,"— pick a play —",d.play))+concepts.map(c=>`<optgroup label="${esc(c)}">${p.plays.filter(x=>x.concept===c).map(x=>opt(x.id,x.label+(x.kind==="run"?" (run)":""),d.play)).join("")}</optgroup>`).join("");
  const cur=p.plays.find(x=>x.id===d.play), sides=cur?Object.keys(cur.sides):[];
  const rows=p.routes.length?d.spots.map(([lab])=>{
    if(cur&&cur.kind==="run")return "";
    const route=(p.assigned||{})[lab]||"block";
    const ctl=p.free.includes(lab)?`<select onchange="dsgRoute('${lab}',this.value)"><option value="">default</option>${m.routes.map(r=>opt(r,r.replace(/_/g," "),d.changes[lab])).join("")}</select>`
      :`<span class="muted">${p.covered.includes(lab)?"covered: must block":"required by the concept"}</span>`;
    return `<tr><td><b>${lab}</b></td><td>${esc(route.replace(/_/g," "))}</td><td>${ctl}</td></tr>`}).join(""):"";
  $("#main").innerHTML=`<div class="card"><h2>Play designer</h2>
    <p class="muted fs12">Drag your five skill players, pick a play, adjust the free routes. 7 players must be on the line. Saved plays appear when you call plays in a live match; simulated games ignore them.</p>
    <div class="row mb8">
      <label class="muted">Personnel <select onchange="dsgPreset(this.value,DSG.meta.formation)">${m.personnel.map(x=>opt(x.id,x.label,d.personnel)).join("")}</select></label>
      <label class="muted">Start from <select onchange="dsgPreset(DSG.design.personnel,this.value)"><option value="">custom</option>${m.formations.map(x=>opt(x.id,x.label+" · "+x.snap.replace("_"," "),"")).join("")}</select></label>
      <label class="muted">Snap <select onchange="dsgSet('snap',this.value)">${m.snaps.map(x=>opt(x.id,x.label,d.snap)).join("")}</select></label></div>
    <div class="grid2"><div>${dsgSvg()}<p class="muted fs12">Yellow: routes the concept requires. White: free routes. Red ring: covered player, cannot catch.</p></div>
      <div><div class="row mb8"><label class="muted">Play <select onchange="dsgSet('play',this.value)">${plays}</select></label>
          ${sides.length>1?`<label class="muted">Side <select onchange="dsgSet('side',this.value)">${sides.map(x=>opt(x,x,d.side)).join("")}</select></label>`:""}
          ${p.choices>1?`<label class="muted">Variant <select onchange="dsgSet('choice',+this.value)">${Array.from({length:p.choices},(_,i)=>opt(i,i+1,d.choice)).join("")}</select></label>`:""}</div>
        ${p.errors.map(e=>`<p class="bad">${esc(e)}</p>`).join("")}
        ${rows?`<table><thead><tr><th>Player</th><th>Route</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:""}
        <div class="row" style="margin-top:10px"><button class="btn" onclick="dsgTest()" ${p.routes.length?"":"disabled"}>Test this play</button>
          <input placeholder="Name your play" maxlength="40" value="${esc(DSG.name)}" oninput="DSG.name=this.value" style="width:170px">
          <button class="btn primary" onclick="dsgSave()" ${p.routes.length?"":"disabled"}>Save</button></div>
        <h3 style="font-size:13px">My formations</h3>
        <div class="row mb8"><input placeholder="Name your formation" maxlength="40" value="${esc(DSG.fname)}" oninput="DSG.fname=this.value" style="width:170px">
          <button class="btn primary" onclick="dsgSaveFormation()" ${p.concepts.length?"":"disabled"}>Save formation</button></div>
        ${(m.my_formations||[]).map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · ${esc(x.snap.replace("_"," "))}</span><span class="ml-auto"><button class="btn" onclick="dsgOpenFormation(${i})">Open</button> <button class="btn" onclick="dsgDeleteFormation(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No saved formation yet.</p>`}
        ${p.concepts.length?`<details class="mb8"><summary>Concepts this formation allows: ${p.concepts.filter(c=>c.ok).length} / ${p.concepts.length}</summary>${p.concepts.map(c=>`<div class="fs12 ${c.ok?"good":"muted"}">${c.ok?"✓":"✗"} ${esc(c.label)}${c.ok?"":" — "+esc(c.reason)}</div>`).join("")}</details>`:""}
        <h3 style="font-size:13px">My plays</h3>${m.saved.length?m.saved.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.play.replace(/_/g," "))} · ${esc(x.personnel)}</span><span class="ml-auto"><button class="btn" onclick="dsgLoad(${i})">Open</button> <button class="btn" onclick="dsgDelete(${i})">Delete</button></span></div>`).join(""):`<p class="muted">No saved play yet.</p>`}
      </div></div></div>${dsgResult()}`;
  dsgDrag();
}
