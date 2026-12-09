/* ---------- Historique : équipe saison par saison, leaders par saison (Players/career_stats.csv) ---------- */
const HIST_STATS={pass_yds:"Yards à la passe",pass_td:"TD à la passe",rush_yds:"Yards à la course",rush_td:"TD à la course",rec_yds:"Yards en réception",rec:"Réceptions",tackles:"Plaquages",sacks:"Sacks",ints:"Interceptions",fgm:"Field goals"};
async function vHistory(){
  const team=cache.histTeam||S.team, stat=cache.histStat||"pass_yds";
  try{
    const [h,l,st]=await Promise.all([api("/api/team_history?team="+encodeURIComponent(team)),api("/api/season_leaders?stat="+stat),api("/api/stats")]);
    const teams=st.team_names&&st.team_names.length?st.team_names:[team];
    const hist=h.length?h.map(y=>`<tr><td><b>${y.year}</b></td>${["Passe","Course","Réception","Plaquages","Sacks","Interceptions"].map(k=>{const x=y.leaders[k];
      return `<td>${x?`<a class="pl" onclick="showCareer('${x.player_id}')">${esc(x.name)}</a> <span class="muted">${x.value}</span>`:"-"}</td>`}).join("")}</tr>`).join(""):`<tr><td class="muted">Aucune saison jouée.</td></tr>`;
    const lead=l.map(y=>`<tr><td><b>${y.year}</b></td><td>${y.rows.map((r,i)=>`${i+1}. <a class="pl" onclick="showCareer('${r.player_id}')">${esc(r.name)}</a> <span class="muted">${esc(r.team)}</span> ${r.value}`).join(" · ")}</td></tr>`).join("");
    $("#main").innerHTML=`<div class="card"><div class="row"><h2 style="margin:0">Historique</h2><button class="btn" onclick="vStats()">← Statistiques</button></div>
      <p class="muted">Une ligne par saison, conservée dans les sauvegardes et les presets (l'historique démarre à la première saison jouée).</p></div>
      <div class="card"><div class="row"><h3 style="margin:0">Meneurs de l'équipe</h3><select onchange="cache.histTeam=this.value;vHistory()">${teams.map(t=>`<option ${t===team?"selected":""}>${esc(t)}</option>`).join("")}</select></div>
      <div style="overflow-x:auto"><table class="scores"><tr><th>Saison</th><th>Passe</th><th>Course</th><th>Réception</th><th>Plaquages</th><th>Sacks</th><th>INT</th></tr>${hist}</table></div></div>
      <div class="card"><div class="row"><h3 style="margin:0">Leaders par saison</h3><select onchange="cache.histStat=this.value;vHistory()">${Object.entries(HIST_STATS).map(([k,v])=>`<option value="${k}" ${k===stat?"selected":""}>${v}</option>`).join("")}</select></div>
      <table class="scores">${lead||`<tr><td class="muted">Aucune saison.</td></tr>`}</table></div>`;
  }catch(e){toast(e.message,true)}
}

