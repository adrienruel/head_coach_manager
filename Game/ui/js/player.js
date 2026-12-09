/* ---------- infobulle joueur (survol d'un nom) ---------- */
const tipCache={};let tipTimer=null,tipId=null;
document.addEventListener("mouseover",e=>{
  const a=e.target.closest&&e.target.closest("a.pl"); if(!a){return}
  const m=(a.getAttribute("onclick")||"").match(/'(PLY\d+|N\d+|[A-Z]+\d+)'/); if(!m)return;
  const id=m[1]; tipId=id; clearTimeout(tipTimer);
  tipTimer=setTimeout(()=>showTip(id,a),220);
});
document.addEventListener("mouseout",e=>{const a=e.target.closest&&e.target.closest("a.pl"); if(a){tipId=null;clearTimeout(tipTimer);$("#tip").style.display="none"}});
async function showTip(id,anchor){
  try{
    const d=tipCache[S.phase+id]??=await api("/api/player?id="+id);
    if(tipId!==id)return;
    const i=d.info,ev=d.eval,c=d.contract;
    $("#tip").innerHTML=`<h3>${esc(i.name)}</h3><div class="muted">${esc(i.position)}${i.role?" ("+esc(i.role)+")":""} · ${i.age} ans · ${i.exp} an(s) d'exp.${i.type?" · "+esc(i.type):""}${i.college?" · "+esc(i.college):""}</div>
      ${ev?`<div style="margin:5px 0"><b>Note ${gr(ev.grade)}</b> · pot. ${gr(ev.potential)} · total ${gr(ev.final)}</div>`:""}
      ${c?`<div class="muted">${esc(c.team)} · ${c.salary?money(c.salary):"–"} · ${c.years} an${c.years>1?"s":""}</div>`:""}
      ${i.production!=null&&!d.form?`<div class="muted">Production univ. ${num(i.production,0)}</div>`:""}
      ${d.season_line?`<div style="margin-top:3px"><b>Saison</b> : ${esc(d.season_line)}</div>`:""}
      ${(d.injury_history||[]).length?`<div class="muted">Blessures cette saison : ${d.injury_history.map(h=>`${h.weeks} sem. (${esc(h.part||"?")})${Object.keys(h.lost).length?` <span class="bad" title="Séquelles durables">−${Object.entries(h.lost).map(([a,k])=>k+" "+esc(a)).join(", −")}</span>`:""}`).join(" · ")}</div>`:""}
      ${d.form?`<div class="muted">Forme ${num(d.form.production,0)} (${d.form.games} match${d.form.games>1?"s":""})${d.form.injured_weeks>0?` · <span class="bad">blessé ${d.form.injured_weeks} sem.</span>`:""}${d.form.refuses?" · 🚪 refuse de prolonger":""}</div>`:""}
      <div style="margin-top:6px">${d.key.map(a=>`<div class="bar"><span class="l">${esc(a.attribute.replaceAll("_"," "))}</span><div class="t"><i class="pot" style="width:${a.potential}%"></i><i class="cur" style="width:${a.value}%"></i></div><b style="width:24px;text-align:right">${a.value}</b><span class="muted" style="width:34px;font-size:11px">${a.potential>a.value?"→"+a.potential:""}</span></div>`).join("")}</div>
      <div class="muted" style="margin-top:4px;font-size:11px">Estimation de vos scouts · clic pour la fiche complète</div>`;
    const t=$("#tip"),r=anchor.getBoundingClientRect(); t.style.display="block";
    const h=t.offsetHeight; t.style.left=Math.min(window.innerWidth-316,Math.max(8,r.left))+"px";
    t.style.top=(r.bottom+8+h>window.innerHeight?Math.max(8,r.top-h-8):r.bottom+8)+"px";
  }catch(err){}
}

