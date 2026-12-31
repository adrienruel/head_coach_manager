/* ---------- Le carnet du coach (Game/notebook.py) : écrit au coaches meeting ou au scouting, relu pendant le match ----------
   Une note peut viser un moment : pendant le match, celles du moment s'affichent toutes seules en bas de l'écran. */
const NB=(()=>{
  const U={d:null,team:null,box:null,edit:null,pin:"",off:false};
  const where=()=>U.box&&U.box();
  async function load(team,box){U.team=team||null;U.edit=null;U.box=box;try{U.d=await api("/api/notebook"+(team?"?team="+encodeURIComponent(team):""));draw()}catch(e){const b=where();if(b)b.innerHTML=`<p class="bad">${esc(e.message)}</p>`}}
  /* le moment du match : mêmes mots que le rapport de scouting */
  function now(l){
    if(!l||l.finished||!l.offense)return null;
    const w=new Set(),d=l.down,n=l.distance,y=l.yard_line,me=l.score[l.user],op=l.score[l.opponent];
    if(d>=3){if(n<=2)w.add("third_short");else if(n>=7)w.add("third_long")}
    if(y>=80)w.add("red_zone");if(y<=10)w.add("backed_up");if(d===2&&n>=8)w.add("second_long");if(d===1&&n===10)w.add("first_ten");
    if((l.quarter===2||l.quarter===4)&&l.clock<=120)w.add("two_minute");if(me>op)w.add("ahead");if(me<op)w.add("behind");
    return{side:l.offense===l.user?"offense":"defense",when:w};
  }
  const fits=(n,m)=>m&&(!n.side||n.side===m.side)&&(!n.when||m.when.has(n.when));
  const live=()=>typeof LIVE!=="undefined"&&LIVE&&!LIVE.finished?LIVE:null;
  const sel=(id,o,v)=>`<select id="${id}">${Object.entries(o).map(([k,t])=>`<option value="${k}" ${k===v?"selected":""}>${esc(t)}</option>`).join("")}</select>`;
  function draw(){
    const b=where(),d=U.d;if(!b||!d)return;
    if(!d.opponent){b.innerHTML=`<p class="muted">No opponent this week.</p>`;return}
    const m=now(live()),e=U.edit?d.notes.find(n=>n.id===U.edit):null,tag=n=>[n.side&&d.sides[n.side],n.when&&d.when[n.when]].filter(Boolean).map(t=>`<span class="chip">${esc(t)}</span>`).join(" ");
    const list=d.notes.slice().sort((a,z)=>(m?(+!!(z.when||z.side)&&fits(z,m))-(+!!(a.when||a.side)&&fits(a,m)):0)||a.id-z.id);
    b.innerHTML=`<div class="nblist">${list.map(n=>`<div class="nbnote ${m&&(n.when||n.side)&&fits(n,m)?"now":""}"><div>${esc(n.text)} ${tag(n)}</div><span><button class="btn" onclick="NB.edit(${n.id})" title="Edit" aria-label="Edit this note">✎</button> <button class="btn" onclick="NB.drop(${n.id})" title="Delete" aria-label="Delete this note">✕</button></span></div>`).join("")||`<p class="muted">Nothing written about the ${esc(d.opponent)} yet. What do you want to remember on Sunday?</p>`}</div>
      <textarea id="nbText" rows="2" maxlength="240" style="width:100%;box-sizing:border-box" placeholder="3rd and long: they blitz the corner, call the screen">${e?esc(e.text):""}</textarea>
      <div class="row g6">${sel("nbSide",d.sides,e?e.side:"")}${sel("nbWhen",d.when,e?e.when:"")}<button class="btn primary" onclick="NB.save()">${e?"Save":"Add the note"}</button>${e?`<button class="btn" onclick="NB.edit(null)">Cancel</button>`:""}<span class="muted fs12">${d.notes.length}/${d.max}</span></div>
      <p class="muted fs12 mb0">A note with a moment comes up by itself during the game when that moment arrives. The notebook on this team is kept for the next time you play them.</p>`;
  }
  async function send(url,body){try{U.d=await api(url,{...body,team:U.team||(U.d&&U.d.opponent)});U.edit=null;U.pin="";draw();pin(true)}catch(e){toast(e.message,true)}}
  function pin(force){
    const l=live();let el=document.getElementById("nbPin");
    if(!l||!U.d||U.d.opponent!==l.opponent||U.off){if(el)el.remove();U.pin="";return}
    const m=now(l),hit=U.d.notes.filter(n=>(n.when||n.side)&&fits(n,m)).sort((a,z)=>(+!!z.when)-(+!!a.when)).slice(0,3),key=hit.map(n=>n.id+n.text).join("|");
    if(key===U.pin&&!force)return;U.pin=key;if(!hit.length){if(el)el.remove();return}
    if(!el){el=document.createElement("div");el.id="nbPin";el.setAttribute("role","status");document.body.append(el)}
    el.classList.toggle("up",typeof GD!=="undefined"&&!!GD.on);
    el.innerHTML=`<button onclick="NB.hide()" title="Hide for this game" aria-label="Hide my notes">✕</button><b>My notes</b>${hit.map(n=>`<div>${esc(n.text)}</div>`).join("")}`;
  }
  /* pendant un match : le carnet de l'adversaire se charge une fois, puis suit la situation */
  let busy=false;
  setInterval(async()=>{const l=live();if(!l){U.off=false;const el=document.getElementById("nbPin");if(el)el.remove();U.pin="";return}
    if((!U.d||U.d.opponent!==l.opponent)&&!busy){busy=true;try{U.team=l.opponent;U.d=await api("/api/notebook?team="+encodeURIComponent(l.opponent))}catch(e){}setTimeout(()=>busy=false,8000)}pin()},900);
  return{load,draw,save(){send("/api/notebook_put",{id:U.edit,text:$("#nbText").value,side:$("#nbSide").value,when:$("#nbWhen").value})},drop(id){send("/api/notebook_drop",{id})},edit(id){U.edit=id;draw();const t=$("#nbText");if(t)t.focus()},
    hide(){U.off=true;pin()},
    /* « garder » une ligne du rapport de scouting */
    async keep(text,team,when,side){try{await api("/api/notebook_put",{text,team,when:when||"",side:side||""});toast("Written in your notebook");if(where())load(U.team,U.box)}catch(e){toast(e.message,true)}},
    modal(team){$("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">My notebook${team?": "+esc(team):""}</h2><button class="btn" onclick="closeModal()">Close</button></div><div id="nbBox" class="my10"></div>`;$("#modal").style.display="flex";load(team,()=>document.getElementById("nbBox"))},
    card(opp){setTimeout(()=>load(opp,()=>document.getElementById("nbCard")),0);return `<div class="card"><h2 class="mt0">My notebook <span class="muted fs12 fw4">for the ${esc(opp)}, readable during the game</span></h2><div id="nbCard"></div></div>`}};
})();
const keepBtn=(text,team,when,side)=>`<button class="btn nbkeep" data-t="${esc(text)}" data-team="${esc(team||"")}" data-w="${when||""}" data-s="${side||""}" onclick="NB.keep(this.dataset.t,this.dataset.team,this.dataset.w,this.dataset.s)" title="Write it in my notebook" aria-label="Write it in my notebook">✎</button>`;
