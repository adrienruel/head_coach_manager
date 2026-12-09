/* ---------- Actualités : articles générés par un LLM local (Game/news.py, Game/news_series.py) ---------- */
let NEWS_TIMER=null, NEWS_FILTER="all";
async function vNews(){
  clearTimeout(NEWS_TIMER);
  const n=await api("/api/news");
  const modeSel=`<select onchange="newsMode(this.value)" title="Les actualités sont rédigées en tâche de fond, la simulation n'attend jamais">${Object.entries(n.modes).map(([k,v])=>`<option value="${k}" ${k===n.mode?"selected":""}>${esc(v)}</option>`).join("")}</select>`;
  const llm=n.mode==="ai"?(n.llm.available?`<span class="chip good">IA locale : ${esc(n.llm.model)}</span>`:`<span class="chip warn" title="Lancez Ollama et téléchargez ce modèle (variable NEWS_LLM_MODEL pour en changer)">IA locale indisponible : articles à gabarit</span>`):"";
  const gen=n.generating?`<span class="chip warn">✍️ ${n.generating} article(s) en cours de rédaction...</span>`:"";
  const head=`<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap"><h2 style="margin:0">Actualités</h2>${modeSel} ${llm} ${gen}
      ${n.mode!=="off"?`<button class="btn" onclick="newsGenerate()" title="Rédige maintenant un article sur le top des prospects">Article prospects</button>`:""}</div>
    <p class="muted">Au fil de l'année : prospects (début de saison, mise à jour toutes les 4 semaines), étapes du calendrier pré-draft, preview de la free agency, preview, commentaires en direct et bilan de la draft. Les médias ne connaissent que l'information publique.</p></div>`;
  if(n.mode==="off"){$("#main").innerHTML=head+`<div class="card muted">Les actualités sont désactivées : rien n'est rédigé et aucun appel à une IA n'est fait. Choisissez un autre réglage ci-dessus pour les réactiver.</div>`;return}
  const filters=`<div class="row" style="gap:6px;flex-wrap:wrap">${[["all","Tout"],...Object.entries(n.series)].map(([k,v])=>`<button class="btn ${NEWS_FILTER===k?"primary":""}" onclick="NEWS_FILTER='${k}';vNews()">${esc(v)}</button>`).join("")}</div>`;
  const feed=n.feed.length&&(NEWS_FILTER==="all"||NEWS_FILTER==="draft_live")?`<div class="card"><h2 style="margin:0 0 6px">🎙️ Draft en direct</h2>${n.feed.slice(0,20).map(f=>`<div style="margin:6px 0"><b>${f.week!=null?"":""}</b>${esc(f.body)}${f.source==="llm"?' <span class="muted" style="font-size:11px">· IA</span>':""}</div>`).join("")}</div>`:"";
  const arts=n.articles.filter(a=>NEWS_FILTER==="all"||a.series===NEWS_FILTER).map(a=>`<div class="card"><h2 style="margin:0 0 4px">${esc(a.title)}</h2>
    <div class="muted" style="font-size:12px;margin-bottom:8px">${esc(a.author)}${a.outlet?" · "+esc(a.outlet):""} · ${esc(n.series[a.series]||a.series)} · saison ${a.year} · ${a.source==="llm"?"rédigé par l'IA locale":a.source==="template"?"rédigé automatiquement (gabarit)":"erreur"}</div>
    ${a.body.split(/\n\n+/).map(p=>`<p>${esc(p)}</p>`).join("")}
    ${(a.notes||[]).length?`<details class="muted" style="font-size:12px"><summary>Contrôle qualité</summary>${a.notes.map(esc).join("<br>")}</details>`:""}</div>`).join("");
  $("#main").innerHTML=head+`<div class="card">${filters}</div>`+feed+(arts||`<div class="card muted">Aucun article pour le moment.</div>`);
  if(n.generating&&tab==="news")NEWS_TIMER=setTimeout(()=>{if(tab==="news")vNews()},4000);
}
async function newsGenerate(){
  try{await api("/api/news_generate",{});toast("Rédaction lancée");await vNews()}catch(e){toast(e.message,true)}
}
async function newsMode(m){
  try{await api("/api/news_mode",{mode:m});toast("Réglage enregistré");await vNews()}catch(e){toast(e.message,true)}
}