/* ---------- fiche joueur ---------- */
function heroCard(d){
  const i=d.info, g=d.eval?d.eval.grade:(i.rating!=null?i.rating:null);
  const col=g!=null?gradeColor(g):"var(--muted)";
  return `<div class="hero" style="--gc:${col}"><div class="ovr"><b>${g!=null?Math.round(g):"?"}</b><span>NOTE</span></div>
    <div class="hinfo"><div class="hpos">${esc(i.position)}${i.role?" · "+esc(i.role):""}</div><div class="muted">${i.age} ans · ${i.exp} an(s) d'exp.${d.eval?` · pot. <b>${Math.round(d.eval.potential)}</b>`:""}</div></div></div>`;
}
async function showPlayer(id){
  try{
    const d=await api("/api/player?id="+id);const i=d.info;
    $("#modalBox").innerHTML=`<div class="row" style="justify-content:space-between"><h2 style="margin:0">${esc(i.name)} ${d.character&&d.character.level?charTag(d.character.level)+(d.character.source==="scouting"?` <span class="muted" style="font-size:11px">(lecture de vos scouts)</span>`:""):""}${d.suspended_weeks>0?` <span class="chip bad">⛔ suspendu ${d.suspended_weeks} m.</span>`:""}</h2><button class="btn" onclick="closeModal()">Fermer</button></div>
    ${heroCard(d)}
    <p class="muted">${esc(i.position)}${i.role_label?" · "+esc(i.role_label)+" ("+esc(i.role)+")":""} · ${i.age} ans · ${i.exp} an(s) d'expérience · ${esc(i.type||"")}${i.college?` · ${esc(i.college)}`:""}${i.production!=null?` · production ${num(i.production,0)}`:""}${i.drive_estimate!=null?` · <span title="Éthique de travail : lue en interview, avec une marge d'erreur. Un drive élevé accélère la progression.">drive estimé ~${i.drive_estimate}</span>`:""}</p>
    ${d.attributes.length?`<p class="muted" style="font-size:12px">Valeurs estimées par vos scouts (elles peuvent différer de la réalité, surtout pour le mental).</p>`:""}
    ${scoutingBlock(d)}${predraftBlock(d)}
    ${d.eval?`<p><b>Note ${gr(d.eval.grade)}</b> · potentiel <b>${gr(d.eval.potential)}</b> · évaluation globale ${gr(d.eval.final)} <span class="muted">(vue par vos scouts)</span></p>`:""}
    ${d.attributes.map(a=>`<div class="bar" title="Actuel ${a.value} · potentiel ${a.potential}"><span class="l">${esc(a.attribute.replaceAll("_"," "))} <i style="opacity:.6">${a.category[0]}</i></span><div class="t"><i class="pot" style="width:${a.potential}%"></i><i class="cur" style="width:${a.value}%"></i></div><b style="width:28px;text-align:right">${a.value}</b><span class="muted" style="width:44px;font-size:11px">${a.potential>a.value?"→ "+a.potential:""}</span></div>`).join("")}
    ${lockerBlock(d)}${bodyBlock(d)}${focusBlock(d,id)}${hiddenBlock(d)}${collegeBlock(d)}${conductBlock(d)}${statsBlock(d.stats)}${playbookBlock(d.playbook)}`;
    $("#modal").style.display="flex";
  }catch(e){toast(e.message,true)}
}
function lockerBlock(d){
  const l=d.locker; if(!l)return "";
  return `<p class="muted" style="margin:6px 0">Vestiaire : moral ${moraleTag(l.morale)||"–"} · leadership <b>${esc(l.leadership)}</b> · sensibilité <b>${esc(l.sensitivity)}</b>${l.captain?" · <b>capitaine</b>":""}</p>`;
}
function bodyBlock(d){
  if(!d.body)return "";
  return `<div class="card" style="margin:10px 0"><b>Santé du corps</b> <span class="muted" style="font-size:12px">note par zone : elle baisse après chaque blessure (parfois lourdement en cas de complications) et rend la zone plus fragile${d.wear!=null?` · usure de la saison ${d.wear}`:""}</span>
    ${d.body.map(z=>`<div class="bar"><span class="l">${esc(z.label)}</span><div class="t"><i class="cur" style="width:${z.rating}%;background:${gradeColor(z.rating+(z.rating<70?0:0))}"></i></div><b style="width:28px;text-align:right">${z.rating}</b><span class="muted" style="width:60px;font-size:11px">${z.damage>0?"−"+z.damage:""}</span></div>`).join("")}</div>`;
}
function focusBlock(d,id){
  const f=d.dev_focus; if(!f)return "";
  const cur=f.current||f.default;
  return `<div class="card" style="margin:10px 0"><b>Focus d'intersaison</b> <span class="muted" style="font-size:12px">Auto : le staff choisit (effet modeste). Physique / Technique / Mental : la catégorie ciblée progresse ×1,5 et décline moins, les autres ×0,75. Équilibré : ×1,1 partout. Appliqué à la progression de fin de saison.</span>
    <div class="row" style="margin-top:6px;gap:6px">${Object.entries(f.options).map(([k,n])=>`<button class="btn ${cur===k?"primary":""}" onclick="setDevFocus('${id}','${k}')">${esc(n)}</button>`).join("")}</div></div>`;
}
async function setDevFocus(id,k){try{await api("/api/dev_focus_set",{player_id:id,focus:k});showPlayer(id)}catch(e){toast(e.message,true)}}
function statsBlock(st){
  if(!st)return "";
  const head=st.columns.map(c=>`<th class="num">${esc(c[1])}</th>`).join("");
  return `<h3 style="margin:14px 0 4px">Statistiques ${st.year} · ${st.games} match(s)</h3><div class="tablewrap"><table class="scores"><thead><tr><th>Sem.</th>${head}</tr></thead><tbody>
    ${st.log.map(r=>`<tr><td>${r.week}</td>${st.columns.map(c=>`<td class="num">${r[c[0]]??"-"}</td>`).join("")}</tr>`).join("")}
    <tr style="font-weight:700"><td>Total</td>${st.columns.map(c=>`<td class="num">${st.totals[c[0]]??"-"}</td>`).join("")}</tr></tbody></table></div>`;
}
async function vStats(){
  const year=cache.statsYear||"", cat=cache.statsCat||"Passes", view=cache.statsView||"players";
  const d=await api(`/api/stats?year=${year}&team=${encodeURIComponent(cache.statsTeam||"")}`);
  if(!d.year){$("#main").innerHTML=`<div class="card muted">Aucune statistique pour l'instant : elles apparaissent dès la première semaine de matchs.</div>`;return}
  const cats=Object.keys(d.players);
  let body="";
  if(view==="teams"&&d.archived){
    body=`<p class="muted">Saison archivée : seules les statistiques individuelles sont conservées.</p>`;
  }else if(view==="teams"){
    body=table([{h:"Équipe",k:"team"},...d.team_columns.map(c=>({h:c[1],k:c[0],num:1,f:r=>r[c[0]]??0}))],d.teams,"statteams");
  }else{
    const t=d.players[cat];
    body=table([{h:"Joueur",k:"name",f:nameLink},{h:"Pos",k:"position",f:r=>posTag(r.position)},{h:"Équipe",k:"team"},{h:"MJ",k:"games",num:1},
      ...t.columns.map(c=>({h:c[1],k:c[0],num:1,f:r=>r[c[0]]??"-"}))],t.rows,"statp_"+cat);
  }
  $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Statistiques</h2>
    <select onchange="cache.statsYear=this.value;vStats()">${d.years.map(y=>`<option ${y===d.year?"selected":""}>${y}</option>`).join("")}</select>
    <button class="btn ${view==="players"?"primary":""}" onclick="cache.statsView='players';vStats()">Joueurs</button>
    <button class="btn ${view==="teams"?"primary":""}" onclick="cache.statsView='teams';vStats()">Équipes</button>
    <button class="btn" onclick="vHistory()">Historique</button>
    ${view==="players"?`<select onchange="cache.statsTeam=this.value;vStats()"><option value="">Toutes les équipes</option>${d.team_names.map(t=>`<option ${t===cache.statsTeam?"selected":""}>${esc(t)}</option>`).join("")}</select>
    <select onchange="cache.statsCat=this.value;vStats()">${cats.map(c=>`<option ${c===cat?"selected":""}>${esc(c)}</option>`).join("")}</select>`:""}
    </div></div><div class="card">${body}</div>`;
}


/* informations débloquées par le calendrier pré-draft (Game/predraft_info.py) */
const ATT_LBL={drive:"Drive",learning:"Apprentissage",consistency:"Régularité",clutch:"Sang-froid"};
const LVL_COL=v=>({"Élevé":"good","Élite":"good","Très bon":"good","Bon":"","Correct":"","Moyen":"","Faible":"bad","Limité":"bad","RAS":"good","Drapeau rouge":"bad"}[v]||"");
function predraftBlock(d){
  const p=d.predraft;if(!p)return"";
  const chips=(arr)=>arr.map(a=>`<span class="chip ${LVL_COL(a.label)}" title="Lecture à vue d'œil, peut se tromper d'un cran">${esc(a.attribute.replaceAll("_"," "))} : ${esc(a.label)}</span>`).join(" ");
  let h="";
  if(p.combine){const c=p.combine;h+=`<p style="margin:4px 0"><b>Combine</b> (résultats publics) : 40 yards <b>${c.forty}s</b> · développé couché <b>${c.bench}</b> reps · détente <b>${c.vertical}"</b> · 3 cônes <b>${c.cone}s</b> · poids <b>${c.weight} lb</b>${p.medical?` · médical <span class="chip ${LVL_COL(p.medical)}">${esc(p.medical)}</span>`:""}</p>`}
  else if(p.medical)h+=`<p style="margin:4px 0"><b>Médical</b> <span class="chip ${LVL_COL(p.medical)}">${esc(p.medical)}</span></p>`;
  if(p.interview){const i=p.interview;h+=`<p style="margin:4px 0"><b>Interview</b> : ${["drive","learning","consistency","clutch"].map(k=>`${ATT_LBL[k]} <span class="chip ${LVL_COL(i[k])}">${esc(i[k])}</span>`).join(" ")} · caractère ${i.character.level>0?charTag(i.character.level):`<span class="chip good">Sans histoire</span>`} <span class="muted" style="font-size:11px">(une bonne idée, pas la valeur exacte)</span></p>`}
  for(const [k,t] of [["workout","Workout privé"],["pro_day","Pro Day"],["bowl","Senior / Shrine Bowl"]])if(p[k])h+=`<p style="margin:4px 0"><b>${t}</b> : ${chips(p[k])}</p>`;
  return h?`<div class="card" style="margin:10px 0"><b>Pré-draft</b>${h}</div>`:"";
}
/* palier de scouting d'un prospect : ce qu'on voit, ce qu'il reste à découvrir */
function scoutingBlock(d){
  const sc=d.scouting; if(!sc)return "";
  const next=sc.rookie?(sc.tier<5?`Rookie : vous apprenez à le connaître semaine après semaine (camp, puis chaque semaine de saison).`:""):sc.tier<5?`Prochain palier : <b>${TIER_TXT[sc.tier+1]}</b> — programmez une séance de scouting sur ce joueur (coaches meeting du lundi, pendant la saison). Une séance sur son poste aide aussi, moins vite.`:"Tout est découvert.";
  const lets=sc.tier<3?`${letterTag(sc.letter)} note globale${sc.pot_letter?` · ${letterTag(sc.pot_letter)} potentiel global`:""} <span class="muted">(lettres potentiellement fausses d'un ou deux crans)</span>`:"";
  return `<div class="card" style="margin:10px 0"><div class="row">${tierDots(sc.tier)}<b>Palier ${sc.tier}/5 : ${esc(sc.tier_name)}</b></div>${lets?`<p style="margin:6px 0 0">${lets}</p>`:""}<p class="muted" style="margin:6px 0 0;font-size:12px">${next}</p></div>`;
}
function hiddenBlock(d){
  const h=d.hidden; if(!h)return "";
  const ch=h.character;
  return `<h3 style="margin:14px 0 4px">Attributs cachés <span class="muted" style="font-weight:400;font-size:12px">(palier 5)</span></h3>
    <p>${h.drive?`Drive <b>${esc(h.drive)}</b> · `:""}Régularité <b>${esc(h.consistency)}</b> · Clutch <b>${esc(h.clutch)}</b> · Caractère ${ch.level?charTag(ch.level):`<span class="chip good">Sans histoire</span>`}</p>
    <p class="muted" style="font-size:12px">${esc(h.reliability)} Le learning et la durabilité apparaissent dans la liste des attributs.</p>`;
}
function collegeBlock(d){
  const c=d.college; if(!c)return "";
  const ev=[...c.injuries.map(x=>({w:x.week,h:`${sevTag("inj",x.severity)} ${x.weeks} match${x.weeks>1?"s":""} manqué${x.weeks>1?"s":""} (${esc(x.part)})`})),
            ...c.incidents.map(x=>({w:x.week,h:`${sevTag("inc",x.severity)} ${esc(x.text)}`}))].sort((a,b)=>a.w-b.w);
  return `<h3 style="margin:14px 0 4px">Dossier universitaire</h3>${ev.length?`<table class="scores">${ev.map(e=>`<tr><td class="muted">Sem. ${e.w}</td><td>${e.h}</td></tr>`).join("")}</table>`:`<p class="muted">Rien à signaler pour l'instant.</p>`}
    <p class="muted" style="font-size:12px">Chaque blessure ou incident reçoit un tag de gravité. Une blessure peut n'être que de la malchance, et un dossier vierge ne garantit rien. Les équipes de la ligue les voient aussi : leur malus dépend de la philosophie de leur GM.</p>`;
}
function conductBlock(d){
  const c=d.conduct; if(!c||!c.length)return "";
  return `<h3 style="margin:14px 0 4px">Dossier disciplinaire</h3><table class="scores">${c.map(x=>`<tr><td class="muted">${x.year} · S${x.week}</td><td>${esc(x.incident)}</td><td>${x.games?`<span class="bad">${x.games} match${x.games>1?"s":""}</span>`:`<span class="muted">amende</span>`}${x.cut?` <span class="chip bad" title="Son équipe s'est séparée de lui après cet incident">coupé</span>`:""}</td></tr>`).join("")}</table>`;
}
