/* ---------- Create your playbook : création rapide ou de zéro (Game/playbook_create.py) ---------- */
const PBC={side:"offense",mode:null,step:0,seed:0,d:null,data:null,labels:{}};
const PBC_STEPS=["Formations","Runs & passes","Tendencies","Review"];
const PBC_TEND={run_pass:["Run or pass","Run","Pass"],pass_depth:["Pass depth","Short","Deep"],play_action:["Play action","Rare","Often"],trick_plays:["Trick plays","Never","Often"],tempo:["Tempo","Slow","Fast"],blitz:["Blitz","Rare","Often"],man_zone:["Coverage","Zone","Man"]};

function pbcOpen(side){
  side=side||"offense";
  if(!(PBC.keep&&PBC.d&&PBC.side===side)){PBC.side=side;PBC.mode=null;PBC.step=0;PBC.d=null}      // au retour d'un dessin, la saisie en cours est reprise
  PBC.keep=false;go("pbcreate")
}
async function vPbCreate(){
  try{PBC.data=await api("/api/playbook_builder?side="+PBC.side)}catch(e){toast(e.message,true);return}
  pbcDraw();
}
function pbcDraw(){
  const v=PBC.data;
  const sides=[["offense","Offense"],["defense","Defense"]].map(([k,n])=>`<button class="pbtab ${PBC.side===k?"on":""}" onclick="pbcOpen('${k}')">${n}</button>`).join("");
  let body;
  if(!v.can)body=`<div class="card"><p class="muted m0">This playbook is not yours to write: it belongs to your coaches.</p></div>`;
  else if(!PBC.mode)body=pbcStart(v);
  else if(PBC.mode==="quick")body=pbcQuick(v);
  else body=pbcScratch(v);
  $("#main").innerHTML=`<div class="card"><div class="row jsb"><h2 class="m0">Create your playbook</h2><button class="btn" onclick="go('playbook')">Back to My playbook</button></div>
    <div class="pbtabs">${sides}</div></div>${body}`;
}
function pbcStart(v){
  const c=v.current;
  const now=c?`<div class="card bd-accent"><div class="row" style="gap:8px"><h3 class="m0">Your ${PBC.side} playbook</h3><span class="chip">${esc(c.scheme)}</span><span class="chip">${c.mode==="quick"?"Quick creation":"Built from scratch"}</span>
      <button class="btn primary ml-auto" onclick="pbcEdit()">Edit it</button><button class="btn" onclick="pbcRemove()">Delete it</button></div></div>`:"";
  return now+`<div class="grid2"><div class="card"><h3 class="mt0">Quick creation</h3><p class="muted">Pick a system and get a ready-made version of it, with your own favourite plays and habits. You can reroll it and change anything.</p>
      <button class="btn primary" onclick="pbcPickMode('quick')">Quick creation</button></div>
    <div class="card"><h3 class="mt0">From scratch</h3><p class="muted">${PBC.side==="offense"?"Choose every formation, run and pass concept yourself, use the ones you draw, and set how often you call what.":"Not available on defense yet: use the quick creation."}</p>
      <button class="btn primary" ${PBC.side==="offense"?"":"disabled"} onclick="pbcPickMode('scratch')">Start from scratch</button></div></div>`;
}
function pbcBlank(v){
  return {mode:PBC.mode,scheme:v.default_scheme,tend:{...v.tend},fav:[],habits:[],play_action:50,pass_by:{},runs:[],concepts:[],formations:{},my_formations:[],my_concepts:[],forms:[],blitz:[]};
}
async function pbcPickMode(mode){
  PBC.mode=mode;PBC.step=0;PBC.seed=0;PBC.d=pbcBlank(PBC.data);PBC.labels={};
  if(mode==="quick")await pbcRoll(PBC.d.scheme);else pbcDraw();
}
function pbcEdit(){
  const c=PBC.data.current;
  PBC.mode=c.mode;PBC.step=0;PBC.labels={...c.labels};
  PBC.d={...pbcBlank(PBC.data),...JSON.parse(JSON.stringify(c))};
  pbcDraw();
}
async function pbcRoll(scheme){
  try{
    const r=await api("/api/playbook_quick",{side:PBC.side,scheme,seed:PBC.seed});
    PBC.d={...pbcBlank(PBC.data),...r};PBC.labels=r.labels||{};pbcDraw();
  }catch(e){toast(e.message,true)}
}
function pbcReroll(){PBC.seed++;pbcRoll(PBC.d.scheme)}
/* une version rapide retouchée à la main devient un playbook complet : ses jeux et ses formations sont repris */
function pbcCustomize(){
  const d=PBC.d, c=d.content||{runs:[],concepts:[],formations:{}};
  Object.assign(d,{mode:"scratch",runs:[...c.runs],concepts:[...c.concepts],formations:{...c.formations},forms:(d.forms||[]).filter(f=>f in c.formations)});
  PBC.mode="scratch";PBC.step=0;pbcDraw();
}
const pbcName=k=>{const v=PBC.data, x=[...(v.runs||[]),...(v.passes||[]),...(v.coverages||[]),...(v.blitzes||[])].find(i=>i.id===k);return x?x.label:PBC.labels[k]||k.replace(/_/g," ")};
function pbcQuick(v){
  const d=PBC.d, off=PBC.side==="offense";
  const chips=l=>l.length?l.map(k=>`<span class="chip">${esc(pbcName(k))}</span>`).join(" "):`<span class="muted">none</span>`;
  const sit=id=>(v.habit_situations.find(s=>s.id===id)||{label:id}).label;
  return `<div class="card"><div class="row" style="gap:8px"><label>System <select onchange="PBC.seed=0;pbcRoll(this.value)">${v.schemes.map(s=>`<option ${s===d.scheme?"selected":""}>${esc(s)}</option>`).join("")}</select></label>
      <button class="btn" onclick="pbcReroll()">Another version</button></div>
    <h3 class="mb4">Favourite ${off?"plays":"coverages"}</h3><div class="row" style="gap:4px;flex-wrap:wrap">${chips(d.fav||[])}</div>
    ${off?`<h3 class="mb4">Favourite formations</h3><div class="row" style="gap:4px;flex-wrap:wrap">${(d.forms||[]).map(f=>`<span class="chip">${esc((v.formations.find(x=>x.id===f)||{label:f}).label)}</span>`).join(" ")}</div>`
      :`<h3 class="mb4">Favourite blitzes</h3><div class="row" style="gap:4px;flex-wrap:wrap">${chips(d.blitz||[])}</div>`}
    <h3 class="mb4">Habits</h3>${(d.habits||[]).map(h=>`<div>${esc(sit(h.when))}: <b>${esc(h.play==="blitz"?"Blitz":pbcName(h.play))}</b></div>`).join("")||`<span class="muted">none</span>`}
    <h3 class="mb4">Tendencies</h3>${pbcSliders()}
    <div class="row" style="gap:8px;margin-top:12px"><button class="btn primary" onclick="pbcSave()">Use this playbook</button>${off?`<button class="btn" onclick="pbcCustomize()">Change plays and formations</button>`:""}</div></div>`;
}
function pbcSliders(){
  const d=PBC.d, v=PBC.data;
  const keys=PBC.side==="offense"?["run_pass","pass_depth","play_action","trick_plays","tempo"]:Object.keys(v.tend);
  return keys.map(k=>{const [name,lo,hi]=PBC_TEND[k]||[k,"Low","High"], val=k==="play_action"?d.play_action:(d.tend[k]??50);
    return `<div class="row" style="gap:8px;margin:4px 0"><span style="width:110px">${name}</span><span class="muted" style="width:50px;text-align:right">${lo}</span>
      <input type="range" min="0" max="100" value="${val}" aria-label="${name}" style="flex:1;max-width:320px" onchange="pbcTend('${k}',+this.value)" oninput="this.nextElementSibling.nextElementSibling.textContent=this.value">
      <span class="muted" style="width:50px">${hi}</span><b style="width:30px">${val}</b></div>`}).join("");
}
function pbcTend(k,val){if(k==="play_action")PBC.d.play_action=val;else PBC.d.tend[k]=val}
/* ---- de zéro ---- */
function pbcScratch(v){
  const tabs=PBC_STEPS.map((n,i)=>`<button class="pbtab ${PBC.step===i?"on":""}" onclick="PBC.step=${i};pbcDraw()">${i+1}. ${n}</button>`).join("");
  const step=[pbcFormations,pbcPlays,pbcTendencies,pbcReview][PBC.step](v);
  return `<div class="card"><div class="row" style="gap:8px"><label>System <select onchange="PBC.d.scheme=this.value">${v.schemes.map(s=>`<option ${s===PBC.d.scheme?"selected":""}>${esc(s)}</option>`).join("")}</select></label>
      <span class="muted">Your system sets the protections and blocking your players are used to.</span></div><div class="pbtabs">${tabs}</div>${step}
    <div class="row" style="gap:8px;margin-top:12px">${PBC.step?`<button class="btn" onclick="PBC.step--;pbcDraw()">Previous</button>`:""}${PBC.step<3?`<button class="btn primary" onclick="PBC.step++;pbcDraw()">Next</button>`:""}</div></div>`;
}
/* les éditeurs de formation, concept et jeu sont ceux de « Customize playbook » ; la saisie en cours est gardée */
function pbcDrawOwn(tool){CUS.side="offense";CUS.tool=tool;PBC.keep=true;go("customize");toast("Draw it, save it, then come back with My playbook → Create your playbook.")}
function pbcToggle(key,id){const l=PBC.d[key], i=l.indexOf(id);if(i<0)l.push(id);else l.splice(i,1);pbcDraw()}
function pbcForm(id,w){if(w)PBC.d.formations[id]=+w;else{delete PBC.d.formations[id];PBC.d.forms=PBC.d.forms.filter(f=>f!==id)}pbcDraw()}
function pbcFavForm(id){const l=PBC.d.forms;if(l.includes(id))l.splice(l.indexOf(id),1);else{if(l.length>=2){toast("At most 2 favourite formations",true);return}l.push(id)}pbcDraw()}
function pbcFav(id){const l=PBC.d.fav;if(l.includes(id))l.splice(l.indexOf(id),1);else{if(l.length>=PBC.data.max_favorites){toast(`At most ${PBC.data.max_favorites} favourite plays`,true);return}l.push(id)}pbcDraw()}
const pbcStar=(on,call,title)=>`<button class="btn" title="${title}" aria-pressed="${on}" style="padding:0 6px" onclick="${call}">${on?"★":"☆"}</button>`;
function pbcFormations(v){
  const d=PBC.d;
  const rows=v.formations.map(f=>{const w=d.formations[f.id]||0;
    return `<tr><td><b>${esc(f.label)}</b> <span class="muted fs12">${f.run&&f.pass?"":f.run?"runs only":"passes only"}</span></td>
      <td><select aria-label="How often: ${esc(f.label)}" onchange="pbcForm('${f.id}',this.value)">${[[0,"Not in the book"],[0.5,"Rarely"],[1,"Normal"],[2,"Often"]].map(([k,n])=>`<option value="${k}" ${(w?(w<0.8?0.5:w<1.5?1:2):0)===k?"selected":""}>${n}</option>`).join("")}</select></td>
      <td>${w?pbcStar(d.forms.includes(f.id),`pbcFavForm('${f.id}')`,"Favourite formation (2 at most)"):""}</td></tr>`}).join("");
  const mine=v.my_formations.map(n=>`<label class="chip" style="cursor:pointer"><input type="checkbox" ${d.my_formations.includes(n)?"checked":""} onchange="pbcToggle('my_formations',this.dataset.n)" data-n="${esc(n)}"> ${esc(n)}</label>`).join(" ");
  return `<p class="muted">Which formations do you line up in, and how often? ★ marks a favourite.</p><div class="ox"><table><thead><tr><th>Formation</th><th>How often</th><th>★</th></tr></thead><tbody>${rows}</tbody></table></div>
    <h3 class="mb4">The formations you drew</h3><div class="row" style="gap:6px;flex-wrap:wrap">${mine||`<span class="muted">None yet.</span>`} <button class="btn" onclick="pbcDrawOwn('formation')">Draw a formation</button></div>`;
}
function pbcPlays(v){
  const d=PBC.d;
  const item=(key,x,note)=>`<div class="row" style="gap:6px;min-width:210px"><label style="cursor:pointer"><input type="checkbox" ${d[key].includes(x.id)?"checked":""} onchange="pbcToggle('${key}','${x.id}')"> ${esc(x.label)}${note?` <span class="muted fs12">${note}</span>`:""}</label>${d[key].includes(x.id)?pbcStar(d.fav.includes(x.id),`pbcFav('${x.id}')`,"Favourite play: called more often and installed at camp"):""}</div>`;
  const grid=l=>`<div style="display:grid;grid-template-columns:repeat(auto-fill,minmax(230px,1fr));gap:4px">${l.join("")}</div>`;
  const passes=[["short","Short"],["intermediate","Intermediate"],["deep","Deep"]].map(([k,n])=>{const l=v.passes.filter(p=>p.depth===k);return l.length?`<h3 class="mb4">${n} passes <span class="muted fs12">${l.filter(p=>d.concepts.includes(p.id)).length} picked</span></h3>${grid(l.map(p=>item("concepts",p,[p.play_action?"play action":"",p.trick?"trick":""].filter(Boolean).join(", "))))}`:""}).join("");
  const mine=v.my_concepts.map(c=>`<label class="chip" style="cursor:pointer"><input type="checkbox" ${d.my_concepts.includes(c.name)?"checked":""} onchange="pbcToggle('my_concepts',this.dataset.n)" data-n="${esc(c.name)}"> ${esc(c.name)} <span class="muted">${c.kind}</span></label>`).join(" ");
  return `<p class="muted">Only what you tick is called and practiced. At least ${v.minimums.runs} runs, ${v.minimums.passes} pass concepts, including ${v.minimums.depth} short and ${v.minimums.depth} intermediate. ★ marks a favourite (${d.fav.length}/${v.max_favorites}).</p>
    <h3 class="mb4">Runs <span class="muted fs12">${d.runs.length} picked</span></h3>${grid(v.runs.map(r=>item("runs",r)))}${passes}
    <h3 class="mb4">The concepts you drew</h3><div class="row" style="gap:6px;flex-wrap:wrap">${mine||`<span class="muted">None yet.</span>`} <button class="btn" onclick="pbcDrawOwn('concept')">Draw a concept</button></div>`;
}
function pbcHabit(when,play){PBC.d.habits=PBC.d.habits.filter(h=>h.when!==when);if(play)PBC.d.habits.push({when,play});if(PBC.d.habits.length>3){PBC.d.habits.shift();toast("At most 3 habits: the oldest one was removed")}pbcDraw()}
function pbcTendencies(v){
  const d=PBC.d;
  const by=v.pass_situations.map(s=>{const val=d.pass_by[s.id], on=val!==undefined;
    return `<div class="row" style="gap:8px;margin:4px 0"><span style="width:110px">${s.label}</span><label class="muted"><input type="checkbox" ${on?"checked":""} onchange="if(this.checked)PBC.d.pass_by['${s.id}']=PBC.d.tend.run_pass??50;else delete PBC.d.pass_by['${s.id}'];pbcDraw()"> set it</label>
      ${on?`<input type="range" min="0" max="100" value="${val}" aria-label="Pass share, ${s.label}" style="flex:1;max-width:260px" oninput="PBC.d.pass_by['${s.id}']=+this.value;this.nextElementSibling.textContent=this.value+'% pass'"><b>${val}% pass</b>`:`<span class="muted">the quarterback and situation decide</span>`}</div>`}).join("");
  const picked=[...v.runs.filter(r=>d.runs.includes(r.id)),...v.passes.filter(p=>d.concepts.includes(p.id))];
  const habits=v.habit_situations.map(s=>{const h=d.habits.find(x=>x.when===s.id);
    return `<div class="row" style="gap:8px;margin:4px 0"><span style="width:240px">${s.label}</span><select aria-label="Habit: ${s.label}" onchange="pbcHabit('${s.id}',this.value)"><option value="">no habit</option>${picked.map(p=>`<option value="${p.id}" ${h&&h.play===p.id?"selected":""}>${esc(p.label)}</option>`).join("")}</select></div>`}).join("");
  return `<h3 class="mb4">Overall</h3>${pbcSliders()}<h3 class="mb4">Pass share by situation</h3>${by}
    <h3 class="mb4">Habits <span class="muted fs12">3 at most</span></h3><p class="muted fs12 m0">A habit is the play you like to go to in that moment. Opponents who study your film can learn it.</p>${habits}`;
}
function pbcMissing(v){
  const d=PBC.d, m=v.minimums, out=[];
  if(d.runs.length<m.runs)out.push(`Pick at least ${m.runs} runs (${d.runs.length} so far).`);
  const np=d.concepts.length+d.my_concepts.length;
  if(np<m.passes)out.push(`Pick at least ${m.passes} pass concepts (${np} so far).`);
  for(const depth of ["short","intermediate"]){const n=v.passes.filter(p=>p.depth===depth&&d.concepts.includes(p.id)).length;if(n<m.depth)out.push(`Pick at least ${m.depth} ${depth} pass concepts (${n} so far).`)}
  const nf=Object.keys(d.formations).length+d.my_formations.length;
  if(nf<m.formations)out.push(`Pick or draw at least ${m.formations} formations (${nf} so far).`);
  return out;
}
function pbcReview(v){
  const d=PBC.d, todo=pbcMissing(v);
  const row=(k,t)=>`<tr><td class="muted">${k}</td><td>${t}</td></tr>`;
  return `<table class="infotab"><tbody>${row("System",esc(d.scheme))}${row("Formations",Object.keys(d.formations).length+d.my_formations.length)}${row("Runs",d.runs.length)}${row("Pass concepts",d.concepts.length+d.my_concepts.length)}${row("Favourite plays",d.fav.map(k=>esc(pbcName(k))).join(", ")||"none")}</tbody></table>
    ${todo.length?`<ul class="warn">${todo.map(t=>`<li>${esc(t)}</li>`).join("")}</ul>`:`<p class="good">Ready.</p>`}
    <button class="btn primary" ${todo.length?"disabled":""} onclick="pbcSave()">Use this playbook</button>`;
}
async function pbcSave(){
  const d={...PBC.d};delete d.content;delete d.labels;delete d.drawn;delete d.own;
  try{await api("/api/playbook_save",{side:PBC.side,design:d});PBC.mode=null;PBC.d=null;delete cache.playbook;delete cache.hcd;toast("Playbook saved");await refresh();go("pbcreate")}catch(e){toast(e.message,true)}
}
async function pbcRemove(){
  try{await api("/api/playbook_remove",{side:PBC.side});delete cache.playbook;await refresh();go("pbcreate")}catch(e){toast(e.message,true)}
}
async function pbcSkip(){
  try{await api("/api/playbook_skip",{});await refresh()}catch(e){toast(e.message,true)}
}
/* bandeau de début de partie */
function pbcBanner(){
  let box=document.getElementById("pbcBanner");
  const on=S&&S.playbook_setup&&tab!=="pbcreate";
  if(!on){if(box)box.remove();return}
  if(!box){box=document.createElement("div");box.id="pbcBanner";box.className="card bd-accent";box.style.margin="12px 22px 0";const main=$("#main");main.parentNode.insertBefore(box,main)}
  box.innerHTML=`<div class="row" style="gap:8px;flex-wrap:wrap"><b>New game: do you want your own playbook?</b><span class="muted">Create it now, or keep your coaches' one. You can do it later from My playbook.</span>
    <span class="ml-auto row" style="gap:8px"><button class="btn primary" onclick="pbcOpen('offense')">Create my playbook</button><button class="btn" onclick="pbcSkip()">Keep the coaches' playbook</button></span></div>`;
}
