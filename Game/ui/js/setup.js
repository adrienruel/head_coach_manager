/* ---------- Choix de l'équipe ---------- */
/* Accueil en étapes : menu (Nouvelle partie / Charger / Settings) -> mode de jeu + réglages de départ -> équipe (avec aperçu) ou scénario */
const goHomeStep=k=>{HOME.step=k;vSetup()};
const homeBack=(to,label)=>`<p><button class="btn" onclick="goHomeStep('${to}')">← ${label}</button></p>`;
async function vSetup(){
  const P=await api("/api/presets");MODES=P.modes;
  const templates=P.presets.filter(p=>p.kind==="template"&&!p.name.startsWith("scenario_")), saves=P.presets.filter(p=>p.kind==="save");
  if(!TPL||!templates.find(t=>t.name===TPL))TPL=P.default;
  if(!MODES.find(m=>m.id===MODE))MODE=MODES[0].id;
  const step=HOME.step, modeLabel=(MODES.find(m=>m.id===MODE)||{}).label||"";
  let html="";
  if(step==="menu"){
    html=`<div class="card"><h2>Draft GM</h2><p class="muted">À chaque démarrage du serveur, la partie repart de zéro (l'ancienne est conservée dans le preset « autosave »).</p>
      <div class="teams"><button onclick="goHomeStep('mode')"><b>🆕 Nouvelle partie</b><div class="muted" style="font-size:12px;font-weight:400">Mode de jeu, puis équipe ou scénario.</div></button>
      <button onclick="goHomeStep('load')"><b>📂 Charger</b><div class="muted" style="font-size:12px;font-weight:400">${saves.length} sauvegarde(s).</div></button>
      <button onclick="goHomeStep('settings')"><b>⚙️ Settings</b><div class="muted" style="font-size:12px;font-weight:400">Moteur de match, point de départ.</div></button></div></div>`;
  }else if(step==="load"){
    html=homeBack("menu","Accueil")+(saves.length?`<div class="card"><h2>Parties sauvegardées</h2>${presetTable(saves)}</div>`:`<div class="card muted">Aucune partie sauvegardée.</div>`);
  }else if(step==="settings"){
    let eng="";try{eng=await engineCard()}catch(e){eng=""}
    html=homeBack("menu","Accueil")+`<div class="card"><h2>Settings</h2>${startSettings(templates)}</div>${eng}`;
  }else if(step==="mode"){
    html=homeBack("menu","Accueil")+`<div class="card"><h2>Nouvelle partie · mode de jeu</h2><div class="teams">${MODES.map(m=>`<button class="${m.id===MODE?"sel":""}" onclick="MODE='${m.id}';vSetup()"><b>${esc(m.label)}</b><div class="muted" style="font-size:12px;font-weight:400">${esc(m.detail||"")}</div></button>`).join("")}</div></div>
      ${MODE==="career"?charCard():""}<div class="card"><h2>Type de départ</h2><div class="teams">
        <button class="${START==="league"?"sel":""}" onclick="START='league';vSetup()"><b>🏟️ Ligue installée</b><div class="muted" style="font-size:12px;font-weight:400">Les effectifs existent (ligue simulée sur 25 ans) : intersaison, re-signatures, draft de 7 tours.</div></button>
        <button class="${START==="initial"?"sel":""}" onclick="START='initial';vSetup()"><b>🧱 Draft initiale</b><div class="muted" style="font-size:12px;font-weight:400">Toutes les équipes à 0 joueur : draft de 53 tours en serpentin, sans échanges, tous les picks à leur équipe.</div></button></div></div>
      <div class="card"><h2>Réglages de départ</h2>${startSettings(templates)}</div>
      <p><button class="btn primary" onclick="goHomeStep('pick')">Continuer : ${esc(modeLabel)} →</button></p>`;
  }else{
    const teams=S.overview.teams, byDiv={};teams.forEach(t=>(byDiv[t.Division]??=[]).push(t));
    const scen=HOME.mode==="scenario";
    const tabs=`<div class="subnav"><button class="${scen?"":"on"}" onclick="HOME.mode='game';HOME.preview=null;vSetup()">🏈 Choisir une équipe</button><button class="${scen?"on":""}" onclick="HOME.mode='scenario';HOME.preview=null;vSetup()">🎬 Scénario</button></div>`;
    const sel=P.scenarios.find(x=>x.id===HOME.scenario);
    const teamBtns=(list,cur)=>`<div class="teams">${list.map(t=>`<button data-team="${esc(t)}" class="${cur===t?"sel":""}" onclick="previewTeam('${t}')"><b>${esc(t)}</b></button>`).join("")}</div>`;
    const body=scen?`<div class="card"><h2>Scénarios</h2>
        <div class="teams">${P.scenarios.map(x=>`<button class="${x.id===HOME.scenario?"sel":""}" onclick="pickScenario('${x.id}')"><b>${esc(x.label)}</b>${x.start_week?` · semaine ${x.start_week}`:""}<div class="muted" style="font-size:12px;font-weight:400">${esc(x.detail)}</div></button>`).join("")}</div></div>
        ${sel?(sel.teams&&sel.teams.length?`<div class="card"><h2>${esc(sel.label)} · équipes éligibles</h2><p class="muted">Cliquez sur une équipe pour voir son effectif, son staff et ses picks.</p>${teamBtns(sel.teams,HOME.preview)}</div><div id="teamPreview"></div>`
          :`<div class="card muted">${sel.teams?"Aucune équipe éligible dans cette ligue.":"Scénario non préparé : lancez « python -m Game.make_base --scenarios-only »."}</div>`):""}`
      :`<p class="muted">Cliquez sur une équipe pour voir son effectif, son staff et ses picks avant de commencer.</p><div id="teamPreview"></div>
        ${Object.keys(byDiv).sort().map(d=>`<div class="card"><h2>${esc(d)}</h2><div class="teams">${byDiv[d].map(t=>`<button data-team="${esc(t.Team)}" class="${HOME.preview===t.Team?"sel":""}" onclick="previewTeam('${t.Team}')"><b>${esc(t.City)} ${esc(t.Team)}</b></button>`).join("")}</div></div>`).join("")}`;
    html=homeBack("mode","Mode de jeu")+`<div class="card"><h2 style="margin:0">Nouvelle partie · ${esc(modeLabel)}${START==="initial"?" · Draft initiale":""}</h2>${tabs}</div>${body}`;
  }
  $("#main").innerHTML=html;
  HOME.scenarios=P.scenarios;
  if(step==="pick"&&HOME.preview&&(HOME.mode!=="scenario"||sel0(P)))renderPreview();
}
function startSettings(templates){
  return `<div class="row"><label>Point de départ <select onchange="TPL=this.value;HOME.preview=null;HOME.data=null">${templates.map(t=>`<option value="${t.name}" ${t.name===TPL?"selected":""}>${esc(t.label)}</option>`).join("")}</select></label>
    ${templates.find(t=>t.name==="ready")?`<button class="btn" onclick="regenReady()">Régénérer l'intersaison de départ</button>`:""}</div>
    <p class="muted">Un preset « intersaison prête » démarre instantanément ; la ligue de départ recalcule l'intersaison (1 à 2 min).</p>`;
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
    body=`<div class="grid2">${Object.entries(by).map(([pos,list])=>`<div><h3>${posTag(pos)} <span class="muted">${list.length}</span></h3><table class="scores">${list.map(p=>`<tr><td>${esc(p.name)}</td><td class="num muted">${p.age} ans</td><td class="num">${gr(p.grade)}</td><td class="num muted">${p.salary?money(p.salary):""}</td></tr>`).join("")}</table></div>`).join("")}</div>`;
  }else if(T==="staff"){
    body=`<table class="scores">${d.staff.map(c=>`<tr><td><b>${esc(ROLE_NAMES[c.role]||c.role)}</b></td><td>${esc(c.name)} <span class="muted">${c.age} ans · ${esc(c.scheme)}</span></td><td class="num">${cl(c.rating)}</td></tr>`).join("")||`<tr><td class="muted">Aucun staff.</td></tr>`}</table>`;
  }else{
    const years=[...new Set(d.picks.map(p=>p.year))];
    body=years.map(y=>`<h3>Draft ${y}</h3><div class="row" style="gap:6px;flex-wrap:wrap">${d.picks.filter(p=>p.year===y).map(p=>`<span class="chip ${p.from!==d.team?"good":""}" title="Valeur ${p.value}">T${p.round}${p.from!==d.team?" (via "+esc(p.from)+")":""}</span>`).join("")}</div>`).join("")||`<p class="muted">Aucun pick.</p>`;
  }
  el.innerHTML=`<div class="card" style="border-color:var(--accent)"><div class="row"><h2 style="margin:0">${esc(d.team)}</h2><span class="muted">${d.players.length} joueurs · masse salariale ${money(d.payroll)} · ${d.picks.length} picks</span>
    <button class="btn primary" style="margin-left:auto" onclick="${HOME.mode==="scenario"?`startScenario('${HOME.scenario}','${esc(d.team)}')`:`newGame('${esc(d.team)}')`}">Commencer avec les ${esc(d.team)} →</button></div>
    <div class="subnav" style="margin-top:10px">${tab("players","👥 Effectif")}${tab("staff","🧢 Staff")}${tab("picks","🎟️ Picks")}</div>${body}</div>`;
}
let START='league';
let TPL=null, MODE='gm_coach', MODES=[];
async function goHome(){
  if(!confirm("Retourner à l'accueil et recommencer une partie ?\n\nLa partie en cours est conservée dans « Dernière partie (sauvegarde automatique) » : vous pourrez la recharger depuis l'accueil (ou avec le bouton Presets)."))return;
  try{HOME.step="menu";stopDraftTimer();draftRunning=false;await api("/api/home",{});cache={};tab=null;lastPhase=null;await refresh();toast("Retour à l'accueil")}catch(e){toast(e.message,true)}
}
/* mode Carrière : création du coach (nom, âge, schéma, répartition de points) */
const CHAR={name:"",age:36,side:"offense",scheme:"West Coast",boosts:{}};
const CHAR_DEF_SCHEMES=["4-3 Under","3-4 Base","Tampa 2","Cover 3 (Seattle)","Fangio (Cover 6)","Press Man","46 Pressure","Multiple (Hybrid)"];
function charSide(side){CHAR.side=side;CHAR.scheme=(side==="offense"?CHAR_SCHEMES:CHAR_DEF_SCHEMES)[0];vSetup()}
const CHAR_POINTS=24, CHAR_BASE=52, CHAR_MAX=70, CHAR_MIN=40;
const CHAR_SCHEMES=["West Coast","Air Coryell","Air Raid / Spread","Erhardt-Perkins","Wide Zone (Shanahan)","Power Run","Option / RPO"];
const CHAR_ATTRS={play_calling:"Appel des jeux",gameplanning:"Plan de match",player_developpement:"Développement",teaching:"Pédagogie",team_chemistry:"Cohésion",discipline:"Discipline"};
const charLeft=()=>CHAR_POINTS-Object.values(CHAR.boosts).reduce((a,b)=>a+b,0);
function charBoost(a,d){
  const cur=CHAR.boosts[a]||0;
  if(d>0)d=Math.min(d,charLeft());                                  // « +5 » avec moins de 5 points restants : on met ce qui reste
  const v=Math.max(CHAR_MIN-CHAR_BASE,Math.min(CHAR_MAX-CHAR_BASE,cur+d));
  CHAR.boosts[a]=v;vSetup();
}
function charCard(){
  return `<div class="card"><h2>Votre coach</h2><div class="row" style="gap:12px;flex-wrap:wrap">
    <label>Nom <input value="${esc(CHAR.name)}" oninput="CHAR.name=this.value" placeholder="Prénom NOM"></label>
    <label>Âge <input type="number" min="30" max="48" value="${CHAR.age}" style="width:70px" oninput="CHAR.age=+this.value"></label>
    <label>Poste <select onchange="charSide(this.value)"><option value="offense" ${CHAR.side==="offense"?"selected":""}>Coordinateur offensif</option><option value="defense" ${CHAR.side==="defense"?"selected":""}>Coordinateur défensif</option></select></label>
    <label>Schéma ${CHAR.side==="offense"?"offensif":"défensif"} <select onchange="CHAR.scheme=this.value">${(CHAR.side==="offense"?CHAR_SCHEMES:CHAR_DEF_SCHEMES).map(x=>`<option ${x===CHAR.scheme?"selected":""}>${esc(x)}</option>`).join("")}</select></label></div>
    <p class="muted">Vous débutez coordinateur ${CHAR.side==="offense"?"offensif":"défensif"} d'une équipe de votre choix. Répartissez ${CHAR_POINTS} points (${charLeft()} restants) ; baisser un attribut jusqu'à ${CHAR_MIN} redonne des points ; les attributs progressent ensuite avec les saisons.</p>
    <table class="scores">${Object.entries(CHAR_ATTRS).map(([a,n])=>`<tr><td>${n}</td><td class="num">${CHAR_BASE+(CHAR.boosts[a]||0)}</td><td class="num"><button class="btn" onclick="charBoost('${a}',-5)">−5</button> <button class="btn" onclick="charBoost('${a}',-1)">−</button> <button class="btn" onclick="charBoost('${a}',1)">+</button> <button class="btn" onclick="charBoost('${a}',5)">+5</button></td></tr>`).join("")}</table></div>`;
}
async function newGame(team){
  if(MODE==="career"&&!CHAR.name.trim()){toast("Donnez un nom à votre coach (étape précédente).",true);return}
  if(!confirm(`Commencer avec les ${team} ?`))return;
  startJob("/api/new_game",{team,preset:TPL,mode:MODE,start:START,character:MODE==="career"?{name:CHAR.name,age:CHAR.age,side:CHAR.side,scheme:CHAR.scheme,boosts:CHAR.boosts}:undefined});
}
async function startScenario(id,team){
  if(MODE==="career"){toast("Les scénarios ne sont pas disponibles en mode Carrière.",true);return}
  if(!confirm(`Lancer ce scénario avec les ${team} ? La partie en cours est conservée dans l'autosave.`))return;
  startJob("/api/scenario_start",{id,team,mode:MODE});
}
async function regenReady(){if(!confirm("Supprimer l'intersaison prête ? La prochaine partie recalculera l'intersaison depuis la ligue de départ."))return;try{await api("/api/preset_regen",{});toast("Preset supprimé");vSetup()}catch(e){toast(e.message,true)}}
function presetTable(list){
  return `<table class="scores">${list.map(p=>`<tr><td><b>${esc(p.label)}</b><div class="muted" style="font-size:12px">${esc(p.created)}${p.team?" · "+esc(p.team):""}${p.phase?" · "+esc(p.phase):""}</div></td>
   <td class="num"><button class="btn primary" onclick="loadPreset('${p.name}')">Charger</button> <button class="btn danger" onclick="deletePreset('${p.name}')">Supprimer</button></td></tr>`).join("")}</table>`;
}
async function showPresets(){
  const P=await api("/api/presets"); const saves=P.presets.filter(p=>p.kind==="save");
  $("#modalBox").innerHTML=`<div class="row" style="justify-content:space-between"><h2 style="margin:0">Presets</h2><button class="btn" onclick="closeModal()">Fermer</button></div>
   ${S.phase!=="setup"?`<p class="row"><input id="presetLabel" placeholder="Nom (ex. avant la draft)" style="flex:1"><button class="btn primary" onclick="savePreset()">Sauvegarder l'état actuel</button></p>`:""}
   ${saves.length?presetTable(saves):`<p class="muted">Aucune sauvegarde.</p>`}`;
  $("#modal").style.display="flex";
}
async function savePreset(){try{await api("/api/preset_save",{label:$("#presetLabel").value});toast("État sauvegardé");showPresets()}catch(e){toast(e.message,true)}}
async function loadPreset(name){if(!confirm("Charger cette sauvegarde ? La partie en cours sera remplacée (pensez à la sauvegarder avant)."))return;try{await api("/api/preset_load",{name});closeModal();cache={};tab=null;await refresh()}catch(e){toast(e.message,true)}}
async function deletePreset(name){if(!confirm("Supprimer cette sauvegarde ?"))return;try{await api("/api/preset_delete",{name});S.phase==="setup"?vSetup():showPresets()}catch(e){toast(e.message,true)}}

