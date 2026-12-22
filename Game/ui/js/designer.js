/* ---------- Play designer : votre formation, un jeu, les tracés libres (Game/play_designer.py) ---------- */
let DSG=null;                                   // survit au rafraîchissement qui suit un test (cache est alors vidé)
async function vDesigner(){
  try{
    if(!DSG||DSG.team!==S.team){
      const m=await api("/api/designer");
      DSG={team:S.team,meta:m,design:{...m.start,play:"smash",side:"left",choice:0,changes:{}},name:"",fname:""};
    }else{const m=await api("/api/designer?personnel="+DSG.design.personnel);DSG.meta.saved=m.saved;DSG.meta.my_formations=m.my_formations;DSG.meta.my_concepts=m.my_concepts}
    DSG.result=await api("/api/designer_result");
  }catch(e){toast(e.message,true);return}
  await dsgPreview();
}
async function dsgPreview(){
  try{DSG.prev=await api("/api/designer_preview",{design:DSG.design});DSG.design=DSG.prev.design}catch(e){toast(e.message,true)}
  if(DSG.prev)dsgDraw();
}
function dsgSet(k,v){DSG.design[k]=v;if(k==="side")DSG.design.choice=0;dsgPreview()}
const dsgCopy=x=>JSON.parse(JSON.stringify(x));
function dsgPlay(v){
  const d=DSG.design;d.changes={};d.choice=0;DSG.drawing=null;
  if(v.startsWith("c:")){const {mastery,...c}=DSG.meta.my_concepts.find(x=>x.name===v.slice(2));d.concept=dsgCopy(c)}else{delete d.concept;d.play=v}
  dsgPreview();
}

/* ---- concepts créés : la liste des rôles est l'ordre de lecture du QB ---- */
function dsgNewConcept(){
  let n=1;const used=(DSG.meta.my_concepts||[]).map(x=>x.name);while(used.includes(n>1?"New concept "+n:"New concept"))n++;
  DSG.design.concept={name:n>1?"New concept "+n:"New concept",depth:"auto",play_action:false,rollout:false,others:"default",roles:[{who:"n1",route:"slant",need:"any"},{who:"n2",route:"flat",need:"any"}]};
  DSG.design.changes={};DSG.drawing=null;dsgPreview();
}
function dsgNewRunConcept(){
  let n=1;const used=(DSG.meta.my_concepts||[]).map(x=>x.name);while(used.includes(n>1?"New run "+n:"New run"))n++;
  DSG.design.concept={kind:"run",name:n>1?"New run "+n:"New run",hole:"b",scheme:"inside_zone",pullers:"none",action:"straight",carrier:"back",roles:[]};
  DSG.design.changes={};DSG.drawing=null;dsgPreview();
}
function dsgLine(spot,v){const c=DSG.design.concept;c.line={...(c.line||{})};if(v==="block")delete c.line[spot];else c.line[spot]=v;DSG.drawing=null;dsgPreview()}
function dsgConcept(k,v){DSG.design.concept[k]=v;DSG.drawing=null;dsgPreview()}
function dsgRole(i,k,v){
  if(k==="route"&&v==="draw"){DSG.drawing={role:i,pts:[],settle:false};dsgDraw();return}
  DSG.design.concept.roles[i][k]=v;DSG.drawing=null;dsgPreview();
}
function dsgAddRole(){
  const r=DSG.design.concept.roles,at=DSG.prev.who||{},taken=r.map(x=>at[x.who]);
  const unused=Object.keys(DSG.meta.concept_options.who).filter(w=>!r.some(x=>x.who===w));
  const who=unused.find(w=>at[w]&&!taken.includes(at[w]))||unused[0];             // d'abord un joueur que cette formation a vraiment
  r.push(DSG.design.concept.kind==="run"?{who,job:"block",need:"any"}:{who,route:"hitch",need:"any"});DSG.drawing=null;dsgPreview();
}
function dsgDelRole(i){DSG.design.concept.roles.splice(i,1);DSG.drawing=null;dsgPreview()}
function dsgMoveRole(i){const r=DSG.design.concept.roles;[r[i-1],r[i]]=[r[i],r[i-1]];DSG.drawing=null;dsgPreview()}
async function dsgSaveConcept(){
  try{const r=await api("/api/designer_concept_save",{concept:DSG.design.concept});DSG.meta.my_concepts=r.my_concepts;DSG.meta.saved=r.saved;delete cache.playbook;toast("Concept saved");dsgPreview()}catch(e){toast(e.message,true)}
}
async function dsgDeleteConcept(i){
  try{DSG.meta.my_concepts=(await api("/api/designer_concept_delete",{name:DSG.meta.my_concepts[i].name})).my_concepts;dsgDraw()}catch(e){toast(e.message,true)}
}
function dsgOpenConcept(i){dsgPlay("c:"+DSG.meta.my_concepts[i].name)}

