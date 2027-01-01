/* ---------- Choix de l'équipe ---------- */
/* Accueil en étapes : menu (Nouvelle partie / Charger / Settings) -> mode de jeu + réglages de départ -> équipe (avec aperçu) ou scénario */
const goHomeStep=k=>{HOME.step=k;vSetup()};
const homeBack=(to,label)=>`<p><button class="btn" onclick="goHomeStep('${to}')">← ${label}</button></p>`;
async function vSetup(){
  const P=await api("/api/presets");MODES=P.modes;
  if(!cache.schemeList)try{cache.schemeList=await api("/api/schemes")}catch(e){}
  const templates=P.presets.filter(p=>p.kind==="template"&&!p.name.startsWith("scenario_")), saves=P.presets.filter(p=>p.kind==="save");
  if(!TPL||!templates.find(t=>t.name===TPL))TPL=P.default;
  if(!MODES.find(m=>m.id===MODE))MODE=MODES[0].id;
  const step=HOME.step, modeLabel=(MODES.find(m=>m.id===MODE)||{}).label||"";
  let html="";
  if(step==="menu"){
    html=`<div class="card"><h2>Draft GM</h2><p class="muted">At the start of every server, the game restarts from zero (the old one is kept in the 'autosave' preset).</p>
      <div class="teams"><button onclick="goHomeStep('mode')"><b>🆕 New game</b><div class="muted fs12 fw4">Game mode, then team or scenario.</div></button>
      <button onclick="goHomeStep('load')"><b>📂 Load</b><div class="muted fs12 fw4">${saves.length} Save(s).</div></button>
      <button onclick="goHomeStep('settings')"><b>⚙️ Settings</b><div class="muted fs12 fw4">Game engine, starting point.</div></button></div></div>`;
  }else if(step==="load"){
    html=homeBack("menu","Home")+(saves.length?`<div class="card"><h2>Saved games</h2>${presetTable(saves)}</div>`:`<div class="card muted">No save game.</div>`);
  }else if(step==="settings"){
    let eng="";try{eng=await engineCard()}catch(e){eng=""}
    html=homeBack("menu","Home")+`<div class="card"><h2>Settings</h2>${startSettings(templates)}</div>${eng}`;
  }else if(step==="mode"){
    html=homeBack("menu","Home")+`<div class="card"><h2>New game · game mode</h2><div class="teams">${MODES.map(m=>`<button class="${m.id===MODE?"sel":""}" onclick="MODE='${m.id}';vSetup()"><b>${esc(m.label)}</b><div class="muted fs12 fw4">${esc(m.detail||"")}</div></button>`).join("")}</div></div>
      ${await verSetup()}${charCard()}<div class="card"><h2>Starting type</h2><div class="teams">
        <button class="${START==="league"?"sel":""}" onclick="START='league';vSetup()"><b>🏟️ League established</b><div class="muted fs12 fw4">The rosters exist (simulated league over 25 years): offseason, re-signings, 7-round draft.</div></button>
        <button class="${START==="initial"?"sel":""}" onclick="START='initial';vSetup()"><b>🧱 Initial Draft</b><div class="muted fs12 fw4">All teams with 0 players: 53-round snake draft, no trades, all picks to their team.</div></button></div></div>
      <div class="card"><h2>Starting settings</h2>${startSettings(templates)}</div>
      <p><button class="btn primary" onclick="goHomeStep('pick')">Continue: ${esc(modeLabel)} →</button></p>`;
  }else{
    const teams=S.overview.teams, byDiv={};teams.forEach(t=>(byDiv[t.Division]??=[]).push(t));
    const scen=HOME.mode==="scenario";
    const tabs=`<div class="subnav"><button class="${scen?"":"on"}" onclick="HOME.mode='game';HOME.preview=null;vSetup()">🏈 Select a team</button><button class="${scen?"on":""}" onclick="HOME.mode='scenario';HOME.preview=null;vSetup()">🎬 Scenario</button></div>`;
    const sel=P.scenarios.find(x=>x.id===HOME.scenario);
    const teamBtns=(list,cur)=>`<div class="teams">${list.map(t=>`<button data-team="${esc(t)}" class="${cur===t?"sel":""}" onclick="previewTeam('${t}')"><b>${esc(t)}</b></button>`).join("")}</div>`;
    const body=scen?`<div class="card"><h2>Scenarios</h2>
        <div class="teams">${P.scenarios.map(x=>`<button class="${x.id===HOME.scenario?"sel":""}" onclick="pickScenario('${x.id}')"><b>${esc(x.label)}</b>${x.start_week?` · week ${x.start_week}`:""}<div class="muted fs12 fw4">${esc(x.detail)}</div>${x.warning?`<div style="font-size:12px;font-weight:400;color:#e0a030;margin-top:4px">${esc(x.warning)}</div>`:""}</button>`).join("")}</div></div>
        ${sel?(sel.teams&&sel.teams.length?`<div class="card"><h2>${esc(sel.label)} · Eligible teams</h2><p class="muted">Click on a team to see its roster, staff, and picks.</p>${teamBtns(sel.teams,HOME.preview)}</div><div id="teamPreview"></div>`
          :`<div class="card muted">${sel.teams?"No eligible teams in this league.":"Scenario not prepared: run \"python -m Game.make_base --scenarios-only\"."}</div>`):""}`
      :`${MODE==="career"?`<div class="card"><h2>Or receive offers</h2><p class="muted">The teams that fired their ${CHAR.side==="offense"?"offensive":"defensive"} coordinator at the end of last season make you an offer. You pick one when the game starts.</p><button class="btn primary" onclick="newGame(null)">Receive offers →</button></div>`:""}<p class="muted">Click on a team to see its roster, staff, and picks before starting.</p><div id="teamPreview"></div>
        ${Object.keys(byDiv).sort().map(d=>`<div class="card"><h2>${esc(d)}</h2><div class="teams">${byDiv[d].map(t=>`<button data-team="${esc(t.Team)}" class="${HOME.preview===t.Team?"sel":""}" onclick="previewTeam('${t.Team}')"><b>${esc(t.City)} ${esc(t.Team)}</b>${(S.overview.last_records||{}).records&&S.overview.last_records.records[t.Team]?`<div class="muted fs12 fw4">${S.overview.last_records.season}: ${S.overview.last_records.records[t.Team]}</div>`:""}</button>`).join("")}</div></div>`).join("")}`;
    html=homeBack("mode","Game Mode")+`<div class="card"><h2 class="m0">New game · ${esc(modeLabel)}${START==="initial"?" · Initial Draft":""}</h2>${tabs}</div>${body}`;
  }
  $("#main").innerHTML=html;
  HOME.scenarios=P.scenarios;
  if(step==="pick"&&HOME.preview&&(HOME.mode!=="scenario"||sel0(P)))renderPreview();
}
function startSettings(templates){
  return `<div class="row"><label>Starting point <select onchange="TPL=this.value;HOME.preview=null;HOME.data=null">${templates.map(t=>`<option value="${t.name}" ${t.name===TPL?"selected":""}>${esc(t.label)}</option>`).join("")}</select></label>
    ${templates.find(t=>t.name==="ready")?`<button class="btn" onclick="regenReady()">Regenerate starting offseason</button>`:""}</div>
    <p class="muted">A 'ready offseason' preset starts instantly; the starting league recalculates the offseason (1 to 2 min).</p>`;
}
const sel0=P=>P.scenarios.find(x=>x.id===HOME.scenario);
function pickScenario(id){HOME.scenario=id;HOME.preview=null;HOME.data=null;vSetup()}
const HOME={step:"menu",mode:"game",scenario:null,preview:null,data:null,tab:"players"};
async function previewTeam(team){
  HOME.preview=team;HOME.data=null;
  document.querySelectorAll("#main .teams button[data-team]").forEach(b=>b.classList.toggle("sel",b.dataset.team===team));
  await renderPreview();
  const el=document.getElementById("teamPreview");if(el)el.scrollIntoView({behavior:"smooth",block:"start"});
}
function previewPreset(){
  if(HOME.mode!=="scenario")return TPL;
  const x=(HOME.scenarios||[]).find(y=>y.id===HOME.scenario);return (x&&x.stage_preset)||TPL;
}
async function renderPreview(){
  const el=document.getElementById("teamPreview");if(!el||!HOME.preview)return;
  if(!HOME.data||HOME.data.team!==HOME.preview){try{HOME.data=await api("/api/team_preview?preset="+encodeURIComponent(previewPreset())+"&team="+encodeURIComponent(HOME.preview))}catch(e){toast(e.message,true);return}}
  const d=HOME.data, T=HOME.tab;
  const tab=(k,n)=>`<button class="${T===k?"on":""}" onclick="HOME.tab='${k}';renderPreview()">${n}</button>`;
  let body="";
  if(T==="players"){
    const by={};d.players.forEach(p=>(by[p.position]??=[]).push(p));
    body=`<div class="grid2">${Object.entries(by).map(([pos,list])=>`<div><h3>${posTag(pos)} <span class="muted">${list.length}</span></h3><table class="scores">${list.map(p=>`<tr><td>${esc(p.name)}</td><td class="num muted">${p.age} yrs</td><td class="num">${gr(p.grade)}</td><td class="num muted">${p.salary?money(p.salary):""}</td></tr>`).join("")}</table></div>`).join("")}</div>`;
  }else if(T==="staff"){
    body=`<table class="scores">${d.staff.map(c=>`<tr><td><b>${esc(ROLE_NAMES[c.role]||c.role)}</b></td><td>${esc(c.name)} <span class="muted">${c.age} yrs · ${esc(c.scheme)}</span></td><td class="num">${cl(c.rating,null,c.letter)}</td></tr>`).join("")||`<tr><td class="muted">No staff.</td></tr>`}</table>`;
  }else{
    const years=[...new Set(d.picks.map(p=>p.year))];
    body=years.map(y=>`<h3>Draft ${y}</h3><div class="row" style="gap:6px;flex-wrap:wrap">${d.picks.filter(p=>p.year===y).map(p=>`<span class="chip ${p.from!==d.team?"good":""}" title="Value ${p.value}">T${p.round}${p.from!==d.team?" (via "+esc(p.from)+")":""}</span>`).join("")}</div>`).join("")||`<p class="muted">No pick.</p>`;
  }
  el.innerHTML=`<div class="card bd-accent"><div class="row"><h2 class="m0">${esc(d.team)}</h2><span class="muted" title="Payroll of all current contracts; contracts that expire this offseason are excluded from the committed amount until you re-sign them">${d.players.length} players · payroll ${money(d.payroll)}${d.committed!=null&&d.committed<d.payroll?` (${money(d.committed)} after expiring deals)`:""}${d.cap?` · cap ${money(d.cap)}`:""} · ${d.picks.length} picks</span>
    <button class="btn primary" style="margin-left:auto" onclick="${HOME.mode==="scenario"?`startScenario('${HOME.scenario}','${esc(d.team)}')`:`newGame('${esc(d.team)}')`}">Start with the ${esc(d.team)} →</button></div>
    <div class="subnav mt10">${tab("players","👥 Roster")}${tab("staff","🧢 Staff")}${tab("picks","🎟️ Picks")}</div>${body}</div>`;
}
let START='league';
let TPL=null, MODE='gm_coach', MODES=[];
async function goHome(){
  if(!await uiConfirm("Return to the main menu and start a new game?\n\nThe current game is saved in \"Last Game (auto-save)\": you can load it from the main menu (or with the Presets button)."))return;
  try{HOME.step="menu";stopDraftTimer();draftRunning=false;await api("/api/home",{});LIVE=null;document.body.classList.remove("live");cache={};tab=null;lastPhase=null;await refresh();toast("Back to Home")}catch(e){toast(e.message,true)}
}
/* création du personnage : coach et / ou GM selon le mode, un seul pool de points */
const CHAR={name:"",age:36,side:"offense",scheme:"West Coast",boosts:{},gm_boosts:{},skills:{hc:"big_brother",gm:"smooth_talker"}};
const CHAR_DEF_SCHEMES=["4-3 Under","3-4 Base","Tampa 2","Cover 3 (Seattle)","Fangio (Cover 6)","Press Man","46 Pressure","Zone Blitz (LeBeau)","Multiple (Hybrid)"];
function charSide(side){CHAR.side=side;CHAR.scheme=(side==="offense"?CHAR_SCHEMES:CHAR_DEF_SCHEMES)[0];vSetup()}
const CHAR_MAX=70, CHAR_MIN=40, charBase=sheet=>sheet==="gm"?52:50;                  // mêmes valeurs que Game/profile.py et Game/oc_career.py
const charPool=()=>MODE==="gm_coach"?50:MODE==="gm"?24:40;
const charHasCoach=()=>["coach","gm_coach","career"].includes(MODE), charHasGm=()=>["gm","gm_coach"].includes(MODE);
const CHAR_SCHEMES=["West Coast","Air Coryell","Air Raid / Spread","Erhardt-Perkins","Wide Zone (Shanahan)","Power Run","Option / RPO","Run n Shoot"];
const CHAR_ATTRS={play_calling:"Play call",gameplanning:"Game plan",player_developpement:"Development",teaching:"Teaching",team_chemistry:"Cohesion",discipline:"Discipline"};
const CHAR_GM_ATTRS={negotiation:"Negotiation (contracts)",trading:"Trading (trades)"};
const sumVals=o=>Object.values(o).reduce((a,b)=>a+b,0);
const charLeft=()=>charPool()-(charHasCoach()?sumVals(CHAR.boosts):0)-(charHasGm()?sumVals(CHAR.gm_boosts):0);
function charBoost(a,d,sheet){
  const box=sheet==="gm"?CHAR.gm_boosts:CHAR.boosts, cur=box[a]||0;
  if(d>0)d=Math.min(d,charLeft());                                  // « +5 » avec moins de 5 points restants : on met ce qui reste
  box[a]=Math.max(CHAR_MIN-charBase(sheet),Math.min(CHAR_MAX-charBase(sheet),cur+d));vSetup();
}
function charTable(attrs,box,sheet){
  return `<table class="scores">${Object.entries(attrs).map(([a,n])=>`<tr><td>${n}</td><td class="num">${charBase(sheet)+(box[a]||0)}</td><td class="num"><button class="btn" onclick="charBoost('${a}',-5,'${sheet}')">−5</button> <button class="btn" onclick="charBoost('${a}',-1,'${sheet}')">−</button> <button class="btn" onclick="charBoost('${a}',1,'${sheet}')">+</button> <button class="btn" onclick="charBoost('${a}',5,'${sheet}')">+5</button></td></tr>`).join("")}</table>`;
}
function charCard(){
  const career=MODE==="career", coach=charHasCoach(), gm=charHasGm();
  const title=MODE==="gm"?"Your GM":MODE==="gm_coach"?"God Mode: your GM and head coach":career?"Your coach":"Your head coach";
  const sideLabel=career?"Position":"Coaching background";
  const sideOpts=career?[["offense","Offensive coordinator"],["defense","Defensive coordinator"]]:[["offense","Offense"],["defense","Defense"]];
  return `<div class="card"><h2>${title}</h2><div class="row" style="gap:12px;flex-wrap:wrap">
    <label>Name <input value="${esc(CHAR.name)}" oninput="CHAR.name=this.value" placeholder="Firstname LASTNAME"></label>
    <label>Age <input type="number" min="30" max="48" value="${CHAR.age}" style="width:70px" oninput="CHAR.age=+this.value"></label>
    ${coach?`<label>${sideLabel} <select onchange="charSide(this.value)">${sideOpts.map(([v,n])=>`<option value="${v}" ${CHAR.side===v?"selected":""}>${n}</option>`).join("")}</select></label>
    <label>${CHAR.side==="offense"?"Offensive":"Defensive"} system <select onchange="CHAR.scheme=this.value">${(CHAR.side==="offense"?CHAR_SCHEMES:CHAR_DEF_SCHEMES).map(x=>`<option ${x===CHAR.scheme?"selected":""}>${esc(x)}</option>`).join("")}</select></label>
    <button class="btn" onclick="previewScheme()">🧠 Preview this system</button>`:""}</div>
    ${coach?`<p class="muted mt6 mb0"><b>${esc(CHAR.scheme)}</b>: ${esc(((cache.schemeList&&cache.schemeList[CHAR.side]||[]).find(n=>n.name===CHAR.scheme)||{}).tagline||"")}</p>`:""}
    <p class="muted">${career?`You are starting as ${CHAR.side==="offense"?"offensive":"defensive"} coordinator from a team of your choice, or from the offers of the teams that fired their coordinator. `:""}Distribute ${charPool()} points${gm&&coach?" between your two sheets (the more you put on one, the less on the other)":""}: <b>${charLeft()} remaining</b>. Lower an attribute down to ${CHAR_MIN} to regain points. Your salary then earns points to improve both sheets.</p>
    ${coach?`<h3 style="margin:8px 0 2px">Coach</h3>${charTable(Object.fromEntries(Object.entries(CHAR_ATTRS).filter(([k])=>k!=="teaching"||!verOff("playbook_learning")).map(([k,n])=>[k,k==="team_chemistry"&&verOff("team_chemistry")?"Leadership":n])),CHAR.boosts,"coach")}${skillPick("hc")}`:""}
    ${gm?`<h3 style="margin:8px 0 2px">GM</h3>${charTable(CHAR_GM_ATTRS,CHAR.gm_boosts,"gm")}${skillPick("gm")}`:""}</div>`;
}
const charPayload=()=>({name:CHAR.name,age:CHAR.age,side:CHAR.side,scheme:CHAR.scheme,boosts:charHasCoach()?CHAR.boosts:{},gm_boosts:charHasGm()?CHAR.gm_boosts:{},skills:{hc:charHasCoach()&&!verOff(SKILL_NEEDS[CHAR.skills.hc])?CHAR.skills.hc:null,gm:charHasGm()?CHAR.skills.gm:null}});
async function newGame(team){
  if(!CHAR.name.trim()){toast("Name your character (previous step).",true);return}
  const offers=team===null;
  if(!await uiConfirm(offers?`Start your career with offers from the teams that fired their ${CHAR.side==="offense"?"offensive":"defensive"} coordinator?`:`Start with the ${team}?`))return;
  window._landing=offers?"career":null;                                // les offres s'affichent dès que la partie est prête
  startJob("/api/new_game",{team:offers?"":team,preset:TPL,mode:MODE,start:START,character:{...charPayload(),offers},setup:verPayload()});
}
async function startScenario(id,team){
  if(MODE==="career"){toast("Scenarios are not available in Career Mode.",true);return}
  const wx=((HOME.scenarios||[]).find(y=>y.id===id)||{}).warning;
  if(!CHAR.name.trim()){toast("Name your character (previous step).",true);return}
  if(!await uiConfirm(`Run this scenario with the ${team}? The current game is saved in the autosave.${wx?"\n\n"+wx:""}`))return;
  startJob("/api/scenario_start",{id,team,mode:MODE,character:charPayload(),setup:verPayload()});
}
async function regenReady(){if(!await uiConfirm("Delete the ready offseason? The next part will recalculate the offseason from the starting league."))return;try{await api("/api/preset_regen",{});toast("Preset deleted");vSetup()}catch(e){toast(e.message,true)}}
function presetTable(list){
  return `<table class="scores">${list.map(p=>`<tr><td><b>${esc(p.label)}</b><div class="muted fs12">${esc(p.created)}${p.team?" · "+esc(p.team):""}${p.phase?" · "+esc(p.phase):""}</div></td>
   <td class="num"><button class="btn primary" onclick="loadPreset('${p.name}')">Charger</button> <button class="btn danger" onclick="deletePreset('${p.name}')">Delete</button></td></tr>`).join("")}</table>`;
}
async function showPresets(){
  const P=await api("/api/presets"); const saves=P.presets.filter(p=>p.kind==="save");
  $("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">Presets</h2><button class="btn" onclick="closeModal()">Close</button></div>
   ${S.phase!=="setup"?`<p class="row"><input id="presetLabel" placeholder="Name (e.g. pre-draft)" style="flex:1"><button class="btn primary" onclick="savePreset()">Save current state</button></p>`:""}
   ${saves.length?presetTable(saves):`<p class="muted">No save.</p>`}`;
  $("#modal").style.display="flex";
}
async function savePreset(){try{await api("/api/preset_save",{label:$("#presetLabel").value});toast("State saved");showPresets()}catch(e){toast(e.message,true)}}
async function loadPreset(name){if(!await uiConfirm("Load this save? The current game will be replaced (remember to save it first)."))return;try{await api("/api/preset_load",{name});closeModal();cache={};tab=null;await refresh()}catch(e){toast(e.message,true)}}
async function deletePreset(name){if(!await uiConfirm("Delete this save?"))return;try{await api("/api/preset_delete",{name});S.phase==="setup"?vSetup():showPresets()}catch(e){toast(e.message,true)}}


function previewScheme(){cache.schemeSide=CHAR.side;cache.schemeName=CHAR.scheme;go("schemes")}
