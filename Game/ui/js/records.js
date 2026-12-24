/* ---------- Record Watch (Game/record_watch.py) : la carte de la page Saison, et les mêmes lignes dans l'émission du mardi ---------- */
const recTag=(t,plain)=>plain&&typeof repTag==="function"?repTag(t):`<span class="muted">${esc(t)}</span>`;
const recRow=(r,plain)=>`<li class="${r.mine?"mine":""} ${r.tier}"><div class="rw-n">${r.id&&!r.coach?`<a class="pl" onclick="showPlayer('${esc(r.id)}')">${esc(r.name)}</a>`:`<b>${esc(r.name)}</b>`} ${r.pos?posTag(r.pos)+" ":""}${r.name===r.team?"":recTag(r.team,plain)}</div>
  <div class="rw-t"><b>${esc(r.have)}</b>${r.need?`, ${esc(r.need)}`:""}${r.pace?` <span class="muted">${esc(r.pace)}</span>`:""}</div>${r.share===null?"":`<i class="rw-b"><u style="width:${Math.round(100*r.share)}%"></u></i>`}${r.holder?`<div class="muted fs12">${esc(r.holder)}</div>`:""}</li>`;
const recRows=(l,plain)=>`<ul class="rw">${l.map(r=>recRow(r,plain)).join("")}</ul>`;
async function recordCard(){let d;try{d=await api("/api/record_watch")}catch(e){return""}if(!d.on||!d.rows.length&&!d.fallen.length)return"";
  return`<div class="card"><h2>Record watch</h2>${d.fallen.length?`<ul class="rw-f">${d.fallen.slice(0,4).map(e=>`<li class="${e.missed?"missed":""}">${esc(e.text)}</li>`).join("")}</ul>`:""}${d.rows.length?recRows(d.rows):`<p class="muted">Nobody is close to anything this week.</p>`}</div>`}