/* ---- tracé dessiné : on clique les points sur le terrain, mesurés depuis le joueur du rôle ---- */
function dsgDrawLabel(){
  const w=DSG.drawing;if(!w)return null;
  if(w.label)return w.label;
  const labs=Object.keys(DSG.prev.core);return labs[w.role]||null;
}
function dsgApplyDrawing(){
  const w=DSG.drawing;if(!w.pts.length)return;
  const route="path:"+w.pts.map(p=>p.join(",")).join(";")+(w.settle?"!":"");
  if(w.label)DSG.design.changes[w.label]=route;else DSG.design.concept.roles[w.role].route=route;
  dsgPreview();
}
function dsgPoint(dx,dy){
  const w=DSG.drawing,lab=dsgDrawLabel();
  if(!lab){toast("This role has no player on this formation: change the role first",true);return}
  if(w.pts.length>=DSG.meta.concept_options.max_waypoints){toast("4 points at most",true);return}
  const s=DSG.design.spots.find(x=>x[0]===lab), half=v=>Math.round(v*2)/2, cl=(v,a,b)=>Math.max(a,Math.min(b,v));
  w.pts.push([cl(half(dx-s[2]),0,40),cl(half((dy-s[3])*DSG.prev.inward[lab]),-30,30)]);
  dsgApplyDrawing();
}
function dsgDrawStart(label){DSG.drawing={label,pts:[],settle:false};dsgDraw()}
function dsgRoute(label,route){if(route==="draw"){dsgDrawStart(label);return}DSG.drawing=null;if(route)DSG.design.changes[label]=route;else delete DSG.design.changes[label];dsgPreview()}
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
function dsgLoad(i){DSG.drawing=null;const {name,...d}=DSG.meta.saved[i];DSG.design=JSON.parse(JSON.stringify(d));DSG.name=name;dsgPreview()}

