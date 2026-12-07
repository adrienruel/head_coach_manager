/* ---------- Calendrier de l'intersaison : une seule frise (re-signatures, scouting, free agency, draft) — Game/offseason_calendar.py ---------- */
const CAL={data:null};
async function calLoad(){try{CAL.data=await api("/api/calendar")}catch(e){CAL.data=null}return CAL.data}
const calCurrent=()=>CAL.data&&CAL.data.active?CAL.data.steps.find(s=>s.status==="current"):null;
const CAL_ICON={resign:"✍️",predraft:"🔭",fa_week:"💼",draft:"🎓"};
function calStrip(){
  const d=CAL.data;if(!d||!d.active)return"";
  const chips=d.steps.map(s=>`<span class="chip ${s.status==="current"?"on":""}" style="${s.status==="done"?"opacity:.5":s.status==="later"?"opacity:.85":""}">${s.status==="done"?"✓ ":CAL_ICON[s.kind]+" "}${esc(s.label)}</span>`).join('<span class="muted"> → </span>');
  const cur=calCurrent();
  return `<div class="card"><div class="row" style="gap:6px;flex-wrap:wrap"><b>📅 Calendrier de l'intersaison</b></div>
    <div style="display:flex;flex-wrap:wrap;gap:4px 2px;margin:8px 0">${chips}</div>
    ${cur?`<button class="btn primary" onclick="calNext()">Suivant : ${esc(cur.label)} ▶</button>`:""}</div>`;
}
/* « Suivant » : joue l'étape en cours du calendrier */
async function calNext(){
  const d=await calLoad(),cur=calCurrent();if(!cur)return;
  if(cur.kind==="resign")return finishResign();
  if(cur.kind==="draft")return startJob("/api/fa_finish",{});
  try{
    if(cur.kind==="predraft"&&typeof PD!=="undefined"&&PD.data&&PD.ev===cur.id&&cur.ref!=="combine")await api("/api/predraft_pick",{event:cur.id,targets:PD.sel});
    const r=await api("/api/calendar_next",{});
    cache={};PD.ev=null;toast(r.played+" terminé");await refreshOverview();
  }catch(e){toast(e.message,true)}
}

/* ---------- Agents libres non draftés (après la draft) : lots de 3, vous vous arrêtez quand vous voulez — Game/udfa.py ---------- */
const UD={sel:[]};
function udfaCard(){
  const u=CAL.data&&CAL.data.udfa;if(!u||!u.open)return"";
  const rows=u.players.map(p=>`<tr><td><input type="checkbox" ${UD.sel.includes(p.player_id)?"checked":""} onchange="udfaToggle('${p.player_id}',this)"></td><td>${esc(p.name)}</td><td>${esc(p.position)}</td><td>${p.grade}</td><td>${p.potential}</td></tr>`).join("");
  return `<div class="card"><h2 style="margin:0">🆓 Agents libres non draftés — ronde ${u.round+1}</h2>
    <p class="muted">Cochez jusqu'à ${u.batch} joueurs puis signez le lot (contrat minimum ${money(u.salary)}, ${u.years} ans) : les équipes IA font ensuite leur ronde. Effectif ${u.roster_size}/${u.limit}. ${u.available} non-draftés restent libres. Vous pouvez vous arrêter quand vous voulez.</p>
    <div class="row" style="gap:8px"><button class="btn primary" onclick="udfaSign()" ${UD.sel.length?"":"disabled"}>Signer le lot (${UD.sel.length}/${u.batch})</button><button class="btn" onclick="udfaFinish()">Terminer : les équipes IA finissent ▶</button></div>
    <table><thead><tr><th></th><th>Joueur</th><th>Poste</th><th>Note</th><th>Pot.</th></tr></thead><tbody>${rows}</tbody></table></div>`;
}
function udfaToggle(id,el){
  const u=CAL.data.udfa;
  if(el.checked){if(UD.sel.length>=u.batch){el.checked=false;return toast("Un lot = "+u.batch+" joueurs au plus",true)}UD.sel.push(id)}
  else UD.sel=UD.sel.filter(x=>x!==id);
  vFA();
}
async function udfaSign(){try{await api("/api/udfa_sign",{player_ids:UD.sel});UD.sel=[];toast("Lot signé, les équipes IA ont joué leur ronde");cache={};vFA()}catch(e){toast(e.message,true)}}
async function udfaFinish(){try{await api("/api/udfa_finish",{});UD.sel=[];toast("Non-draftés terminés");cache={};vFA()}catch(e){toast(e.message,true)}}
