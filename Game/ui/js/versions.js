/* ---------- Versions du jeu : hardcore, light, custom (Game/versions.py) — carte de My Profile, et choix à la création d'une partie ---------- */
const VER={tpl:null,mode:null,version:"hardcore",tasks:{},features:{},open:false};
const verCards=(list,cur,fn)=>`<div class="teams vers" role="radiogroup" aria-label="Game version">${list.map(v=>`<button class="${v.id===cur?"sel":""}" role="radio" aria-checked="${v.id===cur}" onclick="${fn}('${v.id}')"><b>${esc(v.label)}</b><div class="muted fs12 fw4">${esc(v.text)}</div></button>`).join("")}</div>`;
/* un choix à deux positions : à vous, ou au staff */
const verRow=(t,fn)=>`<div class="vrow"><span><b>${esc(t.label)}</b><span class="muted fs12">${t.delegated?`Left to ${esc(t.to)}`:"You decide"}</span></span>
  <span class="vsw" role="group" aria-label="${esc(t.label)}"><button class="${t.delegated?"":"on"}" aria-pressed="${!t.delegated}" onclick="${fn}('${t.key}',false)">Me</button><button class="${t.delegated?"on":""}" aria-pressed="${t.delegated}" onclick="${fn}('${t.key}',true)">Staff</button></span></div>`;
const verFeature=(f,fn)=>`<div class="vrow"><span><b>${esc(f.label)}</b><span class="muted fs12">${esc(f.text)}</span></span><span class="vsw" role="group" aria-label="${esc(f.label)}"><button class="${f.on?"on":""}" aria-pressed="${f.on}" onclick="${fn}('${f.key}',true)">On</button><button class="${f.on?"":"on"}" aria-pressed="${!f.on}" onclick="${fn}('${f.key}',false)">Off</button></span></div>`;
const verPanel=(groups,features,fnTask,fnFeat)=>`<div class="vgrid">${groups.map(g=>`<div><h3>${esc(g.label)}</h3>${g.tasks.map(t=>verRow(t,fnTask)).join("")}</div>`).join("")}</div>
  <details class="mt10" ${VER.feat?"open":""} ontoggle="VER.feat=this.open"><summary><b>What is in the game</b> <span class="muted fs12">Turn off what you do not care about</span></summary><div class="vgrid">${[0,1].map(i=>`<div>${features.filter((_,k)=>k%2===i).map(f=>verFeature(f,fnFeat)).join("")}</div>`).join("")}</div></details>`;

/* en cours de partie */
async function versionCard(){
  let d;try{d=await api("/api/version")}catch(e){return""}
  const n=d.groups.reduce((a,g)=>a+g.tasks.length,0),mine=d.groups.reduce((a,g)=>a+g.tasks.filter(t=>!t.delegated).length,0);
  if(!n)return"";
  return `<div class="card" id="verCard"><h2>Game version</h2>
    ${verCards(d.versions,d.version,"verPick")}
    <p class="muted">You run ${mine} of ${n} tasks. You can change your mind at any time. The other 31 teams always play by the same rules as you.</p>
    <details ${VER.open||d.version==="custom"?"open":""} ontoggle="VER.open=this.open"><summary><b>Who does what</b></summary>${verPanel(d.groups,d.features,"verTask","verFeat")}</details></div>`;
}
async function verDo(path,body){try{await api(path,body);cache={};const y=scrollY;S=await api("/api/state");renderNav();await vProfile();scrollTo(0,y);updateNextSub()}catch(e){toast(e.message,true)}}
function verPick(v){if(v==="custom"){VER.open=true;const d=document.querySelector("#verCard details");if(d)d.open=true;return}verDo("/api/version_set",{version:v})}
const verTask=(key,on)=>verDo("/api/delegation_set",{key,delegated:on});
const verFeat=(key,on)=>verDo("/api/feature_set",{key,on});

/* à la création d'une partie : ce module sera-t-il coupé ? */
const VER_LIGHT_OFF=["playbook_learning","team_chemistry"];
const verOff=k=>!!k&&(VER.version==="light"?VER_LIGHT_OFF.includes(k):VER.version==="custom"&&VER.features[k]===false);
async function verSetup(){
  if(!VER.tpl||VER.mode!==MODE){VER.tpl=await api("/api/version_template?mode="+MODE);VER.mode=MODE;VER.tasks={...VER.tpl.light}}
  const t=VER.tpl,groups=t.groups.map(g=>({...g,tasks:g.tasks.filter(x=>x.key!=="locker"||!verOff("team_chemistry")).map(x=>({...x,delegated:!!VER.tasks[x.key]}))})),features=t.features.map(f=>({...f,on:VER.features[f.key]!==false}));
  return `<div class="card"><h2>Game version</h2>${verCards(t.versions,VER.version,"verNew")}
    ${VER.version==="light"?`<p class="muted">You keep: ${t.groups.flatMap(g=>g.tasks).filter(x=>!t.light[x.key]).map(x=>esc(x.label.charAt(0).toLowerCase()+x.label.slice(1))).join(", ")}.<br>Out of the game, for all 32 teams: team chemistry (morale, captains) and learning the playbook.</p>`:""}
    ${VER.version==="custom"?verPanel(groups,features,"verNewTask","verNewFeat"):""}<p class="muted mb0">You can change this at any time in My Profile.</p></div>`;
}
const verNew=v=>{VER.version=v;vSetup()},verNewTask=(k,on)=>{VER.tasks[k]=on;vSetup()},verNewFeat=(k,on)=>{VER.features[k]=on;vSetup()};
const verPayload=()=>({version:VER.version,delegation:VER.version==="custom"?VER.tasks:null,features:VER.version==="custom"?VER.features:null});

/* semaine légère : l'adversaire, ce que le staff a préparé, et le match */
const isOut=k=>((S.overview||{}).delegated||[]).includes(k);
function quickWeekCard(m,wd){
  const g=m.next_game,f=m.focus||{},names=(opts,ids)=>(ids||[]).map(i=>((opts||[]).find(o=>o.id===i)||{}).label||i).filter(Boolean);
  const off=names(f.offense_options,f.offense),def=names(f.defense_options,f.defense);
  return `<div class="card"><div class="row"><h2 class="m0">${m.playoffs?esc(m.round||"Playoffs"):`Week ${m.week}`}: ${g.at_home?"vs":"at"} ${esc(g.opponent)}</h2>${slotChip((wd&&wd.game||{}).slot)}</div>
    ${off.length||def.length?`<p class="my4 muted">Your staff's plan: ${[off.length?"attack with "+off.map(x=>x.toLowerCase()).join(" and "):"",def.length?"defend with "+def.map(x=>x.toLowerCase()).join(" and "):""].filter(Boolean).join("; ")}.</p>`:`<p class="my4 muted">Your staff has prepared the game.</p>`}
    ${matchButtons(m)}</div>`;
}