/* terrain : la gauche de l'attaque (dy > 0) est à gauche de l'écran, l'en-but adverse en haut */
function dsgSvg(close){                              // close : gros plan sur la ligne (concepts de course)
  const f=DSG.meta.field,d=DSG.design,p=DSG.prev,W=f.width,bot=14;
  const top=Math.max(14,...p.routes.flatMap(r=>r.pts.map(q=>q[0])))+3;
  if(!close)DSG.view={top,W,mid:f.mid};
  const X=dy=>W-(f.mid+dy), Y=dx=>top-dx;
  let o=`<svg ${close?"":'id="dsgfield"'} viewBox="${close?`${W-f.mid-13} ${top-8} 26 16`:`0 0 ${W} ${top+bot}`}" style="width:100%;max-width:640px;touch-action:none;user-select:none;border-radius:8px"><rect width="${W}" height="${top+bot}" fill="#0f2a1c"/>`;
  for(let k=-10;k<=top;k+=5)o+=`<line x1="0" x2="${W}" y1="${Y(k)}" y2="${Y(k)}" stroke="${k?"#fff":"#2f81ff"}" stroke-opacity="${k?.08:.8}" stroke-width="${k?.2:.35}"/>`;
  const spot=Object.fromEntries([...d.spots,...f.ol.map(([lab,dx,dy])=>[lab,"OL",dx,dy]),["QB","QB",f.qb[d.snap],0]].map(s=>[s[0],s]));
  for(const r of p.routes){
    const s=spot[r.label], pts=[[s[2],s[3]],...r.pts], core=r.label in p.core;
    const col=r.kind==="run"?"#3ddc97":r.kind==="pull"?"#c58bff":r.kind==="block"?"#8793a6":core?"#f2b84b":"#fff";
    o+=`<path d="${pts.map((q,i)=>(i?"L":"M")+X(q[1])+" "+Y(q[0])).join("")}" fill="none" stroke="${col}" stroke-width="${close?.18:.4}" ${r.kind==="run"?'stroke-dasharray="1.4 .8"':""}/>`;
    const e=pts[pts.length-1];
    o+=r.kind==="block"||r.settle?`<line x1="${X(e[1])-1}" x2="${X(e[1])+1}" y1="${Y(e[0])}" y2="${Y(e[0])}" stroke="${col}" stroke-width="${close?.25:.6}"/>`:`<circle cx="${X(e[1])}" cy="${Y(e[0])}" r=".5" fill="${col}"/>`;
  }
  for(const [lab,dx,dy] of f.ol)o+=`<circle cx="${X(dy)}" cy="${Y(dx)}" r="1.05" fill="${GRP_COLOR.OL}"/>`+(close?`<text x="${X(dy)}" y="${Y(dx)+.35}" font-size=".9" font-weight="700" text-anchor="middle" fill="#0a0e14">${lab}</text>`:"");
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
  svg.onpointerdown=e=>{
    if(DSG.drawing){const q=at(e),v=DSG.view;e.preventDefault();dsgPoint(v.top-q.y,v.W-q.x-v.mid);return}
    g=e.target.closest("g[data-lab]");if(g){svg.setPointerCapture(e.pointerId);e.preventDefault()}};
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
  const same=dsgStable(r.design)===dsgStable(dsgKey());
  const row=(n,x)=>`<tr><td>${n}</td><td>${x.unprepared.toFixed(1)}</td><td>${x.value.toFixed(1)}</td></tr>`;
  const word={too_strong:`<b class="bad">Too strong: it still gains against a defense that expects it.</b>`,bad:`<b class="warn">Weak: it gains little even against an unprepared defense.</b>`,ok:`<b class="good">Balanced.</b>`}[r.custom.verdict];
  const tg=r.tags&&r.custom.kind==="pass"?(r.tags.too_strong?`<p><b class="bad">Tags too strong: a correct "beater" tag adds ${r.tags.gain.toFixed(1)} yards per snap (normal: about 1).</b></p>`
    :`<p class="muted fs12">Offense tags (cover 2 beater, man beater...): the right tag adds ${r.tags.gain.toFixed(1)} yards, a wrong one costs ${r.tags.cost.toFixed(1)}.</p>`):"";
  return `<div class="card"><h2>Play test</h2>${same?"":`<p class="warn">You changed the play since this test.</p>`}<p>${word}</p>${tg}
    <table><thead><tr><th>Yards per snap</th><th>Unprepared defense</th><th>Prepared defense</th></tr></thead><tbody>${row("Your play",r.custom)}${row(r.design.concept?(r.design.concept.kind==="run"?"Book run of the same family":"Book pass of the same depth"):"Original play",r.base)}</tbody></table>
    <p class="muted fs12">An interception or lost fumble counts as -45 yards. The warning never blocks you.</p></div>`;
}
/* la conception dans la forme que le serveur renvoie avec le résultat (mêmes clés, même ordre) */
const dsgStable=x=>JSON.stringify(x,(k,v)=>v&&typeof v==="object"&&!Array.isArray(v)?Object.fromEntries(Object.entries(v).sort()):v);
function dsgKey(){const d=DSG.design;return {...(d.concept?{concept:d.concept}:{}),...(d.motion?{motion:d.motion}:{}),play:d.play,personnel:d.personnel,snap:d.snap,side:d.side,choice:d.choice,changes:d.changes,spots:d.spots}}
function dsgRouteName(r){const [b,...mods]=r.split("+");return [b.startsWith("path:")||b.startsWith("abs:")?"drawn":b.replace(/_/g," "),...mods].join(" · ")}
/* arbre des tracés : les familles, puis les options du tracé choisi (break, fin, release, bloc) */
function dsgFamilies(cur){
  const base=cur.split("+")[0];
  return DSG.meta.families.map(f=>`<optgroup label="${esc(f.label)}">${f.routes.map(r=>`<option value="${r.id}" ${r.id===base?"selected":""}>${esc(r.label)}</option>`).join("")}</optgroup>`).join("");
}
function dsgMods(route,group,call){
  if(!route||route==="block")return "";
  const mods=route.split("+").slice(1);
  return `<div class="row" style="gap:4px;margin-top:3px">${DSG.meta.mods.filter(c=>c.id!=="block"||group!=="WR"||mods.some(m=>c.options.some(o=>o.id===m))).map(c=>
    `<select class="fs12" title="${c.label}" onchange="${call}'${c.id}',this.value)"><option value="">${c.label}: —</option>${c.options.map(o=>`<option value="${o.id}" ${mods.includes(o.id)?"selected":""}>${esc(o.label)}</option>`).join("")}</select>`).join("")}</div>`;
}
function dsgWithMod(route,cat,value){
  const [base,...mods]=route.split("+"),ids=DSG.meta.mods.find(c=>c.id===cat).options.map(o=>o.id);
  return [base,...mods.filter(m=>!ids.includes(m)),...(value?[value]:[])].join("+");
}
function dsgOthersMod(cat,v){dsgConcept("others",dsgWithMod(DSG.design.concept.others,cat,v))}
function dsgRoleMod(i,cat,v){const r=DSG.design.concept.roles[i];r.route=dsgWithMod(r.route,cat,v);dsgPreview()}
function dsgFreeRoute(label){                                  // la retouche, sinon le tracé par défaut du joueur
  const ch=DSG.design.changes[label];if(ch)return ch;
  const r=(DSG.prev.assigned||{})[label]||"";return r.startsWith("abs:")?"":r;
}
function dsgFreeMod(label,cat,v){const r=dsgFreeRoute(label);if(!r)return;DSG.design.changes[label]=dsgWithMod(r,cat,v);dsgPreview()}
/* concept de course : trou, schéma de bloc, linemen qui tirent, porteur, tâches */
function dsgRunEditor(c){
  const m=DSG.meta,o=m.concept_options,r=m.run_options,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const pick=(k,title)=>`<label class="muted">${title} <select onchange="dsgConcept('${k}',this.value)">${Object.entries(r[k]).map(([v,l])=>opt(v,l,c[k])).join("")}</select></label>`;
  const jobs=(group,cur)=>Object.entries(r.jobs).filter(([k])=>k===cur||!group||r.can[group].includes(k)).map(([k,v])=>`<option value="${k}" title="${esc(r.help[k])}" ${k===cur?"selected":""}>${esc(v)}</option>`).join("");
  const group=x=>{const s=DSG.design.spots.find(y=>y[0]===(p.who||{})[x.who]);return s?s[1]:""};
  const hint=j=>`<div class="muted fs12">${esc(r.help[j])}</div>`;
  const line=Object.entries(r.line).map(([k,v])=>{const j=(c.line||{})[k]||"block";return `<tr><td>${esc(v)}</td><td><select onchange="dsgLine('${k}',this.value)">${jobs("OL",j)}</select>${hint(j)}</td></tr>`}).join("");
  const rows=c.roles.map((x,i)=>`<tr><td><select onchange="dsgRole(${i},'who',this.value)">${Object.entries(o.who).map(([k,v])=>opt(k,v+(p.who&&p.who[k]?" · "+p.who[k]:" · none here"),x.who)).join("")}</select></td>
    <td><select onchange="dsgRole(${i},'job',this.value)">${jobs(group(x),x.job)}</select>${hint(x.job)}</td>
    <td><select onchange="dsgRole(${i},'need',this.value)">${Object.entries(o.needs).map(([k,v])=>opt(k,v,x.need)).join("")}</select></td>
    <td><button class="btn" onclick="dsgDelRole(${i})">✕</button></td></tr>`).join("");
  return `<div class="card"><h2>Run concept editor</h2>
    <p class="muted fs12">A new or redesigned concept starts unlearned: it gets practised with your offense every week. Players without a task block as usual.</p>
    <div class="row mb8"><label class="muted">Name <input maxlength="30" value="${esc(c.name)}" onchange="dsgConcept('name',this.value)" style="width:170px"></label>
      ${pick("hole","Hole")}${pick("scheme","Blocking")}${pick("pullers","Pull")}${pick("action","Backfield")}${pick("carrier","Ball carrier")}</div>
    <table class="mb8"><thead><tr><th>Lineman</th><th>Assignment</th></tr></thead><tbody>${line}</tbody></table>
    ${rows?`<table><thead><tr><th>Player</th><th>Task</th><th>Alignment</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:""}
    <div class="row" style="margin-top:10px"><button class="btn" ${c.roles.length<o.max_roles?"":"disabled"} onclick="dsgAddRole()">Add a task</button> <button class="btn primary" onclick="dsgSaveConcept()">Save concept</button></div></div>`;
}
function dsgEditor(){
  const c=DSG.design.concept;if(!c)return "";
  if(c.kind==="run")return dsgRunEditor(c);
  const m=DSG.meta,o=m.concept_options,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const routes=cur=>(cur.startsWith("path:")?opt(cur.split("+")[0],"drawn route",cur.split("+")[0]):"")+opt("draw","✏️ draw it…","")+opt("block","block",cur)+dsgFamilies(cur);
  const group=r=>{const s=DSG.design.spots.find(x=>x[0]===(p.who||{})[r.who]);return s?s[1]:""};
  const rows=c.roles.map((r,i)=>`<tr><td>${i+1}</td><td><select onchange="dsgRole(${i},'who',this.value)">${Object.entries(o.who).map(([k,v])=>opt(k,v+(p.who&&p.who[k]?" · "+p.who[k]:" · none here"),r.who)).join("")}</select></td>
    <td><select onchange="dsgRole(${i},'route',this.value)">${routes(r.route)}</select>${dsgMods(r.route,group(r),`dsgRoleMod(${i},`)}</td>
    <td><select onchange="dsgRole(${i},'need',this.value)">${Object.entries(o.needs).map(([k,v])=>opt(k,v,r.need)).join("")}</select></td>
    <td><button class="btn" ${i?"":"disabled"} onclick="dsgMoveRole(${i})">↑</button> <button class="btn" ${c.roles.length>1?"":"disabled"} onclick="dsgDelRole(${i})">✕</button></td></tr>`).join("");
  return `<div class="card"><h2>Concept editor</h2>
    <p class="muted fs12">Roles are listed in the quarterback's read order. A new or redesigned concept starts unlearned: it gets practised with your offense every week.</p>
    <div class="row mb8"><label class="muted">Name <input maxlength="30" value="${esc(c.name)}" onchange="dsgConcept('name',this.value)" style="width:170px"></label>
      <label class="muted">Depth <select onchange="dsgConcept('depth',this.value)">${["auto","short","intermediate","deep"].map(x=>opt(x,x,c.depth)).join("")}</select></label>
      <label class="muted"><input type="checkbox" ${c.play_action?"checked":""} onchange="dsgConcept('play_action',this.checked)"> Play action</label>
      <label class="muted"><input type="checkbox" ${c.rollout?"checked":""} onchange="dsgConcept('rollout',this.checked)"> QB rolls out (left)</label>
      <label class="muted">Other players <select onchange="dsgConcept('others',this.value)">${opt("default","default routes",c.others)}${opt("block","block",c.others)}${dsgFamilies(c.others)}</select></label>${c.others==="default"?"":dsgMods(c.others,"WR","dsgOthersMod(")}</div>
    <table><thead><tr><th>Read</th><th>Player</th><th>Route</th><th>Alignment</th><th></th></tr></thead><tbody>${rows}</tbody></table>
    <div class="row" style="margin-top:10px"><button class="btn" ${c.roles.length<o.max_roles?"":"disabled"} onclick="dsgAddRole()">Add a role</button> <button class="btn primary" onclick="dsgSaveConcept()">Save concept</button></div></div>`;
}
function dsgDraw(){
  const m=DSG.meta,d=DSG.design,p=DSG.prev;
  const opt=(v,l,cur)=>`<option value="${esc(v)}" ${String(v)===String(cur)?"selected":""}>${esc(l)}</option>`;
  const concepts=[...new Set(p.plays.map(x=>x.concept))];
  const plays=(p.plays.some(x=>x.id===d.play)?"":opt(d.play,"— pick a play —",d.play))+concepts.map(c=>`<optgroup label="${esc(c)}">${p.plays.filter(x=>x.concept===c).map(x=>opt(x.id,x.label+(x.kind==="run"?" (run)":""),d.play)).join("")}</optgroup>`).join("");
  const cur=d.concept?{kind:d.concept.kind||"pass"}:p.plays.find(x=>x.id===d.play), sides=p.sides||[];
  const mine=m.my_concepts||[];
  const own=(d.concept&&!mine.some(x=>x.name===d.concept.name)?opt("c:"+d.concept.name,d.concept.name+" (not saved)","c:"+d.concept.name):"")
    +mine.map(x=>opt("c:"+x.name,x.name+(p.mine&&p.mine[x.name]&&!p.mine[x.name].ok?" (not from this formation)":""),d.concept?"c:"+d.concept.name:"")).join("");
  const rows=p.routes.length?d.spots.map(([lab])=>{
    if(cur&&cur.kind==="run")return "";
    const route=(p.assigned||{})[lab]||"block";
    const ch=d.changes[lab]||"",base=ch.split("+")[0],group=(d.spots.find(x=>x[0]===lab)||[])[1];
    const ctl=p.free.includes(lab)?`<select onchange="dsgRoute('${lab}',this.value)"><option value="">default</option>${base.startsWith("path:")?opt(base,"drawn route",base):""}${opt("draw","✏️ draw it…","")}${opt("block","block",ch)}${dsgFamilies(ch)}</select>${dsgMods(dsgFreeRoute(lab),group,`dsgFreeMod('${lab}',`)}`
      :`<span class="muted">${p.covered.includes(lab)?"covered: must block":"required by the concept"}</span>`;
    return `<tr><td><b>${lab}</b></td><td>${esc(dsgRouteName(route))}</td><td>${ctl}</td></tr>`}).join(""):"";
  const tool=["formation","concept","play"].includes(CUS.tool)?CUS.tool:"play";
  const TITLE={formation:"Create a formation",concept:"Create a concept",play:"Create a play"}[tool];
  const INTRO={formation:"Drag your five skill players to a new alignment (7 must stay on the line), name it and save it. The list shows which concepts it allows.",
    concept:"Design a pass or a run concept: who runs which route, in the quarterback's read order. A new concept starts unlearned and is practised with your offense every week.",
    play:"Pick a concept, adjust its free routes on a formation, test it and save it as a play. Saved plays appear when you call plays in a live match; simulated games ignore them."}[tool];
  const conceptHint=tool==="concept"&&!d.concept?`<p class="muted">Start a new pass or run concept below, or open one of yours.</p>`:"";
  const adjust=tool==="formation"?"":`${DSG.drawing?`<div class="row mb8"><b class="warn">Drawing ${esc(dsgDrawLabel()||"?")}: click up to 4 points on the field.</b>
          <label class="muted"><input type="checkbox" ${DSG.drawing.settle?"checked":""} onchange="DSG.drawing.settle=this.checked;DSG.drawing.pts.length?dsgApplyDrawing():dsgDraw()"> stops at the end</label>
          <button class="btn primary" onclick="DSG.drawing=null;dsgDraw()">Done</button></div>`:""}`;
  const playBlock=tool==="play"?`<div class="row mb8"><label class="muted">Play <select onchange="dsgPlay(this.value)">${own?`<optgroup label="My concepts">${own}</optgroup>`:""}${d.concept?plays.replace(/ selected/g,""):plays}</select></label>
          ${sides.length>1?`<label class="muted">Side <select onchange="dsgSet('side',this.value)">${sides.map(x=>opt(x,x,d.side)).join("")}</select></label>`:""}
          <label class="muted" title="Saved with the play. Formation + motion is one look: the defense remembers which plays come out of it.">Motion <select onchange="dsgSet('motion',this.value)">${opt("","none",d.motion||"")}${(m.motions||[]).filter(x=>!cur||x.kinds.includes(cur.kind||"pass")).map(x=>opt(x.id,x.label,d.motion||"")).join("")}</select></label>
          ${p.choices>1?`<label class="muted">Variant <select onchange="dsgSet('choice',+this.value)">${Array.from({length:p.choices},(_,i)=>opt(i,i+1,d.choice)).join("")}</select></label>`:""}</div>
        ${p.errors.map(e=>`<p class="bad">${esc(e)}</p>`).join("")}
        ${rows?`<table><thead><tr><th>Player</th><th>Route</th><th></th></tr></thead><tbody>${rows}</tbody></table>`:""}
        <div class="row" style="margin-top:10px"><button class="btn" onclick="dsgTest()" ${p.routes.length?"":"disabled"}>Test this play</button>
          <input placeholder="Name your play" maxlength="40" value="${esc(DSG.name)}" oninput="DSG.name=this.value" style="width:170px">
          <button class="btn primary" onclick="dsgSave()" ${p.routes.length?"":"disabled"}>Save</button></div>`:(tool==="concept"?`${p.errors.map(e=>`<p class="bad">${esc(e)}</p>`).join("")}`:"");
  const conceptBlock=tool==="concept"?`<h3 style="font-size:13px">My concepts</h3>
        <div class="row mb8"><button class="btn primary" onclick="dsgNewConcept()">New pass concept</button> <button class="btn primary" onclick="dsgNewRunConcept()">New run concept</button></div>
        ${mine.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">known ${x.mastery==null?"?":Math.round(x.mastery)} / 100</span><span class="ml-auto"><button class="btn" onclick="dsgOpenConcept(${i})">Open</button> <button class="btn" onclick="dsgDeleteConcept(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No concept of your own yet.</p>`}`:"";
  const formationBlock=tool==="formation"?`<h3 style="font-size:13px">My formations</h3>
        <div class="row mb8"><input placeholder="Name your formation" maxlength="40" value="${esc(DSG.fname)}" oninput="DSG.fname=this.value" style="width:170px">
          <button class="btn primary" onclick="dsgSaveFormation()" ${p.concepts.length?"":"disabled"}>Save formation</button></div>
        ${(m.my_formations||[]).map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.personnel)} · ${esc(x.snap.replace("_"," "))}</span><span class="ml-auto"><button class="btn" onclick="dsgOpenFormation(${i})">Open</button> <button class="btn" onclick="dsgDeleteFormation(${i})">Delete</button></span></div>`).join("")||`<p class="muted">No saved formation yet.</p>`}
        ${p.concepts.length?`<details class="mb8"><summary>Concepts this formation allows: ${p.concepts.filter(c=>c.ok).length} / ${p.concepts.length}</summary>${p.concepts.map(c=>`<div class="fs12 ${c.ok?"good":"muted"}">${c.ok?"✓":"✗"} ${esc(c.label)}${c.ok?"":" — "+esc(c.reason)}</div>`).join("")}</details>`:""}`:"";
  const playsBlock=tool==="play"?`<h3 style="font-size:13px">My plays</h3>${m.saved.length?m.saved.map((x,i)=>`<div class="row mb8"><b>${esc(x.name)}</b><span class="muted">${esc(x.concept?x.concept.name:x.play.replace(/_/g," "))} · ${esc(x.personnel)}</span><span class="ml-auto"><button class="btn" onclick="dsgLoad(${i})">Open</button> <button class="btn" onclick="dsgDelete(${i})">Delete</button></span></div>`).join(""):`<p class="muted">No saved play yet.</p>`}`:"";
  custMain().innerHTML=`<div class="card"><h2>${TITLE}</h2>
    <p class="muted fs12">${INTRO}</p>
    <div class="row mb8">
      <label class="muted">Personnel <select onchange="dsgPreset(this.value,DSG.meta.formation)">${m.personnel.map(x=>opt(x.id,x.label,d.personnel)).join("")}</select></label>
      <label class="muted">Start from <select onchange="dsgPreset(DSG.design.personnel,this.value)"><option value="">custom</option>${m.formations.map(x=>opt(x.id,x.label+" · "+x.snap.replace("_"," "),"")).join("")}</select></label>
      <label class="muted">Snap <select onchange="dsgSet('snap',this.value)">${m.snaps.map(x=>opt(x.id,x.label,d.snap)).join("")}</select></label></div>
    <div class="grid2"><div>${dsgSvg()}${d.concept&&d.concept.kind==="run"?`<p class="muted fs12" style="margin-top:8px">Blocking close-up</p>${dsgSvg(true)}`:""}<p class="muted fs12">${d.concept&&d.concept.kind==="run"?"Green: ball carrier. Purple: pulling linemen. Grey: blocks.":"Yellow: routes the concept requires. White: free routes. Red ring: covered player, cannot catch."}</p></div>
      <div>${adjust}${conceptHint}${playBlock}
        ${conceptBlock}
        ${formationBlock}
        ${playsBlock}
      </div></div></div>${tool==="concept"?dsgEditor():""}${tool==="play"?dsgResult():""}`;
  dsgDrag();
}