/* ---------- Training camp (intersaison) : base offense et joueurs qui l'apprennent ---------- */
let CAMP=null;
async function campCard(){
  const c=CAMP=await api("/api/training_camp");
  if(c.done){
    return `<div class="card"><h2 style="margin-top:0">Training camp</h2><p class="good">Base offense travaillée (${c.selected.length} jeux).</p>
      ${c.result?`<table class="scores"><tr><th>Jeu</th><th class="num">Maîtrise avant</th><th class="num">Après</th></tr>${c.result.map(r=>`<tr><td>${esc(r.label)}</td><td class="num">${num(r.before,1)}</td><td class="num"><b>${num(r.after,1)}</b></td></tr>`).join("")}</table>`:""}
      <p class="muted">Pendant la saison, les jeux de votre play calling sheet et de vos focus offensifs du coaches meeting progressent chaque semaine, et un peu à chaque snap en match.</p></div>`;
  }
  window._camp={plays:new Set(c.selected),players:new Set(c.players_selected)};
  const playBtn=p=>`<label style="display:inline-flex;gap:4px;align-items:center;margin:2px 8px 2px 0"><input type="checkbox" ${window._camp.plays.has(p.id)?"checked":""} onchange="campToggle('plays','${p.id}',this.checked)"> ${esc(p.label)} <span class="muted" style="font-size:11px">${num(p.mastery,0)}</span></label>`;
  return `<div class="card"><h2 style="margin-top:0">Training camp</h2>
    <p class="muted">Choisissez entre ${c.min} et ${c.max} jeux : votre base offense. Les joueurs cochés les apprennent ; un joueur au <b>learning</b> élevé apprend plus vite,
    et moins il y a de jeux et de joueurs, plus chacun progresse. Le chiffre gris = maîtrise moyenne actuelle de votre attaque (66 = moyenne de la ligue).
    Sans camp, le staff choisit une base conseillée au début de la saison.</p>
    <h3>Courses</h3><div>${c.plays.filter(p=>p.kind==="run").map(playBtn).join("")}</div>
    <h3>Passes</h3><div>${c.plays.filter(p=>p.kind==="pass").map(playBtn).join("")}</div>
    <h3>Joueurs <button class="btn" onclick="campAll(true)">Tous</button> <button class="btn" onclick="campAll(false)">Aucun</button></h3>
    <div class="tablewrap" style="max-height:320px;overflow:auto"><table class="scores"><tr><th></th><th>Joueur</th><th>Poste</th><th class="num">Learning</th><th class="num">Maîtrise (base)</th></tr>
    ${c.players.map(p=>`<tr><td><input type="checkbox" class="campP" data-id="${esc(p.player_id)}" ${window._camp.players.has(p.player_id)?"checked":""} onchange="campToggle('players','${esc(p.player_id)}',this.checked)"></td>
      <td>${nameLink(p)}</td><td>${posTag(p.position)}</td><td class="num">${p.learning}</td><td class="num">${num(p.mastery,1)}</td></tr>`).join("")}</table></div>
    <p class="row"><button class="btn primary" onclick="runCamp()">Lancer le training camp</button> <span class="muted" id="campCount"></span></p></div>`;
}
function campToggle(kind,id,on){on?window._camp[kind].add(id):window._camp[kind].delete(id);const el=document.getElementById("campCount");if(el)el.textContent=`${window._camp.plays.size} jeux · ${window._camp.players.size} joueurs`}
function campAll(on){document.querySelectorAll(".campP").forEach(b=>{b.checked=on;campToggle("players",b.dataset.id,on)})}
async function runCamp(){
  try{await api("/api/training_camp_run",{plays:[...window._camp.plays],players:[...window._camp.players]});toast("Training camp terminé");vSeason()}catch(e){toast(e.message,true)}
}
function trainingBlock(t){
  const lab={playbook:"Playbook (75 %)",balanced:"Équilibré (50 %)",personal:"Individuel (25 % playbook)"};
  const r=t.report;
  return `<p class="muted" style="margin-bottom:2px">Entraînements de la semaine : temps donné au playbook contre l'entraînement personnel
    (playbook = les jeux du meeting progressent plus vite ; individuel = les joueurs progressent sur leurs attributs, surtout les jeunes).</p>
    <p class="row">${Object.entries(t.options).map(([k,v])=>`<button class="btn ${t.share===v?"primary":""}" onclick="setTraining(${v})">${lab[k]}</button>`).join("")}</p>
    ${stBlock(t.special_teams)}
    ${r?`<p class="muted" style="font-size:12px">Semaine ${r.week} : ${r.players} joueur(s) ont progressé (+${r.points} points d'attributs ; +${r.season} depuis le début de la saison)${r.top&&r.top.length?" — "+r.top.map(x=>`${esc(x.name)} +${x.points}`).join(", "):""}</p>`:""}`;
}
function stBlock(st){
  if(!st)return "";
  const lab={light:"Minimum (0 %)",normal:"Normal (10 %)",intense:"Intensif (20 %)"};
  const pts=st.points, eff=pts>=0?"good":"bad";
  return `<p class="muted" style="margin:10px 0 2px">Équipes spéciales : temps pris sur le reste (playbook et entraînement personnel). Il fait monter la préparation
    de vos unités spéciales semaine après semaine : dégagements plus longs, field goals plus sûrs, retours plus longs, couverture plus serrée, onside kicks mieux joués.</p>
    <p class="row">${Object.entries(st.options).map(([k,v])=>`<button class="btn ${st.share===v?"primary":""}" onclick="setSt(${v})">${lab[k]}</button>`).join("")}</p>
    <div class="bar"><span class="l">Préparation</span><div class="t"><i class="cur" style="width:${st.readiness}%"></i></div><b style="width:34px;text-align:right">${Math.round(st.readiness)}</b></div>
    <p class="muted" style="font-size:12px">${st.rank?`${st.rank}e de la ligue sur ${st.teams} · `:""}<span class="${eff}">${pts>=0?"+":""}${num(pts,1)}</span> tranche(s) d'avantage en match
      (une tranche ≈ +1,5 yard par dégagement, +1 % de réussite en field goal, des retours plus longs) ; une équipe IA s'entraîne à 10 % (préparation ~75).</p>`;
}
async function setSt(v){try{await api("/api/st_practice",{share:v});toast(`Équipes spéciales : ${v} % du temps`);vSeason()}catch(e){toast(e.message,true)}}
async function setTraining(v){try{await api("/api/training_focus",{playbook:v});toast(`Entraînements : ${v} % playbook`);vSeason()}catch(e){toast(e.message,true)}}
function playbookBlock(pb){
  if(!pb)return "";
  const rows=[...pb].sort((a,b)=>(b.base-a.base)||(b.mastery-a.mastery));
  return `<h3 style="margin:14px 0 4px">Playbook <span class="muted" style="font-size:12px;font-weight:400">maîtrise de chaque jeu (★ base offense ; 66 = moyenne de la ligue)</span></h3>
    ${rows.map(r=>`<div class="bar"><span class="l">${r.base?"★ ":""}${esc(r.label)}</span><div class="t"><i class="cur" style="width:${r.mastery}%"></i></div><b style="width:34px;text-align:right">${Math.round(r.mastery)}</b></div>`).join("")}`;
}

/* ---------- Coaches meeting (lundi) ---------- */
function meetingCard(m,withActions=true,part){
  if(!m.available)return "";
  const g=m.next_game, r=m.review, f=m.focus;
  const stat=(label,a,b)=>`<tr><td class="num">${a}</td><td class="muted" style="text-align:center">${label}</td><td class="num">${b}</td></tr>`;
  let review=`<p class="muted">Aucun match joué pour l'instant.</p>`;
  if(r){
    const d=r.detail, me=S.team, ts=d?d.teams[me]:null, os=d?d.teams[r.opponent]:null;
    review=`<p><b class="${r.result==="W"?"good":r.result==="L"?"bad":""}">${r.result==="W"?"Victoire":r.result==="L"?"Défaite":"Nul"} ${r.for}-${r.against}</b> ${r.at_home?"contre":"à"} ${esc(r.opponent)} (semaine ${r.week})
      ${r.replay?` <button class="btn" onclick="R2D.onlyHl=false;openFullReplay('${esc(r.game_id)}')">▶ Revoir en 2D</button> <button class="btn" onclick="R2D.onlyHl=true;openFullReplay('${esc(r.game_id)}')">Temps forts</button>`:""}</p>
      ${d?`<table class="scores"><tr><th class="num">${esc(me)}</th><th></th><th class="num">${esc(r.opponent)}</th></tr>
        ${stat("Yards",ts.yards,os.yards)}${stat("Yards à la passe",ts.pass_yards,os.pass_yards)}${stat("Yards à la course",ts.rush_yards,os.rush_yards)}
        ${stat("1ers essais",ts.first_downs,os.first_downs)}${stat("3e essai",ts.third_down,os.third_down)}${stat("Sacks subis",ts.sacks_taken,os.sacks_taken)}
        ${stat("Pertes de balle",ts.turnovers,os.turnovers)}${stat("Jeux explosifs",ts.explosive,os.explosive)}</table>
        <details><summary class="muted">Points marquants (${d.scoring.length})</summary>${d.scoring.map(x=>`<div class="muted" style="font-size:12px">Q${x.quarter} ${x.clock} · ${esc(x.text)}</div>`).join("")}</details>`
        :`<p class="muted" style="font-size:12px">Détail indisponible (match joué avec l'ancien moteur).</p>`}`;
  }
  const title=m.playoffs?`Playoffs · ${esc(m.round||"")}`:`Semaine ${m.week}`;
  if(!g)return `<div class="card"><h2>${title} · Coaches meeting</h2><p class="muted">${m.playoffs?"Votre équipe ne joue pas cette ronde (non qualifiée, éliminée ou bye).":"Semaine de repos : pas de match."}</p>${review}
    ${m.playoffs?`<button class="btn primary" onclick="simRound()">Simuler la ronde</button>`:""}</div>`;
  const sc=m.scouting, keys=(sc.report.keys||[]).slice(0,5);
  const planOf=side=>m.can_plan?m.can_plan[side]:m.can_coach;               // mode Carrière : un coordinateur offensif ne prépare que l'attaque
  const opt=(list,sel,side)=>list.map(o=>`<label class="chip" style="cursor:pointer;margin:2px;display:inline-block"><input type="checkbox" ${sel.includes(o.id)?"checked":""} ${planOf(side)?"":"disabled"} onchange="toggleFocus('${side}','${o.id}',this)"> ${esc(o.label)}</label>`).join("");
  const sug=(f.suggestions||[]).map(x=>`<li><b>${esc((f[x.side+"_options"].find(o=>o.id===x.focus)||{}).label||x.focus)}</b> (${x.side==="offense"?"attaque":"défense"}) — ${esc(x.reason)} ${planOf(x.side)?`<button class="btn" onclick="applySuggestion('${x.side}','${x.focus}')">Choisir</button>`:""}</li>`).join("");
  window._focus={offense:[...f.offense],defense:[...f.defense],max:f.max};
  const head=`<div class="card"><h2>${title} · Coaches meeting</h2>
    <p>Prochain match : <b>${g.at_home?"contre":"à"} ${esc(g.opponent)}</b> (${m.playoffs?esc(g.round):"semaine "+g.week}). Lundi : revue du match, scouting, focus de la semaine et play calling sheet.</p>
    <div class="grid2"><div><h3>Revue du dernier match</h3>${review}</div>
    <div><h3>Scouting : ${esc(g.opponent)}</h3>${keys.length?`<ul>${keys.map(k=>`<li>${esc(k)}</li>`).join("")}</ul>`:`<p class="muted">Pas encore assez de matchs analysés.</p>`}
      <button class="btn" onclick="cache.scoutTeam='${esc(g.opponent)}';go('scouting')">Rapport complet</button></div></div>`;
  const decisions=`<div class="card"><h3 style="margin-top:0">Décisions : focus de la semaine <span class="muted" style="font-size:12px">(${f.max} par côté ; +${f.points} pts d'exécution × efficacité de votre coordinateur : attaque ×${f.quality_offense}, défense ×${f.quality_defense})</span></h3>
    ${m.can_coach?"":`<p class="muted">Mode GM : le staff IA choisit le plan de match.</p>`}
    <div class="grid2"><div><b>Attaque</b>${planOf("offense")?"":` <span class="muted" style="font-size:12px">préparée par votre coordinateur offensif</span>`}<div>${opt(f.offense_options,f.offense,"offense")}</div></div><div><b>Défense</b>${planOf("defense")?"":` <span class="muted" style="font-size:12px">préparée par votre coordinateur défensif</span>`}<div>${opt(f.defense_options,f.defense,"defense")}</div></div></div>
    ${sug?`<p class="muted" style="margin-bottom:2px">Conseils d'après le scouting :</p><ul>${sug}</ul>`:""}
    ${m.training?trainingBlock(m.training):""}
    ${m.practice&&m.practice.length?`<p class="muted" style="margin-bottom:2px">Jeux travaillés cette semaine (play calling sheet + focus offensifs ; maîtrise moyenne de votre attaque) :</p>
      <p>${m.practice.map(p=>`<span class="chip">${esc(p.label)} ${num(p.mastery,0)}</span>`).join(" ")}</p>`:""}
    ${withActions?matchButtons(m):""}</div>`;
  return part==="review"?head+"</div>":part==="focus"?decisions:head+decisions.replace('<div class="card"><h3 style="margin-top:0">','<h3>')+"";
}
const matchButtons=m=>`<p class="row">${m.can_coach?`<button class="btn primary" onclick="startLive()">▶ Jouer le match en direct</button>`:""}
      <button class="btn ${m.can_coach?"":"primary"}" onclick="${m.playoffs?"simRound()":"simWeeks(1)"}">⏩ Simuler ${m.playoffs?"la ronde":"la semaine"}</button></p>`;

/* ---------- Semaine de jeu jour par jour ---------- */
function weekCard(m,wd){
  if(!m.available||!m.next_game||!wd||!wd.available||wd.bye||!wd.can_coach)return meetingCard(m)+(m.available&&m.next_game&&m.can_scout?collegeCard():"");
  const stepper=`<div class="card"><div class="row" style="gap:6px">${wd.days.map(d=>`<span class="chip ${d.state==="current"?"good":""}" style="${d.state==="done"?"opacity:.55":""}${d.state==="current"?";font-weight:700":""}">${d.state==="done"?"✓ ":""}${d.label} <span class="muted" style="font-size:11px">${d.role}</span></span>`).join('<span class="muted">›</span>')}</div></div>`;
  const next=wd.day!=="sun"?`<p class="row"><button class="btn primary" onclick="weekAdvance()">${{mon:"Terminer le coaches meeting → Mercredi",wed:"Jour suivant → Jeudi",thu:"Jour suivant → Vendredi",fri:"Jour suivant → Dimanche (match)"}[wd.day]}</button>
    ${wd.day==="mon"?`<button class="btn" onclick="weekSkip()">Passer directement au match</button>`:""}</p>`:"";
  let body="";
  const bld=wd.day==="sun"?"":`<div class="card"><label class="row" style="gap:8px;cursor:pointer"><input type="checkbox" ${wd.team_building?"checked":""} onchange="setTeamBuilding(this.checked)"> <b>Team building cette semaine</b> <span class="muted" style="font-size:12px">moral +3 pour tout le monde et cohésion d'équipe en hausse, mais la séance du vendredi saute (focus de ce jour perdu).</span></label></div>`;
  if(wd.day==="mon"){
    const tabs=[["review","📋 Revue & scouting",meetingCard(m,false,"review")],["focus","🎯 Focus & entraînements",meetingCard(m,false,"focus")],["sheet","📝 Play calling sheet",sheetCard()],
      ...(m.can_scout?[["college","🎓 Scouting universitaire",collegeCard()]]:[]),["team","🤝 Team building",bld]];
    const cur=tabs.some(t=>t[0]===cache.meetTab)?cache.meetTab:"review";
    body=`<div class="subnav">${tabs.map(t=>`<button class="mt ${t[0]===cur?"on":""}" data-mt="${t[0]}" onclick="setMeetTab('${t[0]}')">${t[1]}</button>`).join("")}</div>`+
      tabs.map(t=>`<div class="mpanel" data-mt="${t[0]}" style="display:${t[0]===cur?"block":"none"}">${t[2]}</div>`).join("")+`<div class="card" style="margin-top:8px">${next}</div>`;
  }
  else if(wd.day==="sun")body=`<div class="card"><h2>Dimanche · jour de match</h2>${accumHtml(wd)}${matchButtons(m)}</div>`;
  else{
    const cur=wd.days.find(d=>d.id===wd.day).choice||{offense:null,defense:null};
    const sel=(side,list,v)=>`<select onchange="trainPick('${wd.day}','${side}',this.value)"><option value="">Séance légère (aucun focus)</option>${list.map(o=>`<option value="${o.id}" ${o.id===v?"selected":""}>${esc(o.label)}</option>`).join("")}</select>`;
    body=`<div class="card"><h2>${wd.days.find(d=>d.id===wd.day).label} · Entraînement</h2>
      <p class="muted">Un focus en attaque (vous améliorez cette famille de jeux) et un en défense (vous réduisez la performance de leur attaque sur cette famille). Les jours répétés sur le même focus s'accumulent ; chaque séance chargée augmente le risque de blessure à l'entraînement (actuellement ×${wd.injury_risk}).</p>
      <div class="grid2"><label>Attaque ${sel("offense",wd.options.offense,cur.offense)}</label><label>Défense ${wd.can_plan&&!wd.can_plan.defense?`<span class="muted">gérée par l'IA</span>`:sel("defense",wd.options.defense,cur.defense)}</label></div>
      ${accumHtml(wd)}${next}</div>`+bld;
  }
  return stepper+body;
}
const accumHtml=wd=>{
  const row=(l)=>l.length?l.map(x=>`${esc(x.label)} <b>×${x.weight}</b>`).join(" · "):"–";
  return `<p><b>Bonus accumulés</b> (plafond ×${wd.max_weight}) — attaque : ${row(wd.accumulated.offense)} · défense : ${row(wd.accumulated.defense)}</p>`;
};
function setMeetTab(k){cache.meetTab=k;document.querySelectorAll('.mpanel').forEach(e=>e.style.display=e.dataset.mt===k?'block':'none');document.querySelectorAll('.subnav button.mt').forEach(b=>b.classList.toggle('on',b.dataset.mt===k))}
async function setTeamBuilding(on){try{await api("/api/team_building",{on});toast(on?"Team building prévu cette semaine":"Team building annulé");vSeason()}catch(e){toast(e.message,true)}}
async function weekAdvance(){try{await api("/api/week_advance",{});vSeason()}catch(e){toast(e.message,true)}}
async function weekSkip(){try{await api("/api/week_skip",{});vSeason()}catch(e){toast(e.message,true)}}
window._train={};
async function trainPick(day,side,value){
  const t=window._train[day]||(window._train[day]={});t[side]=value||null;
  try{await api("/api/week_training",{day,offense:t.offense||null,defense:t.defense||null});vSeason()}catch(e){toast(e.message,true)}
}


/* ---------- Scouting universitaire (lundi) ---------- */
let COL={position:"QB",q:"",view:null};
function collegeCard(){return `<div class="card" id="collegeCard"><h2>Scouting universitaire</h2><p class="muted">Chargement...</p></div>`}
async function loadCollege(){
  const qs="?position="+COL.position+(COL.q?"&q="+encodeURIComponent(COL.q):"");
  try{COL.view=await api("/api/prospect_scouting"+qs);renderCollege()}catch(e){const el=document.getElementById("collegeCard");if(el)el.innerHTML=`<h2>Scouting universitaire</h2><p class="muted">${esc(e.message)}</p>`}
}
function renderCollege(){
  const el=document.getElementById("collegeCard"),v=COL.view;if(!el||!v)return;
  if(!v.available){el.innerHTML=`<h2>Scouting universitaire</h2><p class="muted">${esc(v.reason||"")}</p>`;return}
  const line=l=>Object.entries(l||{}).map(([k,x])=>`${x} ${k.replace("pass_","").replace("rush_","").replace("rec_","").replace("_"," ")}`).join(" · ")||"—";
  const as=v.assigned, left=v.budget-v.used;
  const prow=r=>`<tr><td><a class="pl" onclick="showPlayer('${r.player_id}')">${esc(r.name)}</a> ${posTag(r.position)} <span class="muted">${esc(r.college)}</span></td>
    <td class="muted" style="font-size:12px">${r.games?r.games+" m · ":""}${esc(line(r.line))}</td>
    <td class="num">${r.estimate?(r.estimate.known?`${gr(r.estimate.grade)} <span class="muted">/</span> ${gr(r.estimate.potential)}`:`${letterTag(r.estimate.letter)} <span class="muted">/</span> ${r.estimate.pot_letter?letterTag(r.estimate.pot_letter):"–"}`):"–"}</td>
    <td class="num" title="Plus la précision est grande, plus vos scouts se trompent peu">×${r.precision}</td>
    <td>${r.scouted?`<button class="btn" onclick="collegeToggle('players','${r.player_id}')">Retirer</button>`:`<button class="btn" ${left<v.costs.player?"disabled":""} onclick="collegeToggle('players','${r.player_id}')">Scouter (${v.costs.player})</button>`}</td></tr>`;
  const head=`<thead><tr><th>Prospect</th><th>Saison</th><th class="num" title="Note / potentiel : lettres (A+ à D) tant que le prospect est peu scouté, notes chiffrées à partir du palier 3">Éval.</th><th class="num">Précision</th><th></th></tr></thead>`;
  const rank=v.ranking.slice(0,10).map(r=>`<tr><td class="num">${r.rank}</td><td>${esc(r.college)}</td><td class="num">${r.wins}-${r.losses}</td></tr>`).join("");
  const res=v.results.slice(0,6).map(g=>`<div class="muted" style="font-size:12px">${esc(g.away)} ${g.away_score} @ ${esc(g.home)} ${g.home_score}</div>`).join("");
  el.innerHTML=`<h2>Scouting universitaire <span class="muted" style="font-size:13px;font-weight:400">semaine ${v.college_week}/${v.last_week} · draft ${v.draft_year}</span></h2>
    <p class="muted">Niveau de vos scouts : ${v.level} → <b>${v.budget} points</b> par semaine (poste entier : ${v.costs.position}, joueur précis : ${v.costs.player}). Un poste améliore un peu la lecture de tous ses prospects ; un joueur est beaucoup mieux connu. Les séances s'accumulent d'une semaine à l'autre.
      Utilisés : <b>${v.used}</b> / ${v.budget}.</p>
    <div class="grid2"><div><h3>Classement</h3><table class="scores"><tbody>${rank||`<tr><td class="muted">Saison pas commencée</td></tr>`}</tbody></table></div>
      <div><h3>Résultats de la semaine</h3>${res||`<p class="muted">Aucun match.</p>`}</div></div>
    <h3>Postes à scouter cette semaine</h3>
    <p class="row">${v.positions.map(p=>`<button class="btn ${as.positions.includes(p)?"primary":""}" ${!as.positions.includes(p)&&left<v.costs.position?"disabled":""} onclick="collegeToggle('positions','${p}')">${p}${v.position_reps[p]?` <span class="muted">×${v.position_reps[p]}</span>`:""}</button>`).join("")}</p>
    <h3>Prospects</h3>
    <div class="row"><label>Meilleurs du poste <select onchange="COL.position=this.value;COL.q='';loadCollege()">${v.positions.map(p=>`<option ${p===v.position?"selected":""}>${p}</option>`).join("")}</select></label>
      <input id="colQ" placeholder="Chercher un prospect" value="${esc(COL.q)}" onkeydown="if(event.key==='Enter'){COL.q=this.value;loadCollege()}"> <button class="btn" onclick="COL.q=document.getElementById('colQ').value;loadCollege()">Chercher</button></div>
    ${v.search.length?`<table class="scores">${head}<tbody>${v.search.map(prow).join("")}</tbody></table>`:`<table class="scores">${head}<tbody>${v.leaders.map(prow).join("")}</tbody></table>`}
    ${v.watched.length?`<h3>Prospects suivis</h3><table class="scores">${head}<tbody>${v.watched.map(prow).join("")}</tbody></table>`:""}`;
}
async function collegeToggle(kind,id){
  const a=COL.view.assigned, list=[...a[kind]], i=list.indexOf(id);
  if(i>=0)list.splice(i,1);else list.push(id);
  try{COL.view=await api("/api/prospect_scout",{positions:kind==="positions"?list:a.positions,players:kind==="players"?list:a.players});await loadCollege()}catch(e){toast(e.message,true)}
}

/* ---------- Play calling sheet ---------- */
let SHEET=null;
function sheetCard(){return `<div class="card" id="sheetCard"><h2>Play calling sheet</h2><p class="muted">Chargement...</p></div>`}
async function loadSheet(){
  SHEET=await api("/api/call_sheet");renderSheet();
}
function renderSheet(){
  const el=document.getElementById("sheetCard");if(!el||!SHEET)return;
  const o=SHEET.options,B=SHEET.sheet,A=window._sheetAdd||(window._sheetAdd={});
  const lab=(list,id)=>((list||[]).find(x=>x.id===id)||{}).label||id;
  const entry=e=>`${esc(e.personnel)} · ${e.kind==="run"?"Course":"Passe"} : ${esc(lab(o[e.kind],e.play))}${e.tag?" ["+esc(e.tag.replace(/_/g," "))+"]":""}${e.formation?" · "+esc(lab(o.formations,e.formation)):""}`;
  el.innerHTML=`<h2>Play calling sheet</h2><p class="muted">Jeux préparés par situation (jusqu'à ${SHEET.max}, tirés au hasard parmi eux). En match, l'attaque suit la feuille ; situation sans jeu : le coordinateur décide. En direct, un bouton permet de passer en mode script.</p>
  ${SHEET.situations.map(s=>{
    const list=B[s.id]||[],a=A[s.id]||(A[s.id]={kind:"pass",personnel:"11",play:"",tag:""});
    const plays=a.kind==="run"?o.run:o.pass;
    const isOpen=(window._sheetOpen||{})[s.id]??list.length>0;
    return `<details ${isOpen?"open":""} ontoggle="(window._sheetOpen=window._sheetOpen||{})['${s.id}']=this.open" style="margin:4px 0"><summary><b>${esc(s.label)}</b> <span class="muted">(${list.length})</span></summary>
      ${list.map((e,i)=>`<div class="row" style="margin:2px 0">${entry(e)} <button class="btn" onclick="sheetDel('${s.id}',${i})">✕</button></div>`).join("")}
      ${list.length<SHEET.max?`<div class="row"><select onchange="sheetField('${s.id}','kind',this.value)"><option value="pass" ${a.kind==="pass"?"selected":""}>Passe</option><option value="run" ${a.kind==="run"?"selected":""}>Course</option></select>
        <select onchange="sheetField('${s.id}','personnel',this.value,true)">${o.personnel.map(x=>`<option value="${x.id}" ${x.id===a.personnel?"selected":""}>${esc(x.label)}</option>`).join("")}</select>
        <select onchange="sheetField('${s.id}','play',this.value)"><option value="">Jeu...</option>${plays.map(x=>`<option value="${x.id}" ${x.id===a.play?"selected":""}>${esc(x.label)}</option>`).join("")}</select>
        ${a.kind==="pass"?`<select onchange="sheetField('${s.id}','tag',this.value,true)"><option value="">aucun tag</option>${o.tags.map(x=>`<option value="${x.id}" ${x.id===a.tag?"selected":""}>${esc(x.label)}</option>`).join("")}</select>`:""}
        <button class="btn" onclick="sheetAdd('${s.id}')">Ajouter</button></div>${a.play?playPreview(a.play,renderSheet):""}`:""}</details>`;}).join("")}`;
}
function sheetField(sid,key,value,quiet){window._sheetAdd[sid][key]=value;if(key==="kind")window._sheetAdd[sid].play="";if(!quiet)renderSheet()}
async function sheetSave(sheet){try{SHEET=await api("/api/call_sheet_set",{sheet});renderSheet()}catch(e){toast(e.message,true)}}
function sheetAdd(sid){
  const a=window._sheetAdd[sid];if(!a.play){toast("Choisissez un jeu",true);return}
  const sheet={...SHEET.sheet};sheet[sid]=[...(sheet[sid]||[]),{personnel:a.personnel,kind:a.kind,play:a.play,tag:a.kind==="pass"?a.tag:"",formation:""}];
  a.play="";sheetSave(sheet);
}
function sheetDel(sid,i){const sheet={...SHEET.sheet};sheet[sid]=sheet[sid].filter((_,k)=>k!==i);sheetSave(sheet)}
async function saveFocus(){
  try{await api("/api/meeting_focus",{offense:window._focus.offense,defense:window._focus.defense});toast("Plan de match enregistré")}catch(e){toast(e.message,true);vSeason()}
}
function toggleFocus(side,id,box){
  const list=window._focus[side], i=list.indexOf(id);
  if(i>=0)list.splice(i,1);
  else{if(list.length>=window._focus.max){box.checked=false;toast(`Au plus ${window._focus.max} focus par côté`,true);return}list.push(id)}
  saveFocus();
}
function applySuggestion(side,id){
  const list=window._focus[side];
  if(!list.includes(id)){if(list.length>=window._focus.max)list.shift();list.push(id)}
  saveFocus().then(vSeason);
}

