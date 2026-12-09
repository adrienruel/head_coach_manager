/* ---------- Actualités : articles générés par un LLM local (Game/news.py, Game/news_series.py) ---------- */
let NEWS_TIMER=null, NEWS_FILTER="all";
async function vNews(){
  clearTimeout(NEWS_TIMER);
  const n=await api("/api/news");
  const modeSel=`<select onchange="newsMode(this.value)" title="News articles are generated in the background; the simulation never waits">${Object.entries(n.modes).map(([k,v])=>`<option value="${k}" ${k===n.mode?"selected":""}>${esc(v)}</option>`).join("")}</select>`;
  const llm=n.mode==="ai"?(n.llm.available?`<span class="chip good">Local AI: ${esc(n.llm.model)}</span>`:`<span class="chip warn" title="Run Ollama and download this model (variable NEWS_LLM_MODEL to change it)">Local AI unavailable: template articles</span>`):"";
  const gen=n.generating?`<span class="chip warn">✍️ ${n.generating} article(s) in progress...</span>`:"";
  const head=`<div class="card"><div class="row" style="gap:8px;flex-wrap:wrap"><h2 style="margin:0">News</h2>${modeSel} ${llm} ${gen}
      ${n.mode!=="off"?`<button class="btn" onclick="newsGenerate()" title="Write an article on the top prospects now">Prospects article</button>`:""}</div>
    <p class="muted">Throughout the year: prospects (start of season, updated every 4 weeks), pre-draft calendar milestones, free agency preview, preview, live commentary, and draft recap. The media only knows public information.</p></div>`;
  if(n.mode==="off"){$("#main").innerHTML=head+`<div class="card muted">News is disabled: nothing is written and no AI calls are made. Choose another setting above to reactivate it.</div>`;return}
  const filters=`<div class="row" style="gap:6px;flex-wrap:wrap">${[["all","All"],...Object.entries(n.series)].map(([k,v])=>`<button class="btn ${NEWS_FILTER===k?"primary":""}" onclick="NEWS_FILTER='${k}';vNews()">${esc(v)}</button>`).join("")}</div>`;
  const feed=n.feed.length&&(NEWS_FILTER==="all"||NEWS_FILTER==="draft_live")?`<div class="card"><h2 style="margin:0 0 6px">🎙️ Live Draft</h2>${n.feed.slice(0,20).map(f=>`<div style="margin:6px 0"><b>${f.week!=null?"":""}</b>${esc(f.body)}${f.source==="llm"?' <span class="muted" style="font-size:11px">· AI</span>':""}</div>`).join("")}</div>`:"";
  const arts=n.articles.filter(a=>NEWS_FILTER==="all"||a.series===NEWS_FILTER).map(a=>`<div class="card"><h2 style="margin:0 0 4px">${esc(a.title)}</h2>
    <div class="muted" style="font-size:12px;margin-bottom:8px">${esc(a.author)}${a.outlet?" · "+esc(a.outlet):""} · ${esc(n.series[a.series]||a.series)} · Season ${a.year} · ${a.source==="llm"?"written by local AI":a.source==="template"?"automatically written (template)":"erreur"}</div>
    ${a.body.split(/\n\n+/).map(p=>`<p>${esc(p)}</p>`).join("")}
    ${(a.notes||[]).length?`<details class="muted" style="font-size:12px"><summary>Quality control</summary>${a.notes.map(esc).join("<br>")}</details>`:""}</div>`).join("");
  $("#main").innerHTML=head+`<div class="card">${filters}</div>`+feed+(arts||`<div class="card muted">No articles for now.</div>`);
  if(n.generating&&tab==="news")NEWS_TIMER=setTimeout(()=>{if(tab==="news")vNews()},4000);
}
async function newsGenerate(){
  try{await api("/api/news_generate",{});toast("Writing started");await vNews()}catch(e){toast(e.message,true)}
}
async function newsMode(m){
  try{await api("/api/news_mode",{mode:m});toast("Settings saved");await vNews()}catch(e){toast(e.message,true)}
}
