/* ---------- compositions et substitutions ----------
   Le même écran en plein match (pause du match en 3D, bouton « Lineup » du match en 2D) et dans l'onglet Depth chart : l'ordre des joueurs à un poste,
   et les packages (« en Trips, tel joueur prend telle place »). En match, tout s'applique au snap suivant (FootballEngine/substitutions.py). */
const LU=(()=>{
  const U={data:null,live:false,side:"offense",view:"depth",pos:null,key:null,box:null,busy:false,dirty:{}};
  const SPOT={RB2:"FB / 2nd back",WR1:"WR 1 (X)",WR2:"WR 2 (Z)",WR3:"WR 3 (slot)",WR4:"WR 4 (slot)",TE1:"TE 1",TE2:"TE 2",TE3:"TE 3"};
  const sides=()=>Object.keys(U.data.sides),cur=()=>U.data.sides[U.side],js=x=>esc(JSON.stringify(x));
  async function load(live,box){U.live=live;U.box=box;try{const l=live?(await api("/api/live_decide",{action:"lineup"})).lineup:await api("/api/packages");take(l)}catch(e){toast(e.message,true)}}
  function take(l){U.data=l;if(!l.sides[U.side])U.side=sides()[0];if(!U.side){U.box().innerHTML=`<p class="muted">Your staff picks the players: this is outside your responsibilities.</p>`;return}
    if(!cur().positions[U.pos])U.pos=Object.keys(cur().positions)[0];if(!cur().packages.some(p=>p.key===U.key))U.key=cur().packages[U.side==="offense"?1:0].key;if(!U.live)U.view="package";draw()}
  async function send(body){if(U.busy)return;U.busy=true;try{take(U.live?(await api("/api/live_decide",body)).lineup:await api("/api/packages_set",body))}catch(e){toast(e.message,true)}finally{U.busy=false}}
  const state=p=>p.out?`<span class="chip bad">Injured</span>`:p.resting?`<span class="chip warn">Resting</span>`:"";
  function draw(){const el=U.box&&U.box();if(!el)return;const c=cur(),tab=(k,n,on,f)=>`<button class="btn ${on?"primary":""}" aria-pressed="${on}" onclick="LU.${f}('${k}')">${n}</button>`;
    el.innerHTML=`<div class="row">${sides().map(s=>tab(s,s==="offense"?"Offense":"Defense",U.side===s,"side")).join("")}${U.live?`<span class="ml-auto"></span>${tab("depth","Depth chart",U.view==="depth","view")}${tab("package","By formation",U.view==="package","view")}`:""}</div>${U.view==="depth"?depth(c):pack(c)}`}
  /* ordre d'un poste, pour ce match ; « Keep » l'enregistre pour les suivants */
  function depth(c){const l=c.positions[U.pos];
    return `<div class="row my10">${Object.keys(c.positions).map(p=>`<button class="btn ${p===U.pos?"primary":""}" aria-pressed="${p===U.pos}" onclick="LU.pos('${p}')">${p}</button>`).join("")}</div>
      <table class="scores lutab"><tbody>${l.map((p,i)=>`<tr class="${p.out?"muted":""}"><td class="num">${i+1}</td><td>${p.num?`<span class="muted">${p.num}</span> `:""}<b>${esc(p.name)}</b> ${p.role?`<span class="muted fs12">${esc(p.role)}</span>`:""} ${state(p)}</td><td class="num">${gr(p.grade,0)}</td>
        <td class="luen" title="Energy ${p.energy}%"><span class="bar"><span class="t"><i class="cur" style="width:${p.energy}%;background:${p.energy>=70?"var(--good)":p.energy>=45?"var(--warn)":"var(--bad)"}"></i></span></span></td>
        <td class="lubt"><button class="btn" ${i?"":"disabled"} onclick="LU.move(${i},-1)" aria-label="Move ${esc(p.name)} up">↑</button> <button class="btn" ${i<l.length-1?"":"disabled"} onclick="LU.move(${i},1)" aria-label="Move ${esc(p.name)} down">↓</button> <button class="btn" ${i?"":"disabled"} onclick="LU.move(${i},${-i})">Start</button></td></tr>`).join("")}</tbody></table>
      <p class="row mb0"><span class="muted fs12">For this game, from the next snap. A tired player still rests until he has recovered.</span>${U.dirty[U.pos]?`<button class="btn ml-auto" onclick="LU.keep()">Keep this order for the next games</button>`:""}</p>`}
  /* package : une place = un joueur, ou « Auto » (le depth chart) */
  function pack(c){const pk=c.packages.find(p=>p.key===U.key),row=c.set[U.key]||{},all=Object.values(U.data.sides).flatMap(s=>Object.values(s.positions).flat()),set=k=>Object.keys(c.set[k]||{}).length;
    const group=(n,f)=>{const l=c.packages.filter(f);return l.length?`<optgroup label="${n}">${l.map(p=>`<option value="${p.key}" ${p.key===U.key?"selected":""}>${esc(p.label)}${set(p.key)?` (${set(p.key)} set)`:""}</option>`).join("")}</optgroup>`:""};
    return `<div class="row my10"><label>On this formation or personnel <select onchange="LU.key(this.value)">${U.side==="offense"?group("Your formations",p=>p.own)+group("Formations",p=>!p.own&&!p.key.startsWith("p:"))+group("Personnel",p=>p.key.startsWith("p:")):group("Personnel",()=>true)}</select></label>${set(U.key)?`<button class="btn ml-auto" onclick="LU.clear()">Reset this package</button>`:""}</div>
      <div class="luspots">${pk.slots.map(s=>`<label class="${row[s.slot]?"on":""}"><span>${SPOT[s.slot]||s.slot}</span><select onchange="LU.slot('${s.slot}',this.value)"><option value="">Auto</option>${s.from.map(pos=>{const l=all.filter(p=>p.pos===pos);return l.length?`<optgroup label="${pos}">${l.map(p=>`<option value="${p.id}" ${row[s.slot]===p.id?"selected":""}>${p.num?p.num+" ":""}${esc(p.name)} · ${p.grade}${p.out?" · injured":p.resting?" · resting":""}</option>`).join("")}</optgroup>`:""}).join("")}</select></label>`).join("")}</div>
      <p class="muted fs12 mb0">${U.live?"From the next snap, and kept for the next games.":"Used in every game, live or simulated."} Auto follows the depth chart. A formation setting wins over a personnel setting. An injured or exhausted player is replaced by the staff.</p>`}
  function modal(){$("#modalBox").innerHTML=`<div class="row jsb"><h2 class="m0">Lineup</h2><button class="btn" onclick="closeModal()">Close</button></div><div id="luBox" class="my10"></div>`;$("#modal").style.display="flex";U.dirty={};load(true,()=>document.getElementById("luBox"))}
  return{load,modal,draw,get data(){return U.data},side(s){U.side=s;U.pos=U.key=null;take(U.data)},view(v){U.view=v;draw()},pos(p){U.pos=p;draw()},key(k){U.key=k;draw()},
    move(i,d){const o=cur().positions[U.pos].map(p=>p.id),[x]=o.splice(i,1);o.splice(i+d,0,x);U.dirty[U.pos]=true;send({action:"depth",position:U.pos,order:o})},
    async keep(){try{await api("/api/depth_set",{position:U.pos,order:cur().positions[U.pos].map(p=>p.id)});delete U.dirty[U.pos];toast("Depth chart saved");draw()}catch(e){toast(e.message,true)}},
    slot(s,id){send({action:"package",side:U.side,key:U.key,slot:s,player_id:id||null})},clear(){send({action:"package",side:U.side,key:U.key,slot:null})}}})();
