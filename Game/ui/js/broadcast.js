/* ---------- habillage de diffusion du match en 3D ----------
   L'avant-match (affiche, coachs, joueurs à suivre), les bandeaux pendant les temps morts (joueur, série, équipes), les souvenirs rappelés au bon moment, l'homme du match.
   Les faits viennent de Game/show.py (lus une fois) et des statistiques du match ; rien n'annonce une action qui n'a pas encore été montrée. Un seul bandeau à la fois, jamais
   pendant une action, et rarement : GAP secondes au moins entre deux. Se coupe dans Pause > Controls.
   Record Watch (Game/record_live.py) : chaque action porte ce qui vient de tomber et ce qui peut tomber dans la série ; montré seulement une fois l'action finie. */
const BCAST=(()=>{
  const GAP=40,HOLD=6.5,G={QB:"Q",RB:"R",FB:"R",WR:"W",TE:"T",OL:"O",DL:"D",LB:"L",CB:"C",S:"S",K:"K",P:"K",LS:"O"};
  let el=null,show=null,on=true,left=0,quiet=0,cand=[],seen=new Set(),told=new Set(),drive=null,batch={n:0,box:null},face=null,sticky=false,seq=0,cnt=null,recOn=true;
  const kit=t=>(LIVE&&LIVE.kits&&LIVE.kits[t])||{fill:"#223",trim:"#fff",text:"#fff"},ink=t=>`background:${kit(t).fill};color:${kit(t).text}`;
  const num=(t,id)=>(kit(t).num||{})[id]||"",P=id=>(show&&show.players||{})[id];
  /* Prénom “Surnom” Nom */
  const named=(p,name)=>{const n=p.name||name||"",i=n.indexOf(" ");return p.nick&&i>0?`${n.slice(0,i)} “${p.nick}”${n.slice(i)}`:n};
  const last=n=>String(n||"").split(" ").slice(-1)[0];
  async function open(view){el=document.createElement("div");el.className="bc";el.setAttribute("role","status");view.append(el);cnt=document.createElement("div");cnt.className="bcn";view.append(cnt);show=null;left=0;quiet=0;cand=[];seen=new Set();told=new Set();drive=null;batch={n:0,box:null};face=null;sticky=false;
    if(!on)return;try{show=await api("/api/live_show");if(!show||!show.teams)show=null;if(typeof R3D!=="undefined"){R3D.mood=show?show.mood:"dusk";R3D.wall=show&&show.wall||[]}}catch(e){show=null}}
  function put(html,cls,secs,stay){if(!el)return;seq++;el.className="bc on "+(cls||"");el.innerHTML=html;left=secs;sticky=!!stay}
  const hide=only=>{if(only&&!sticky)return;if(el&&el.classList.contains("on")){el.classList.remove("on");left=0;sticky=false;face=null}};
  /* le visage du joueur, dessiné par le moteur 3D : ajouté quand il est prêt */
  function portrait(id,pos,team,img){if(typeof R3D==="undefined"||!R3D.portrait)return;R3D.portrait(G[pos]||"L",+num(team,id)||0,kit(team),200,"bare",(kit(team).look||{})[id]).then(u=>{if(u&&img&&img.isConnected){img.src=u;img.hidden=false}}).catch(()=>{})}
  const faces=()=>el.querySelectorAll("img[data-id]").forEach(i=>portrait(i.dataset.id,i.dataset.pos,i.dataset.team,i));
  const pic=(id,pos,team)=>`<img data-id="${esc(id)}" data-pos="${esc(pos)}" data-team="${esc(team)}" alt="" hidden>`;
  const memo=m=>m?`<p class="bm"><b>${esc(m.when)}</b> ${esc(m.headline)}</p>`:"";

  /* ---------- avant-match ---------- : une suite de plans, espace pour passer au suivant */
  function beats(l){if(!on||!show)return[];const T=show.teams,a=l.away,h=l.home,out=[];
    if(show.prime)out.push({secs:4,shot:"fly",cls:"wide prime",html:`<div class="bn"><b>${esc(show.prime)}</b><span>${esc(show.when)}</span><i>${esc(a)} at ${esc(h)}</i></div>`});
    const side=(t,c)=>`<div class="${c}" style="${ink(t)}"><b>${esc(t)}</b>${T[t].record?`<strong>${T[t].record}</strong>`:""}<span>${esc([T[t].standing,T[t].streak].filter(Boolean).join(" · "))}</span></div>`;
    out.push({secs:6.5,shot:"fly",cls:"wide",html:`<div class="bt">${esc(show.prime||show.title||"Kickoff")}${show.stakes?` <span>${esc(show.stakes)}</span>`:""}</div><div class="bv">${side(a,"l")}<i>at</i>${side(h,"r")}</div>${show.shared?memo(show.shared):show.last?`<p class="bm"><b>Last meeting</b> ${esc(show.last)}</p>`:""}`});
    const rv=show.rival;if(rv)out.push({secs:5,shot:"coach",coach:h,cls:"wide",html:`<div class="bt">${esc(rv.label)}</div><div class="bv">${[[a,rv.names[1],"l"],[h,rv.names[0],"r"]].map(([t,n,c])=>`<div class="${c}" style="${ink(t)}"><b>${esc(n)}</b><span>${esc(t)}</span></div>`).join("<i>and</i>")}</div><p class="bm">${rv.record?`<b>${esc(rv.record)}</b> `:""}${esc(rv.text)}</p>`});
    for(const t of[a,h]){const c=T[t].coach,s=T[t];if(c&&c.name&&(c.memory||s.scored!=null))out.push({secs:3.8,shot:"coach",coach:t,html:`<div class="bh" style="${ink(t)}"><div><b>${esc(c.name)}</b><span>${esc(t)} head coach</span></div></div>${s.scored!=null?`<p>${s.scored} points scored per game, ${s.allowed} allowed</p>`:""}${memo(c.memory)}`})}
    const w=[a,h].flatMap(t=>(T[t].watch||[]).map(id=>[t,id])).filter(([,id])=>P(id));
    const sc=GD.scenes()&&show.scenes||{};
    if(sc.back)out.push({secs:4.6,shot:"hero",cast:[actor(sc.back)],html:`<div class="bh" style="${ink(sc.back.team)}"><div><i>Back today</i><b>${esc(named(P(sc.back.id)||{},sc.back.name))}</b><span>${esc(sc.back.team)} ${esc(sc.back.pos)}</span></div></div><p>${esc(sc.back.text)}</p>`});
    if(sc.duo&&sc.duo.text)out.push({secs:5,shot:"duo",cast:sc.duo.cast.map(actor),cls:"wide",html:`<div class="bt">${esc(sc.duo.title)}</div><p class="bm">${esc(sc.duo.text)}</p>`});
    if(w.length>1)out.push({secs:7,shot:sc.duo&&!sc.duo.text?"duo":"fly",cast:sc.duo&&sc.duo.cast.map(actor),cls:"wide",html:`<div class="bt">Players to watch</div><div class="bw">${w.map(([t,id])=>{const p=P(id);return`<div><div class="bp" style="background:${kit(t).fill};border-color:${kit(t).trim}">${pic(id,p.pos,t)}</div><b>${esc(p.name)}</b><span>${esc(t)} ${esc(p.pos)}${num(t,id)?" · "+num(t,id):""}</span>${p.line?`<p>${esc(p.line)}${show.stat_year!==show.year?` in ${show.stat_year}`:""}</p>`:""}${p.chase&&recOn?`<em class="ch">${esc(p.chase)}</em>`:p.honor?`<em>${esc(p.honor)}</em>`:""}</div>`}).join("")}</div>`});
    return out}
  /* un personnage des petites scènes (replay_scenes.js) */
  const actor=x=>({id:x.id,g:G[x.pos]||"L",num:+num(x.team,x.id)||0,team:x.team,name:x.name});
  /* sa famille en tribune : quand il vient de réussir quelque chose, sinon à la fin d'un quart-temps ; une fois par match */
  function family(id){const f=on&&show&&show.scenes&&show.scenes.family;if(!f||seen.has("family")||id!==undefined&&id!==f.id)return null;seen.add("family");return{cast:[actor(f)],say:()=>{put(`<div class="bh" style="${ink(f.team)}"><div><i>In the stands</i><b>${esc(f.who[0].toUpperCase()+f.who.slice(1))}</b><span>${esc(named(P(f.id)||{},f.name))} · ${esc(f.team)}</span></div></div>`,"",3.4,true)}}}
  const beat=b=>{put(b.html,b.cls,99,true);faces()};

  /* ---------- pendant le match ---------- */
  /* la réponse du serveur contient des actions pas encore montrées : on garde les statistiques d'avant pour ne rien annoncer */
  const take=(old,l,n)=>{batch={n,box:old&&old.box||null}};
  const box=wait=>wait===0?LIVE.box:wait===batch.n?batch.box:null;
  function line(b,id){const r=b&&b.players;if(!r)return"";const out=[];for(const t in r)for(const[k,rows]of Object.entries(r[t])){const x=rows.find(x=>x.id===id);if(!x)continue;
      if(k==="passing"&&x.att)out.push(`${x.cmp} of ${x.att}, ${x.yds} yards`,x.td&&`${x.td} TD`,x.int&&`${x.int} INT`);else if(k==="rushing"&&x.att)out.push(`${x.att} carr${x.att>1?"ies":"y"}, ${x.yds} yards`,x.td&&`${x.td} TD`);else if(k==="receiving"&&x.rec)out.push(`${x.rec} catch${x.rec>1?"es":""}, ${x.yds} yards`,x.td&&`${x.td} TD`);
      else if(k==="defense")out.push(x.tkl&&`${x.tkl} tackle${x.tkl>1?"s":""}`,x.sck&&`${x.sck} sack${x.sck>1?"s":""}`,x.int&&`${x.int} INT`);else if(k==="kicking"&&x.fga)out.push(`${x.fgm} of ${x.fga} field goals`)}return out.filter(Boolean).join(", ")}
  const ask=(key,prio,make)=>{if(on&&!seen.has(key)&&!cand.some(c=>c.key===key))cand.push({key,prio,make,age:0})};
  function player(id,team,name,pos,title,b){const p=P(id)||{},today=line(b,id),m=told.has(id)?null:p.memory;if(!today&&!p.line&&!m)return null;
    return{id,team,pos:p.pos||pos,name:p.name||name,mem:m,html:`<div class="bh" style="${ink(team)}">${pic(id,p.pos||pos,team)}<div><i>${esc(title)}</i><b>${esc(named(p,name))}</b><span>${esc(p.pos||pos)}${num(team,id)?" · "+num(team,id):""}${p.honor?" · "+esc(p.honor):""}${p.rep?" · "+esc(p.rep):""}</span></div></div>
      ${today?`<p><small>Today</small>${esc(today)}</p>`:""}${p.line?`<p><small>${show.stat_year===show.year?"Season":show.stat_year}</small>${esc(p.line)}</p>`:""}${memo(m)}`}}
  const nice=n=>{const w=String(n||"").split(/\s+/);return w.length>1?w.slice(1).join(" ")+" "+COMM.surname(w[0]):n};
  const present=(k,secs)=>{put(k.html,"",secs);faces();quiet=GAP;if(!k.id)return;face={...k};if(k.mem){told.add(k.id);COMM.say(`${last(k.name)}, ${k.mem.when}: ${k.mem.headline[0].toLowerCase()+k.mem.headline.slice(1)}. People still talk about it.`,4.5)}};
  /* ---------- Record Watch ---------- */
  const near=n=>{if(!cnt)return;const ok=n&&recOn;cnt.classList.toggle("on",!!ok);if(ok)cnt.innerHTML=`<b style="${ink(n.team)}">${esc(last(n.name))}</b><strong>${n.left.toLocaleString("en-US")}</strong><span>${esc(n.left===1?one(n.noun):n.noun)} to go<small>${esc(n.what)}</small></span>`};
  const one=s=>({"touchdown passes":"touchdown pass",catches:"catch"})[s]||s.replace(/s$/,"");
  function gold(h){seen.add("r"+h.id+h.text);const home=LIVE&&h.team===LIVE.home;
    put(`<div class="bt">${esc(h.title)}</div><div class="bg">${pic(h.id,h.pos,h.team)}<div><b>${esc(named(P(h.id)||{},h.name))}</b><strong>${esc(h.text)}</strong>${h.old?`<span>${esc(h.old.split(", ")[0]===h.name?"His own mark was":"The old mark:")} ${esc(h.old.split(", ")[0]===h.name?h.old.split(", ").slice(1).join(", "):h.old)}</span>`:""}</div></div>`,"wide gold"+(h.gold?"":" sm"),h.gold?8:5.5);
    faces();quiet=GAP;face={id:h.id,team:h.team,pos:h.pos,name:h.name};
    if(h.gold){RSND.play(home?"cheer":"groan");if(home)setTimeout(()=>RSND.play("cheer"),1500)}
    COMM.say(h.gold?`${h.name}! ${h.text}. ${home?"Listen to this place!":"You could hear a pin drop in here."}`:`${last(h.name)} gets there: ${h.text}.`,h.gold?6:4)}
  function records(p){const r=p.rec;if(!recOn||!r)return false;near(r.near);const h=(r.hit||[])[0];if(!h)return false;gold(h);return true}
  /* une action vient de finir : le serveur désigne le joueur à montrer (LiveMatch.star), avec ses chiffres à cet instant ; les longues séries se remarquent aussi */
  function note(p){if(p.replay)return;if(records(p))return;if(!on||!show)return;
    if(["run","pass","sack","scramble"].includes(p.type)&&p.down){if(!drive||drive.o!==p.offense)drive={o:p.offense,n:0,y:0};drive.n++;drive.y+=p.yards||0;if(drive.n===8&&!p.hl)ask(`d${p.id}`,1,()=>drive&&drive.o===p.offense?{html:`<div class="bh" style="${ink(p.offense)}"><div><i>This drive</i><b>${esc(p.offense)}</b></div></div><p>${drive.n} plays, ${drive.y} yards</p>`}:null)}else drive=null;
    const x=p.star,k=x&&(quiet<=0||p.hl==="td"||p.hl==="turnover")&&player(x.id,x.team,nice(x.name),x.pos,x.title,x.box);if(k)present(k,HOLD)}
  /* moments de la partie : cap des 100 yards, fin de match serrée, botte importante */
  function moments(l,c,b){const s=l.score,close=Math.abs(s[l.home]-s[l.away])<=8,q=c.quarter;
    for(const t in b.players)for(const[k,min,txt]of[["rushing",100,"100 yards on the ground"],["receiving",100,"100-yard day"],["passing",300,"300 yards through the air"]]){const x=((b.players[t]||{})[k]||[])[0];if(x&&x.yds>=min&&x.id)ask(`m${k}${x.id}`,3,b=>player(x.id,t,nice(x.name),x.pos,txt,b))}
    if(q>=4&&close&&(q>4||c.clock<=300)){const t=c.p.offense,x=((b.players[t]||{}).passing||[])[0];if(x)ask(`late${t}`,5,b=>player(x.id,t,nice(x.name),"QB","Game on the line",b))}
    if(c.kind==="fourth"&&(q===2||q>=4)&&100-c.p.yard<=42){const t=l.user,k=Object.entries(show.players).find(([id,p])=>p.team===t&&p.pos==="K");if(k&&s[t]-s[l.opponent]<=3)ask(`k${q}`,5,b=>player(k[0],t,k[1].name,"K",`From ${117-c.p.yard} yards`,b))}}
  function tick(dt,c,waiting,blocked){if(!el)return;if(left>0&&!sticky){left-=dt;if(left<=0)hide()}quiet=Math.max(0,quiet-dt);
    if(!on||!show||sticky||left>0||blocked||!c||!c.decide||!["offense","defense","fourth"].includes(c.kind)||c.el<.7||waiting)return;const b=box(waiting);if(!b)return;
    if(c.bc!==1){c.bc=1;moments(LIVE,c,b);for(const x of cand)x.age++;cand=cand.filter(x=>x.age<=3)}
    cand.sort((x,y)=>y.prio-x.prio);const top=cand[0];if(!top||quiet>0&&top.prio<4)return;cand.shift();const k=top.make(b);if(!k)return;seen.add(top.key);present(k,HOLD)}
  /* fin d'un quart : les deux équipes en chiffres */
  function quarter(q,waiting){const l=LIVE,b=on&&show&&box(waiting),t=b&&b.teams;if(!t)return false;const A=t[l.away],B=t[l.home],row=(n,f)=>f in A?`<tr><td>${A[f]}</td><th>${n}</th><td>${B[f]}</td></tr>`:"";
    put(`<div class="bv s"><div class="l" style="${ink(l.away)}"><b>${esc(l.away)}</b></div><i>After ${q}</i><div class="r" style="${ink(l.home)}"><b>${esc(l.home)}</b></div></div><table>${row("Yards","yards")}${row("First downs","first_downs")}${row("Third downs","third_down")}${row("Turnovers","turnovers")}</table>`,"",99,true);return true}
  /* homme du match : la meilleure ligne du vainqueur */
  function mvp(){const l=LIVE,b=l.box;if(!on||!show||!b)return;const w=l.score[l.home]===l.score[l.away]?null:l.score[l.home]>l.score[l.away]?l.home:l.away;if(!w)return;const S={},add=(x,v)=>{if(x.id){(S[x.id]=S[x.id]||{x,v:0}).v+=v}},r=b.players[w]||{};
    for(const x of r.passing||[])add(x,.045*x.yds+5*x.td-5*x.int-x.sacked);for(const x of r.rushing||[])add(x,.11*x.yds+6*x.td);for(const x of r.receiving||[])add(x,.11*x.yds+6*x.td);for(const x of r.defense||[])add(x,.7*x.tkl+4.5*x.sck+7*x.int);for(const x of r.kicking||[])add(x,3.2*x.fgm);
    const m=Object.values(S).sort((a,b)=>b.v-a.v)[0];if(!m)return;const k=player(m.x.id,w,nice(m.x.name),m.x.pos,"Player of the game",b);if(k){put(k.html,"mvp",99,true);faces();face={...k}}}
  /* MVP du Super Bowl : élu par le serveur (Game/super_bowl.py), annoncé pendant la cérémonie */
  function elected(){const m=LIVE&&LIVE.mvp;if(!on||!show||!m)return;const k=player(m.player_id,m.team,nice(m.name),m.position,"Super Bowl MVP",LIVE.box);if(k){put(k.html,"mvp",99,true);faces();face={...k}}}
  /* mi-temps : l'intronisé de l'année dans le Hall of Fame de la franchise */
  const honor=()=>{const h=on&&show&&show.honor;if(!h||!LIVE)return"";const t=LIVE.home;if(!seen.has("honor")){seen.add("honor");COMM.say(`Please welcome the newest member of the ${t} Hall of Fame, ${h.name}!`,6);RSND.play("cheer")}
    return`<div class="hh" style="${ink(t)}"><i>${esc(t)} Hall of Fame</i><b>${esc(h.name)}</b><span>${h.kind==="coach"?"Head coach":esc(h.position)} · ${esc(h.summary)}</span></div>`};
  return{family,actor,honor,nick:id=>on&&(P(id)||{}).nick||"",open,beats,beat,take,note,tick,quarter,mvp,elected,nice,hide,skipped(){drive=null;cand=[];hide();near(null);const d=recOn&&LIVE&&LIVE.records&&LIVE.records.done||[],h=d[d.length-1];if(h&&!seen.has("r"+h.id+h.text)){seen.add("r"+h.id+h.text);if(!LIVE.finished)setTimeout(()=>{if(el&&el.isConnected&&!sticky)gold(h)},5600)}},quietCounter(v){if(cnt)cnt.classList.toggle("off",!!v)},get face(){return face},get title(){return show?show.title:""},get on(){return on},
    set(v){on=v;try{localStorage.setItem("gd_bcast",v?"1":"0")}catch(e){}if(!v)hide();else if(LIVE&&!show&&el)api("/api/live_show").then(s=>{show=s&&s.teams?s:null}).catch(()=>{})},
    get rec(){return recOn},setRec(v){recOn=v;try{localStorage.setItem("gd_rec",v?"1":"0")}catch(e){}if(!v)near(null)},
    init(){try{on=localStorage.getItem("gd_bcast")!=="0";recOn=localStorage.getItem("gd_rec")!=="0"}catch(e){}}}})();
BCAST.init();
