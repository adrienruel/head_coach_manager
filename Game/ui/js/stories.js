/* ---------- les histoires de la ligue (Game/stories.py) : une carrière en chapitres ---------- */
let STO_ALL=false;
const stoHead=s=>`<p class="row my4"><a class="pl" onclick="showPlayer('${s.player_id}')"><b>${esc(s.name)}</b></a> ${posTag(s.position)} <span class="muted">${esc(s.team||"")}</span>${s.ended?` <span class="chip">${esc(s.ending)}</span>`:""}</p>`;
const stoMine=s=>`<div class="card life">${stoHead(s)}<h3>${esc(s.label)}</h3><p class="ask">${esc(s.ask)}</p><p>${esc(s.hook)} ${esc(s.past)}</p>${lifeChapters(s)}${s.said.length?`<p class="fs12"><b>Between you two</b>${s.trust?` <span class="chip ${s.trust.includes("careful")?"bad":"good"}">${esc(s.trust)}</span>`:""}</p><ul class="life-s">${s.said.map(x=>`<li>${x.year}. ${esc(x.text)}</li>`).join("")}</ul>`:""}</div>`;
const stoRow=s=>{const c=s.chapters[s.chapters.length-1];return`<div class="card life">${stoHead(s)}<p class="ask">${esc(s.ended?s.label:s.ask)}</p>${s.hook?`<p>${esc(s.hook)}</p>`:""}${c?`<p><span class="muted fs12">${esc(c.when)}</span><br><b>${esc(c.title)}.</b> ${esc(c.fact)} <em>${esc(c.text)}</em>${c.you?` ${esc(c.you)}`:""}</p>`:""}</div>`};
async function vStories(){
  const d=cache.stories??=await api("/api/stories");if(tab!=="stories")return;
  if(!d.enabled){$("#main").innerHTML=`<div class="card muted">Stories are turned off in this game. You can turn them on in My Profile, under Game version.</div>`;return}
  const more=d.league.length>12&&!STO_ALL,row=l=>`<div class="sto">${l.map(stoRow).join("")}</div>`;
  $("#main").innerHTML=`<h2>In your locker room</h2>${d.mine.length?`<div class="sto">${d.mine.map(stoMine).join("")}</div>`:`<div class="card muted">Nobody on your team has a story that people tell. It starts with a draft pick, a comeback or a man in the wrong place at the right time.</div>`}
    <h2>Around the league</h2>${d.league.length?row(more?d.league.slice(0,12):d.league)+(more?`<p><button class="btn" onclick="STO_ALL=true;vStories()">Show all ${d.league.length}</button></p>`:""):`<div class="card muted">Quiet for now. The next draft class will bring some.</div>`}
    ${d.closed.length?`<h2>Closed books</h2>${row(d.closed)}`:""}`}
