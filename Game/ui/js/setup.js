/* ---------- Choix de l'équipe ---------- */
async function vSetup(){
  const P=await api("/api/presets");MODES=P.modes;
  const templates=P.presets.filter(p=>p.kind==="template"&&!p.name.startsWith("scenario_")), saves=P.presets.filter(p=>p.kind==="save");
  if(!TPL||!templates.find(t=>t.name===TPL))TPL=P.default;
  const teams=S.overview.teams;
  const byDiv={};teams.forEach(t=>(byDiv[t.Division]??=[]).push(t));
  $("#main").innerHTML=`<div class="card"><h2>Nouvelle partie</h2>
    <p class="muted">À chaque démarrage du serveur, la partie repart de zéro (l'ancienne est conservée dans le preset « autosave »). Un preset « intersaison prête » démarre instantanément ; la ligue de départ recalcule l'intersaison (1 à 2 min).</p>
    <div class="row"><label>Mode de jeu <select onchange="MODE=this.value;$('#modeDetail').textContent=(MODES.find(m=>m.id===MODE)||{}).detail||''">${P.modes.map(m=>`<option value="${m.id}" ${m.id===MODE?"selected":""}>${esc(m.label)}</option>`).join("")}</select></label>
      <span class="muted" id="modeDetail">${esc((P.modes.find(m=>m.id===MODE)||{}).detail||"")}</span></div>
    <div class="row"><label>Point de départ <select onchange="TPL=this.value">${templates.map(t=>`<option value="${t.name}" ${t.name===TPL?"selected":""}>${esc(t.label)}</option>`).join("")}</select></label>
    ${templates.find(t=>t.name==="ready")?`<button class="btn" onclick="regenReady()">Régénérer l'intersaison de départ</button>`:""}</div></div>
    <div class="card"><h2>Scénarios</h2><p class="muted">Des situations toutes prêtes : l'équipe est imposée (preset). Le premier lancement d'un scénario prépare ses données (1 à 2 minutes).</p>
      <div class="teams">${P.scenarios.map(x=>`<button onclick="startScenario('${x.id}')"><b>${esc(x.label)}</b>${x.team?` · ${esc(x.team)}`:""}<div class="muted" style="font-size:12px;font-weight:400">${esc(x.detail)}</div></button>`).join("")}</div></div>
    ${saves.length?`<div class="card"><h2>Parties sauvegardées</h2>${presetTable(saves)}</div>`:""}
    ${Object.keys(byDiv).sort().map(d=>`<div class="card"><h2>${esc(d)}</h2><div class="teams">${byDiv[d].map(t=>`<button onclick="newGame('${t.Team}')"><b>${esc(t.City)} ${esc(t.Team)}</b></button>`).join("")}</div></div>`).join("")}`;
}
let TPL=null, MODE='gm_coach', MODES=[];
async function goHome(){
  if(!confirm("Retourner à l'accueil et recommencer une partie ?\n\nLa partie en cours est conservée dans « Dernière partie (sauvegarde automatique) » : vous pourrez la recharger depuis l'accueil (ou avec le bouton Presets)."))return;
  try{stopDraftTimer();draftRunning=false;await api("/api/home",{});cache={};tab=null;lastPhase=null;await refresh();toast("Retour à l'accueil")}catch(e){toast(e.message,true)}
}
async function newGame(team){
  if(!confirm(`Commencer avec les ${team} ?`))return;
  startJob("/api/new_game",{team,preset:TPL,mode:MODE});
}
async function startScenario(id){
  if(!confirm("Lancer ce scénario ? La partie en cours est conservée dans l'autosave."))return;
  startJob("/api/scenario_start",{id,mode:MODE});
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

