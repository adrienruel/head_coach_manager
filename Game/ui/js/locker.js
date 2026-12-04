/* ---------- Vestiaire : cohésion d'équipe, moral, capitaines (Game/chemistry.py) ---------- */
const CHEM_LABELS={results:"Résultats récents",morale:"Moral des titulaires",coaches:"Staff (team chemistry)",leaders:"Leadership du vestiaire"};
function chemColor(v){return v>=70?"var(--good)":v>=50?"var(--warn)":"var(--bad)"}
async function vLocker(){
  const d=await api("/api/locker_room"); cache.locker=d;
  const c=d.chemistry;
  const comp=c?`<div class="card"><div class="row"><h2 style="margin:0">Cohésion d'équipe</h2><b style="font-size:28px;color:${chemColor(c.chemistry)}">${Math.round(c.chemistry)}</b>${d.league.rank?`<span class="muted">${d.league.rank}ᵉ sur ${d.league.teams}</span>`:""}</div>
    <p class="muted" style="font-size:12px">Elle donne jusqu'à ±1 point d'attributs à tous vos joueurs en match. Le moral individuel et le momentum du match jouent en plus : les joueurs sensibles réagissent plus fort aux résultats, aux touchdowns et aux turnovers.</p>
    ${Object.entries(CHEM_LABELS).map(([k,n])=>`<div class="bar"><span class="l" style="width:180px">${n}</span><div class="t"><i class="cur" style="width:${c[k]}%;background:${chemColor(c[k])}"></i></div><b style="width:32px;text-align:right">${Math.round(c[k])}</b></div>`).join("")}
    ${c.trouble>0?`<p class="bad" style="margin:4px 0">Troublemakers dans l'effectif : −${c.trouble}</p>`:""}${c.injury_pen>0.5?`<p class="bad" style="margin:4px 0">Perte de joueurs importants sur blessure : −${c.injury_pen.toFixed(1)}</p>`:""}${c.building>0?`<p class="good" style="margin:4px 0">Team building cette semaine : +${c.building}</p>`:""}</div>`
    :`<div class="card muted">La cohésion sera calculée après le premier match de la saison.</div>`;
  const caps=new Set(d.captains);
  const rows=d.players.map(p=>`<tr><td><input type="checkbox" ${caps.has(p.player_id)?"checked":""} onchange="toggleCaptain('${p.player_id}',this.checked)" title="Capitaine"></td>
    <td>${nameLink(p)}</td><td>${posTag(p.position)}</td><td class="num">${p.age}</td><td class="num">${p.exp}</td>
    <td title="Leadership ~${p.leadership_value}">${p.leadership}</td><td>${p.sensitivity}</td>
    <td class="num"><b style="color:${chemColor(p.morale)}">${p.morale}</b></td><td>${p.trouble?charTag(p.trouble):""}</td></tr>`).join("");
  const reqs=d.requests&&d.requests.length?`<div class="card"><h2 style="margin-top:0">Demandes de joueurs</h2>${d.requests.map(r=>`<div class="row" style="gap:8px;margin:4px 0"><b>${esc(r.name)}</b> ${posTag(r.position)} <span class="muted">réclame plus de temps de jeu${r.share!=null?` (${r.share} % des actions)`:""}</span>
      <button class="btn primary" onclick="answerRequest('${r.player_id}','promise')" title="Moral +10 ; il doit être titulaire dans les 3 semaines, sinon il sera furieux">Promettre du temps de jeu</button>
      <button class="btn" onclick="answerRequest('${r.player_id}','refuse')" title="Moral −5 ; il ne redemandera rien avant 4 semaines">Refuser</button></div>`).join("")}</div>`:"";
  $("#main").innerHTML=comp+reqs+`<div class="card"><div class="row"><h2 style="margin:0">Capitaines</h2><span class="muted">${d.captains.length}/${d.max_captains} · ${d.custom?"choisis par vous":"choisis automatiquement (meilleurs leaders titulaires)"}</span>
    ${d.custom?`<button class="btn" onclick="resetCaptains()">Revenir à l'auto</button>`:""}</div>
    <p class="muted" style="font-size:12px">Un capitaine à fort leadership soutient le moral de l'équipe, atténue l'effet des troublemakers et des mauvaises séries, et amortit le momentum adverse en match. Le leadership vient de la personnalité du joueur et de son expérience.</p>
    <div class="tablewrap"><table><thead><tr><th>C</th><th>Joueur</th><th>Pos</th><th>Âge</th><th>Exp.</th><th>Leadership</th><th>Sensibilité</th><th>Moral</th><th>Caractère</th></tr></thead><tbody>${rows}</tbody></table></div></div>`;
}
async function toggleCaptain(id,on){
  const cur=new Set(cache.locker.captains); on?cur.add(id):cur.delete(id);
  try{await api("/api/captains_set",{ids:[...cur]});vLocker()}catch(e){toast(e.message,true);vLocker()}
}
async function resetCaptains(){try{await api("/api/captains_set",{ids:[]});vLocker()}catch(e){toast(e.message,true)}}
async function answerRequest(id,answer){try{await api("/api/locker_request",{player_id:id,answer});vLocker()}catch(e){toast(e.message,true)}}
