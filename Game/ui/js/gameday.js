/* ---------- Game day : le match en 3D, en temps réel ----------
   Séparé du match 2D (action par action, match.js). Le serveur calcule chaque action et tient les horloges (FootballEngine/gameclock.py) ; ici on vit le temps :
   play clock de 40 ou 25 secondes, horloge de jeu qui tourne ou non, huddle, appel du jeu, mise en place, snap, action, puis on recommence.
   Deux états : « dead » (entre deux actions) et « play » (action rejouée par replay3d.js). Les panneaux d'appel sont ceux de match.js. */
const GD=(()=>{
const AUD_SECS=2.4;                                               // l'audible : le temps du geste du QB avant le snap
const HEADSET=15;                                        // casque coupé à :15 : ensuite le QB choisit seul (gameclock.HEADSET_CUT)
const RUN_TO=22,SNAP_AT=11,RUN_RATE=16;                   // horloge accélérée : après votre appel, elle descend vite jusqu'à :22 (il reste du temps pour changer), puis jusqu'à :11 pour le snap
const SET_TIME=3.9,SET_NH=3.2,HOLD=2,HUDDLE_LEFT=14;                         // secondes : du huddle à la ligne, sans huddle, puis avant le snap automatique
let el=null,view,panelEl,barEl,resEl,slowEl,halfEl,capEl,skipEl,pauseEl,raf=null,last=0,box=null;
const st={on:false};
const pref=(k,d)=>{try{const v=localStorage.getItem("gd_"+k);return v===null?d:v==="1"}catch(e){return d}},keep=(k,v)=>{try{localStorage.setItem("gd_"+k,v?"1":"0")}catch(e){}};
const kitOf=t=>(LIVE&&LIVE.kits&&LIVE.kits[t])||{fill:"#223",trim:"#fff",text:"#fff"};
const say=(text,team,secs)=>{const k=team?kitOf(team):{fill:"#0e1630",text:"#fff"};RHUD.announce(text,k.fill,k.text,secs)};
const SCRIM=["run","pass","sack","scramble","kneel","spike","field_goal","punt","penalty"];
/* actions montrées avec un changement de plan : coups d'envoi, conversions, et dégagements (vus du côté du retour) */
const cutTo=p=>p.down===0||!SCRIM.includes(p.type);
const ORD=["","1st","2nd","3rd","4th"];

/* ---------- choix du mode au lancement ---------- */
function choose(watch,sim){return new Promise(done=>{const d=document.createElement("div");d.className="gdchoose";d.setAttribute("role","dialog");d.setAttribute("aria-modal","true");
  d.innerHTML=`<div class="box"><h2 class="m0">How do you want to ${watch?"watch":"play"} this game?</h2><div class="gdcards">
    <button data-m="3d"><b>🏟 3D · Game day</b><span>${watch?"The stadium experience. Real game clock, huddles, replays, crowd and broadcast. Your AI coach calls the plays; you can skip to a drive, the half or the end.":"The full game experience. Real game clock, 40 or 25 seconds to call your play, huddles, timeouts, crowd. Once your play is called, the clocks run down fast. About an hour."}</span></button>
    <button data-m="2d"><b>⚡ 2D · Play by play</b><span>${watch?"No clock. You see each play from above and move on when you want. Much faster.":"No clock pressure. You call a play, you see it from above, you call the next one. Much faster."}</span></button>${sim?`
    <button data-m="sim"><b>⏩ Simulate</b><span>Your staff plays it. You get the result and the box score.</span></button>`:""}</div>
    <p class="row" style="justify-content:flex-end;margin:12px 0 0"><button class="btn" data-m="">Cancel</button></p></div>`;
  const end=m=>{document.removeEventListener("keydown",key,true);d.remove();done(m)},key=e=>{if(e.key==="Escape"){e.preventDefault();end("")}};document.addEventListener("keydown",key,true);
  d.onclick=e=>{const b=e.target.closest("[data-m]");if(b)end(b.dataset.m);else if(e.target===d)end("")};document.body.append(d);d.querySelector("[data-m='3d']").focus()})}

/* ---------- écran ---------- */
function open(l){
  if(st.on)return;Object.assign(st,{on:true,voted:false,mode:"dead",q:[],seen:0,ctx:null,busy:false,tail:0,skip:false,auto:pref("fast",true),wantTO:false,milk:false,quarter:l.quarter,units:{},over:false,err:0,paused:false,rp:null,last:null,called:null,res:null,tab:"team"});
  if(R2D.raf){cancelAnimationFrame(R2D.raf);R2D.raf=null}R2D.play=null;
  el=document.createElement("div");el.className="gd";el.innerHTML=`<div class="gdview"></div><div class="gdbar"></div><div class="gdpanel" aria-live="off"></div><div class="gdpause" role="dialog" aria-modal="true" aria-label="Game paused"></div>`;document.body.append(el);document.body.classList.add("gdon");
  [view,barEl,panelEl,pauseEl]=el.children;resEl=document.createElement("div");resEl.className="gdres";resEl.setAttribute("role","status");slowEl=document.createElement("div");slowEl.className="gdslow";slowEl.textContent="Replay";halfEl=document.createElement("div");halfEl.className="gdhalf";capEl=document.createElement("div");capEl.className="gdhalf gdcap";capEl.setAttribute("role","status");skipEl=document.createElement("div");skipEl.className="gdskip";view.append(resEl,slowEl,halfEl,capEl,skipEl);COMM.mount(view);st.shown=null;BCAST.open(view).then(()=>st.shown=true);R3D.reset&&R3D.ok&&R3D.reset();R3D.view(savedCam());R3D.weather(matchSky());if(skyText()!=="Clear")setTimeout(()=>toast(`Weather: ${skyText()}`),1500);R3D.setPeople(pref("crowd",true));RMOV.on=pref("moves",true);Object.assign(R3D,{home:l.home,away:l.away,kits:l.kits,neutral:!!l.neutral});
  RHUD.live={clock:fmtClock(l.clock),pc:null,to:l.timeouts};document.addEventListener("keydown",keys);take(l);if(l.pending&&!l.events.length||st.q.length&&st.q[0].id<=1)st.intro=[];last=performance.now();raf=requestAnimationFrame(loop);if(pref("keys",true)&&(Tut.off||Tut.done.gd_offense)){keep("keys",false);st.hint=()=>toast(matchMedia("(hover:hover)").matches?"Space: skip or snap · 1 to 6: call · R: replay · T: timeout · P: pause":"Tap a play to call it. Pause has the stats and the settings.")}}
function close(){if(!st.on)return;st.on=false;st.intro=null;cancelAnimationFrame(raf);document.removeEventListener("keydown",keys);RHUD.live=null;RHUD.hide();COMM.hush();if(GD.touring())tutEnd();if(R3D.ok)R3D.reset();el.remove();el=null;document.body.classList.remove("gdon");R2D.shownId=null}
function keys(e){if(Tut.cur)return;if(document.querySelector("#confirmBox[style*='flex']"))return;if(e.key==="Escape"&&skipEl.classList.contains("on")){skipMenu(false);return}if(e.key==="Escape"||/^p$/i.test(e.key)&&!/INPUT|TEXTAREA/.test(e.target.tagName)){e.preventDefault();pause();return}if(st.paused||/INPUT|SELECT|TEXTAREA/.test(e.target.tagName))return;if(/^r$/i.test(e.key))replay();else if(/^l$/i.test(e.key)&&!LIVE.spectate)lineup();else if(/^n$/i.test(e.key)&&!LIVE.spectate)notes();else if(/^f$/i.test(e.key)&&!LIVE.spectate)film();else if(/^s$/i.test(e.key))skipMenu();else if(/^c$/i.test(e.key)&&!st.rp)GD.camera();else if(e.code==="Space"){e.preventDefault();if(e.target.blur)e.target.blur();advance()}else if(e.key==="t"||e.key==="T")timeout();else if(/^[1-9]$/.test(e.key)&&st.ctx&&st.ctx.decide&&!st.busy)CS.key(+e.key)}

/* réponse du serveur : nouvelles actions à montrer, puis la décision suivante */
function take(l){const old=LIVE;LIVE=l;const n=st.q.length;for(const p of l.recent||[])if(p.id>st.seen){st.q.push(p);st.seen=p.id}
  if(old!==l)BCAST.take(old,l,st.q.length-n)
  if(l.units)st.units0=l.units;st.pend=l.pending;st.shownPend=null}
/* une seule requête à la fois ; une demande arrivée pendant ce temps est ignorée (le panneau reste affiché) */
async function post(payload){if(st.rp)return false;if(st.busy)return false;st.busy=true;try{const l=await api("/api/live_decide",{id:LIVE.pending?LIVE.pending.id:null,...payload});if(!st.on)return false;LS.play=LS.custom=null;LS.aud_kind=null;take(l);return true}catch(e){toast(e.message,true);if(/no longer current/.test(e.message)&&st.on)try{const l=await api("/api/live");if(st.on&&l.active){take(l);st.ctx=null}}catch(x){}return false}finally{st.busy=false;draw()}}

/* ---------- contexte d'un avant-snap ---------- */
const by=p=>p.trace&&p.trace.ball[0]?-(p.trace.ball[0][1]/p.trace.scale-160/6):0;
function units(off,def){const u=st.units,z=st.units0||{};return{O:(u[off]&&u[off].O)||(z[off]||{}).O||[],D:(u[def]&&u[def].D)||(z[def]||{}).D||[]}}
/* les 22 du prochain jeu dès qu'ils sont connus : les changements entrent avant ou pendant le huddle, pas après */
function upcoming(c){const n=c.go||st.pend&&(st.pend.kind==="presnap"||st.pend.kind==="set")&&st.pend.look,tr=n&&n.trace;
  if(!c.units||!tr||tr.scene==="kick"||tr.scene==="punt"||n.offense&&n.offense!==c.p.offense||!tr.players.some(x=>x.g==="Q"))return c.units;
  const g=t=>tr.players.filter(x=>x.t===t).map(x=>({i:x.i,g:x.g,l:x.l}));return{O:g("O"),D:g("D")}}
function learn(tr,p){if(!tr||tr.scene==="kick"||tr.scene==="punt"||p.down===0||!tr.players.some(x=>x.g==="Q"))return;const g=t=>tr.players.filter(x=>x.t===t).map(x=>({i:x.i,g:x.g,l:x.l}));(st.units[p.offense]=st.units[p.offense]||{}).O=g("O");(st.units[p.defense]=st.units[p.defense]||{}).D=g("D")}
/* k : horloges (pc, run, hold, clock, quarter), el : secondes déjà passées depuis la fin de l'action */
function context(p,k,el0){return{p,pc:k.pc,run:k.run,hold:k.hold||0,clock:k.clock,quarter:k.quarter,snap:null,el:el0,phase:"huddle",target:null,units:units(p.offense,p.defense),warned:false,beep:99,set:null,kind:""}}
const ctxPlay=(l,id)=>({id:"pre"+id,offense:l.offense,defense:l.offense===l.home?l.away:l.home,yard:l.yard_line,down:l.down,dist:l.distance,score:l.score,before:l.score,q:l.quarter,clock:l.clock});
/* temps de jeu restant à l'instant présent */
function gameClock(c){if(!c.run)return c.clock;let v=c.clock-Math.max(0,c.el-c.hold);if((c.quarter===2||c.quarter===4)&&c.clock>120&&v<=120){v=120;if(!c.warned){c.warned=true;say("TWO-MINUTE WARNING",null,3);RSND.play("whistle")}}return Math.max(0,v)}
const lead=c=>c.hurry?SET_NH:SET_TIME;

/* ---------- que se passe-t-il maintenant ? ---------- */
function next(){
  const tail=st.tail;st.tail=0;st.skip=false;
  BCAST.hide(true);
  if(st.intro){const l=LIVE,z={[l.home]:0,[l.away]:0},first=!st.intro.length&&!st.introOn;
    if(first&&!st.shown&&(st.introT=(st.introT||0)+1)<9){introShot(l,z,.35,"fly");return}                       // les faits de l'avant-match arrivent
    if(first){st.introOn=true;st.intro=BCAST.beats(l);RSND.play("cheer");if(!st.intro.length){st.intro=null;introShot(l,z,4.2,"coach",l.home);say(`${l.away} at ${l.home}`.toUpperCase(),l.home,3.8);return}}
    const b=st.intro.shift();if(b){introShot(l,z,b.secs,b.shot,b.coach,b.cast);BCAST.beat(b);return}
    st.intro=null;st.introOn=false}
  if(st.hint){st.hint();st.hint=null}
  if(st.q.length){const p=st.q[0],tm=p.tm||{b:p.clock,snap:p.clock,end:p.clock,run:false,used:0,pc:25};
    if(p.q!==st.quarter){period(p.q);return}
    if(p.type==="timeout"){st.q.shift();st.mode="dead";const c=st.ctx=context({...p,type:undefined},{pc:25,run:false,clock:tm.snap,quarter:p.q},0);c.wait=2.8;c.shot="coach";c.coach=p.result;c.kind="timeout";say(`TIMEOUT ${String(p.result).toUpperCase()}`,p.result);RSND.play("whistle");timeouts(p);return}
    if(!p.trace){st.q.shift();st.mode="dead";const c=st.ctx=context(p,{pc:25,run:false,clock:tm.snap,quarter:p.q},0);c.wait=2.6;c.kind="text";if(p.type==="penalty"&&p.foul){c.wait=2.2;say(`${p.foul.name.toUpperCase()}, ${Math.abs(p.yards||0)} YARDS`,p.yards>0?p.defense:p.offense,2.4)}else say(p.text.slice(0,60),p.offense);return}
    /* action que l'utilisateur n'a pas préparée : son avant-snap se déroule tout seul */
    st.q.shift();st.mode="dead";const scrim=SCRIM.includes(p.type),kicked=p.type==="punt"&&p.down===0,pp={...p,type:undefined,score:p.before||p.score,...(kicked?{offense:p.defense,defense:p.offense,down:4}:{})};   // punt : l'action est décrite côté receveurs, l'avant-snap se joue côté dégagement (p.yard est le sien)
    if(!scrim){st.ctx=null;return play(p,1.8)}
    const c=st.ctx=context(pp,{...tm,clock:tm.b,quarter:p.q},Math.min(tail,tm.used));c.go=p;c.snap=Math.max(c.el+.2,tm.used);c.ballX=kicked?-by(p):by(p);c.kind="auto";c.hurry=c.snap<13;st.skip=st.auto;return}
  if(st.pend){const l=LIVE,k=st.pend.clk,half=st.pend.kind.startsWith("halftime");if(half&&st.quarter===2){st.quarter=3;say("HALFTIME",null,3.2);RSND.play("whistle");COMM.half(l)}
    if(!half&&k&&k.quarter!==st.quarter){period(k.quarter);return}
    if(st.pend.kind==="watch"){post({action:"next"});idle(l);return}
    const same=st.ctx&&st.ctx.decide&&st.mode==="dead"&&st.ctx.p.yard===l.yard_line&&st.ctx.p.down===l.down;
    if(!same){st.mode="dead";const c=st.ctx=context(ctxPlay(l,st.pend.id),k||{pc:40,run:false,clock:l.clock,quarter:l.quarter},Math.min(tail,6));c.decide=true;c.ballX=k&&k.ball_y!=null?160/6-k.ball_y:0;c.t0=performance.now()}
    decide();return}
  if(LIVE.finished&&!st.over){st.over=true;st.mode="dead";const l=LIVE,w=l.score[l.home]===l.score[l.away]?null:l.score[l.home]>l.score[l.away]?l.home:l.away;idle(l);st.ctx.shot="coach";st.ctx.coach=w||l.home;if(!l.mvp)BCAST.mvp();if(scenesOn())finale(l,w);else if(l.mvp){st.voted=true;BCAST.elected()}say(w?`${w.toUpperCase()} WIN!`:"TIE GAME",w,6);RSND.play(w===l.home?"cheer":"groan");draw();return}
  if(!st.ctx)idle(LIVE)}
/* fin du match : la poignée de main, puis le joueur du match entouré des siens. Au Super Bowl : la remise du trophée, puis l'élection du MVP (LIVE.mvp, Game/super_bowl.py) */
function finale(l,w){const c=st.ctx,f=BCAST.face,star=f&&f.team===w?[BCAST.actor(f)]:null,m=l.mvp,best=m&&[{...BCAST.actor({id:m.player_id,pos:m.position,team:m.team,name:m.name}),label:BCAST.nice(m.name),line:m.line}];
  const vote=best?{shot:"mvp",cast:best,cue(){st.voted=true;BCAST.elected();draw();RSND.play("cheer")}}:null,cup=w&&l.game_id==="SB"&&{shot:"title",coach:w,cast:best||star||[{id:null,g:"Q",num:1,team:w,name:""}],shotFor:vote?9.5:0,then:vote,cue(){say(`${w.toUpperCase()}, SUPER BOWL CHAMPIONS!`,w,2.6);RSND.play("cheer")}};
  Object.assign(c,{shot:"shake",sceneKey:"shake"+(st.sceneN=(st.sceneN||0)+1),shotFor:5.6,then:cup||(star?{shot:"hero",cast:star,bare:1,pals:1}:{shot:"coach",coach:w||l.home})})}
const savedCam=()=>{try{const k=localStorage.getItem("gd_camera");return(R3D.VIEWS||[]).some(v=>v[0]===k)?k:"back"}catch(e){return"back"}};
/* météo du match (replay_weather.js) : tirée du lieu et de la date, ou imposée dans les réglages ; visuelle seulement */
const savedSky=()=>{try{const k=localStorage.getItem("gd_weather");return RWEATHER.KINDS.some(v=>v[0]===k)?k:"auto"}catch(e){return"auto"}};
const matchSky=()=>{const k=savedSky();return k!=="auto"?k:(LIVE.weather||{}).sky||"clear"};
/* les conditions réelles du match, celles qui comptent pour le jeu */
/* flèche du vent vue par l'attaque (vers le haut : dans le dos), même convention que Game/weather.py */
function windTag(){const w=LIVE.weather||{},c=st.ctx;let el=view.querySelector(".gdwind");
  if(!c||!c.p.offense||!(w.wind>=5)){el&&el.remove();return}
  if(!el){el=document.createElement("div");el.className="gdwind";el.style.cssText="position:absolute;right:10px;top:10px;z-index:3;display:flex;gap:6px;align-items:center;padding:5px 9px;border-radius:8px;background:rgba(10,14,20,.72);color:#fff;font:600 12px system-ui;pointer-events:none";el.innerHTML='<span style="font-size:18px;line-height:1;display:inline-block">↑</span><span></span>';view.append(el)}
  const q=c.quarter,a=(w.dir+((c.p.offense===LIVE.home)===(q!==2&&q!==4)?0:180))%360,k=Math.cos(a*Math.PI/180),key=a+"|"+w.wind;
  if(el.dataset.k===key)return;el.dataset.k=key;el.firstChild.style.transform=`rotate(${a}deg)`;el.lastChild.textContent=`${w.wind} mph · ${k>.7?"tailwind":k<-.7?"headwind":"crosswind"}`}
const skyText=()=>{const w=LIVE.weather||{};return w.dome?"Indoors":[(RWEATHER.KINDS.find(v=>v[0]===w.sky)||["","Clear"])[1],w.wind>=10?`wind ${w.wind} mph`:"",w.cold?"freezing":""].filter(Boolean).join(" · ")};
function setSky(k){try{localStorage.setItem("gd_weather",k)}catch(e){}R3D.weather(matchSky());drawPause()}
/* un plan de l'avant-match : la caméra survole le stade ou cadre un coach */
function introShot(l,z,secs,shot,coach,cast){idle(l);const c=st.ctx;c.p={...c.p,id:"intro",down:0,dist:0,yard:50,q:1,score:z,before:z};c.clock=900;c.quarter=1;c.wait=secs;c.kind="intro";c.shot=shot;c.coach=coach;c.cast=cast;c.sceneKey=shot+(st.sceneN=(st.sceneN||0)+1)}
function idle(l){st.mode="dead";const c=st.ctx=context(ctxPlay(l,"idle"+st.seen),{pc:40,run:false,clock:l.clock,quarter:l.quarter},0);c.kind="idle";c.noclock=true}
function period(q){const from=st.quarter;st.quarter=q;const l=LIVE,p=st.ctx?st.ctx.p:ctxPlay(l,"q");st.mode="dead";const c=st.ctx=context({...p,id:"q"+q,q:from},{pc:25,run:false,clock:0,quarter:from},0);c.wait=3.4;c.kind="period";c.noclock=true;c.shot="coach";c.coach=q%2?l.home:l.away;if(from===2){c.shot="show";c.wait=12;c.p.down=c.p.dist=0;COMM.half(l)}else if(from<4&&BCAST.quarter(ORD[from],st.q.length)){c.shot="fly";c.wait=7;const f=from===3&&scenesOn()&&BCAST.family();if(f){c.shot="family";c.cast=f.cast;c.sceneKey="family"+(st.sceneN=(st.sceneN||0)+1);c.wait=4;f.say()}}
  say(from===2?"HALFTIME":from>=4?"OVERTIME":`END OF THE ${ORD[from]} QUARTER`.toUpperCase(),null,3.2);RSND.play("whistle")}
function timeouts(p){const f=(p.text.match(/\((\d)/)||[])[1];if(f!=null&&RHUD.live)RHUD.live.to={...RHUD.live.to,[p.result]:+f}}

/* la décision en cours : quelle prise d'horloge, quel cadrage */
function decide(){const c=st.ctx,k=st.pend.kind,clk=st.pend.clk;c.kind=k;c.decide=true;c.hold=clk?clk.hold||0:0;
  if(k==="offense"){c.snap=null;c.hurry=c.hurry||LS.nh===true||st.pend.clock_mode==="hurry"}
  else if(k==="defense"){c.snap=clk?clk.snap_in:30;c.hurry=c.snap<13}
  else if(k==="presnap"){if(!(c.huddle>0))c.target=st.pend.look;c.look=true;c.cut=c.pc-c.el<=HEADSET}
  else if(k==="fourth"){c.snap=null}
  else if(k==="punt_call"){c.snap=st.pend.side==="punt"||!clk?null:Math.max(clk.snap_in,c.el+7)}
  else if(k==="set"){const p=st.pend,mine=clk&&clk.user_offense;c.look=false;c.kick=p.what!=="defense";c.snap=mine?Math.min(c.pc-.6,c.el+lead(c)+1):Math.max(c.el+.2,clk?clk.snap_in:c.el+5);
    if(p.look&&c.snap-c.el<=lead(c)+.4){c.phase="line";c.target=p.look;c.eta=Math.max(1.6,c.snap-c.el-.6)}else{c.phase="huddle";c.target=null}
    c.sent=false;c.noclock=false;c.shot=null;st.skip=st.auto;draw();return ask4()}
  else{c.noclock=true;c.shot=k.startsWith("halftime")?"show":"coach";c.coach=LIVE.user;if(c.shot==="show"&&c.p.down)c.p={...c.p,down:0,dist:0}}
  if(k==="offense"||k==="defense"||k==="fourth"||k==="presnap"||k==="punt_call"){c.noclock=false;c.shot=null}
  if(k==="timeout"&&st.wantTO){st.wantTO=false;post({action:"call",choice:true}).then(y=>{if(y){st.ctx=null;next()}});return}
  draw();ask4()}
/* temps mort demandé pendant une action : il part dès que le ballon est mort, sauf si l'horloge est déjà arrêtée */
function ask4(){const c=st.ctx;if(!st.wantTO)return;st.wantTO=false;if(c&&c.run)setTimeout(()=>timeout(),0);else toast("The clock is already stopped: you keep your timeout.");bar()}

/* ---------- actions de l'utilisateur ---------- */
const elapsed=c=>Math.round(Math.min(c.pc,c.el)*10)/10;
async function send(payload){const c=st.ctx,k=st.pend&&st.pend.kind;if(!st.pend||st.busy)return;
  if(payload.action==="auto_rest"){if(st.rp)endReplay();st.q=[];await post(payload);st.q=[];st.ctx=null;st.over=false;st.quarter=LIVE.quarter;return next()}
  if(!c||!c.decide)return;                                       // l'écran montre encore une action précédente
  if(k==="set")return;
  if(k==="offense"&&payload.special){st.late=0;c.fast=false;if(await post({...payload,elapsed:elapsed(c)}))after(c,false);return}
  if(k==="offense"&&!payload.spike)c.fast=st.auto&&fastOk(c,payload);
  if(k==="offense"){st.late=0;c.hurry=!!(payload.call&&payload.call.no_huddle)||!!payload.spike;const spike=payload.spike;if(await post({...payload,elapsed:spike?Math.min(c.pc,c.el+4):elapsed(c)}))after(c,true);return}
  if(k==="presnap"){if(!payload.keep&&c.cut){toast("The headset is off: your quarterback has the call.");return}if(payload.keep){if(!c.cut)c.adjust=payload.adjust;c.rush=true;c.now=true;c.held=false;draw();return}c.held=false;c.set=null;if(await post({...payload,elapsed:Math.min(c.pc,elapsed(c)+1.2)})){c.el+=1.2;after(c,true)}return}
  if(k==="defense"){st.called=payload.call?["Your call",CS.calledD(payload.call)]:["Your coordinator's call","you will see it after the play"];if(await post(payload))after(c,false);return}
  if(k==="fourth"){const go=payload.choice==="go"||payload.action==="auto";if(await post({...payload,elapsed:go?elapsed(c):Math.min(c.pc,c.el+lead(c)+1)}))after(c,false);return}
  if(k==="punt_call"){if(await post({...payload,elapsed:elapsed(c)}))after(c,false);return}
  if(await post(payload)){st.ctx=null;next()}}
/* L'horloge accélérée ne vous vole jamais du temps utile : pas en fin de mi-temps, ni sans huddle, ni quand vous êtes mené en fin de match */
function fastOk(c,payload){const p=st.pend,l=LIVE,q=c.quarter,gc=gameClock(c),behind=l.score[l.user]<l.score[l.opponent];
  if(!c.run||c.hurry||payload.call&&payload.call.no_huddle||p.clock_mode==="hurry")return false;
  return!(gc<=40||q===2&&gc<=150||q>=4&&(gc<=150||behind&&gc<=420))}
/* huddle après l'appel : l'attaque se regroupe (au moins 4,5 s depuis la fin de l'action précédente, 1,6 s après l'appel), puis va à la ligne. Ni sans huddle, ni quand le chrono presse. */
function huddle(c){if(c.hurry||c.pc-c.el<=HUDDLE_LEFT)return false;c.huddle=Math.max(1.6,4.5-c.el);c.phase="huddle";c.target=null;return true}
function breakHuddle(c){const t=c.go||st.pend&&st.pend.look;c.huddle=0;if(!t)return;c.phase="line";c.target=t;
  c.eta=c.kind==="presnap"?Math.min(lead(c),Math.max(1.2,c.pc-c.el-1)):Math.max(1,c.snap-c.el-.8);RSND.play("clap")}
/* suite d'une réponse : soit une nouvelle décision du même avant-snap, soit l'action est connue et on se met en place */
function after(c,mine){
  if(st.q.length&&st.q[0].trace&&SCRIM.includes(st.q[0].type)&&st.q[0].q===st.quarter){const p=st.q.shift(),was=c.kind;c.decide=false;c.go=p;c.look=false;c.kind="ready";
    if(mine&&(was==="presnap"&&(c.setAt!=null||c.pc-c.el<1.2)||was==="set")&&!cutTo(p)){if(!p.aud||st.auto)return play(p);c.phase="line";c.target=p;c.snap=c.el;c.eta=1.6;draw();return}
    c.snap=Math.max(c.el,p.tm?p.tm.used:0);if(cutTo(p)||c.snap-c.el>lead(c)+.4){c.phase="huddle";c.target=null}else{c.phase="line";c.target=p;c.eta=Math.max(1.6,c.snap-c.el-.6)}
    if(mine&&was!=="presnap"&&was!=="set"&&!cutTo(p)&&!st.auto&&c.snap-c.el>2)huddle(c);
    st.skip=st.auto;draw();return}
  const nq=st.pend&&st.pend.clk&&st.pend.clk.quarter!==st.quarter;                            // le quart s'est terminé avant le snap : nouvel avant-snap, nouvel appel
  if(!nq&&!st.q.length&&st.pend&&["offense","presnap","fourth","punt_call","set"].includes(st.pend.kind)){const called=c.kind==="offense";
    if(st.pend.kind==="presnap"){c.setAt=null;c.setFor=0;if(!(called&&huddle(c))){c.phase="line";c.eta=Math.min(lead(c),Math.max(1.2,c.pc-c.el-1));RSND.play("clap")}}decide();
    if(called&&c.kind==="set"&&LIVE.offense===LIVE.user&&huddle(c))c.snap=Math.min(c.pc-.6,c.snap+c.huddle);return}
  st.ctx=null;next()}
/* les appels sont faits et rien ne les a annulés : le ballon part */
const commit=async c=>{if(st.busy||c.sent)return;c.sent=true;if(await post({action:"call",keep:true,elapsed:elapsed(c)}))after(c,!c.kick);else c.sent=false};
const snapNow=async c=>{if(st.busy||c.sent)return;c.sent=true;const e=elapsed(c);if(await post({action:"call",keep:true,...(typeof c.adjust==="boolean"?{adjust:c.adjust}:{}),elapsed:e}))after(c,true);else c.sent=false};
const TO_KINDS=["offense","defense","fourth","punt_call","presnap","set"],hasTO=()=>!LIVE.spectate&&!st.over&&!st.rp&&LIVE.timeouts[LIVE.user]>0;
async function timeout(){const c=st.ctx,k=st.pend&&st.pend.kind;if(!hasTO())return;
  if(!c||!c.decide||st.busy||st.mode!=="dead"||!TO_KINDS.includes(k)){if(st.mode==="play"||c&&(c.go||c.wait)||st.busy){st.wantTO=!st.wantTO;bar()}return}
  const again=k==="presnap"||k==="set";if(again){c.sent=true;c.held=false;LS.aud_kind=null}
  if(await post({action:"timeout",elapsed:elapsed(c)})){const n=st.pend&&st.pend.clk;if(!n){st.ctx=null;return next()}Object.assign(c,{pc:n.pc,run:false,clock:n.clock,el:0,hold:0,beep:99,snap:st.pend.kind==="defense"?n.snap_in:null,shot:"coach",coach:LIVE.user,shotFor:3,sent:false});RHUD.live.to=LIVE.timeouts;say(`TIMEOUT ${LIVE.user.toUpperCase()}`,LIVE.user);RSND.play("whistle");st.called=null;st.skip=false;
    if(again){Object.assign(c,{huddle:0,phase:"huddle",target:null,eta:null,look:false,cut:false,now:false,rush:false,setAt:null,setFor:0,fast:false,hurry:false,told:true,kick:false});if(!st.pend||!TO_KINDS.includes(st.pend.kind)||st.pend.clk&&st.pend.clk.quarter!==st.quarter){st.ctx=null;return next()}
      decide();Object.assign(c,{shot:"coach",coach:LIVE.user,shotFor:3})}draw()}else if(again)c.sent=false}
/* ---------- « Skip to » ---------- : le staff joue jusqu'au moment choisi, puis on résume ce qui s'est passé */
function skipMenu(v){const on=v===undefined?!skipEl.classList.contains("on"):v;skipEl.classList.toggle("on",on);if(!on)return;
  skipEl.innerHTML=`<b>Skip to</b>${(LIVE.skips||[]).map(s=>`<button data-k="${s.id}" onclick="GD.skipTo('${s.id}')">${esc(s.label)}</button>`).join("")}`;const b=skipEl.querySelector("button");if(b)b.focus()}
async function skipTo(to){skipMenu(false);if(st.busy||st.over||!st.pend)return;if(to==="end"&&!await uiConfirm("Let the AI staff play out the rest of the game?"))return;
  const was={...LIVE.score},seen=Math.max(0,...(LIVE.events||[]).map(e=>e.id||0));if(st.rp)endReplay()
  st.busy=true;draw();let l;try{l=await api("/api/live_decide",{action:"skip_to",to,...(st.pend.clk?{elapsed:null}:{})})}catch(e){toast(e.message,true);st.busy=false;draw();return}
  st.busy=false;if(!st.on)return;LS.play=LS.custom=null;take(l);st.q=[];st.last=st.res=st.called=null;st.over=false;st.skip=false;COMM.skipped();BCAST.skipped();const half=l.pending&&l.pending.kind.startsWith("halftime");st.quarter=half?2:l.quarter;st.mode="dead";st.ctx=null;RHUD.live.to=l.timeouts;
  recap(l,was,seen);next();draw()}
function recap(l,was,seen){const big=(l.events||[]).filter(e=>(e.id||0)>seen&&(e.touchdown||e.turnover||e.points>1&&e.type!=="two_point")).slice(0,6).reverse(),d=n=>l.score[n]-was[n];if(l.finished)return;
  capEl.innerHTML=`<div class="hs"><b style="background:${kitOf(l.away).fill};color:${kitOf(l.away).text}">${esc(l.away)}</b><strong>${l.score[l.away]}</strong><i>${d(l.away)||d(l.home)?"Since you left":"No score"}</i><strong>${l.score[l.home]}</strong><b style="background:${kitOf(l.home).fill};color:${kitOf(l.home).text}">${esc(l.home)}</b></div>${big.length?`<ul>${big.map(e=>`<li>${esc(e.text)}</li>`).join("")}</ul>`:""}`;
  capEl.classList.add("on");clearTimeout(st.capT);st.capT=setTimeout(()=>capEl.classList.remove("on"),5000+big.length*1400)}
/* espace : snap si l'équipe est en place, sinon on passe l'attente */
function advance(){const c=st.ctx;if(st.rp){st.skip=true;return}if(st.mode==="play"){st.skip=true;return}if(!c)return;if(c.kind==="intro"){c.wait=Math.min(c.wait,.01);return}if(c.huddle>0){c.huddle=.001}else if(c.kind==="presnap"){c.now=true;draw()}else if(c.go||c.wait||c.kind==="ready"||c.kind==="set"){st.skip=true}}

/* ---------- boucle ---------- */
function play(p,before=0){BCAST.hide();st.mode="play";st.play=p;st.res=st.called=null;st.t=-Math.max(before,R3D.pre(p));st.skip=false;learn(p.trace,p);const e=R3D.endOf(p);st.dur=e;draw()}
function loop(ts){if(!st.on)return;raf=requestAnimationFrame(loop);const dt=Math.min(.1,(ts-last)/1000);last=ts;
  try{tourTick();if(view.clientWidth)step(dt)}catch(e){console.error(e);st.err=(st.err||0)+1;if(st.err>30){close();toast("The 3D view stopped: the game goes on in 2D.",true);renderLive()}}}
function step(dt){if(skipEl.classList.contains("on")&&(st.busy||st.over))skipMenu(false);COMM.frame(st.paused);if(st.paused)return;const c0=st.ctx,p0=st.mode==="play"?st.play:c0&&c0.p;R3D.loud=p0&&p0.defense===LIVE.home&&p0.down>=3?.19:0;if(c0)c0.loud=R3D.loud;                  // le public pousse sa défense sur 3e et 4e essai
  if(st.rp)return stepReplay(dt);if(st.mode==="play")stepPlay(dt);else{if(!st.ctx)next();if(st.mode==="play")stepPlay(dt);else stepDead(dt)}}
function stepPlay(dt){const p=st.play,tm=p.tm||{snap:p.clock,end:p.clock},was=st.t,k=st.skip&&st.t>st.dur?4:1;st.t+=dt*k;
  const T=Math.max(.5,R3D.endOf(p)),f=Math.max(0,Math.min(1,st.t/T)),gc=tm.snap-(tm.snap-tm.end)*f;hud(gc,null);if(!st.res)st.msg=null;board(p,!!st.res);
  const bump=e=>was<e&&st.t>=e;R3D.draw(view,p,kitOf(p.offense),kitOf(p.defense),st.t,dt*k,bump);COMM.during(p,bump);
  const big=p.hl==="td"||p.type==="field_goal"||p.type==="extra_point"||p.hl==="turnover",tail=p.hl==="td"?5:p.hl==="turnover"||p.hl==="sack"||p.spec?3.2:big?2.6:p.trace.scene?1.7:1.6;
  if(!st.res&&st.t>T+.35){result(p);COMM.after(p);BCAST.note(p);const c=RHUD.call(p);if(c&&!/FIRST DOWN|TOUCHBACK|FAIR|FLAG|YARDS/.test(c[0])||(p.hl==='big'||p.spec)&&c)st.msg=c}
  if(st.t>T+tail){st.mode="dead";st.tail=tail;st.ctx=null;if(p.trace&&!p.trace.scene)st.last=p;const w=RDIR.worth(p);st.since=(st.since||0)+1;if((w>1||w&&pref("angles",true)&&st.since>=10)&&!st.skip&&pref("replays",true)){st.since=0;startReplay(p,()=>aside(p)||next())}else if(st.skip||!aside(p))next()}}
/* ---------- petites scènes ---------- (replay_scenes.js) : après un gros moment, le banc de celui qui jubile ou de celui qui encaisse ; parfois la famille du héros. Coupé dans Controls */
const scenesOn=()=>pref("scenes",true)&&typeof RSCENE!=="undefined";
function scene(p,shot,secs,more){const tm=p.tm||{end:p.clock};st.mode="dead";const c=st.ctx=context({...p,type:undefined,id:"s"+p.id,down:0,dist:0,trace:null},{pc:25,run:false,clock:tm.end,quarter:p.q},0);Object.assign(c,{units:null,wait:secs,noclock:true,kind:"scene",shot,sceneKey:shot+(st.sceneN=(st.sceneN||0)+1)},more);draw();return true}
/* un blessé : une carte dit qui, où (silhouette) et à quel point ; puis une scène sobre (replay_scenes.js) */
const HURT_GROUP={QB:"Q",RB:"R",FB:"R",WR:"W",TE:"T",OL:"O",DL:"D",LB:"L",CB:"C",S:"S"};
const HURT_PART={head:"Head",torso:"Torso",arms:"Arm",legs:"Leg",knees:"Knee"},HURT_SECS=[4.8,4.8,5.6,6.5];      // sonné et blessure légère se ressemblent : on ne sait pas encore
const ZONES={head:'<circle cx="30" cy="12" r="10"/>',torso:'<rect x="19" y="25" width="22" height="33" rx="6"/>',arms:'<rect x="8" y="26" width="8" height="36" rx="4"/>',legs:'<rect x="19" y="61" width="9" height="24" rx="4"/><rect x="32" y="61" width="9" height="24" rx="4"/>',knees:'<circle cx="23.5" cy="88" r="6"/><circle cx="36.5" cy="88" r="6"/>'};
function hurtCard(list){let el=view.querySelector(".gdhurt");if(!el){el=document.createElement("div");el.className="gdhurt";el.setAttribute("role","status");el.style.cssText="position:absolute;left:10px;top:52px;z-index:4;display:flex;flex-direction:column;gap:8px;padding:10px 14px;border-radius:10px;background:rgba(10,14,20,.86);color:#fff;font:13px system-ui;pointer-events:none";view.append(el)}
  const body='<g fill="#56606f"><circle cx="30" cy="12" r="10"/><rect x="19" y="25" width="22" height="33" rx="6"/><rect x="8" y="26" width="8" height="36" rx="4"/><rect x="44" y="26" width="8" height="36" rx="4"/><rect x="19" y="61" width="9" height="51" rx="4"/><rect x="32" y="61" width="9" height="51" rx="4"/></g>';
  el.innerHTML=list.slice(0,3).map(x=>`<div style="display:flex;gap:12px;align-items:center"><svg viewBox="0 0 60 114" width="34" height="64" aria-hidden="true">${body}<g fill="#ff3b3b">${ZONES[x.part]||""}</g></svg><div><b style="display:block;font-size:14px">${esc(x.name)}</b><span>${esc(x.position||"")} · ${esc(x.team)}</span><span style="display:block;color:#ff8a8a;font-weight:600">${HURT_PART[x.part]||"Injury"} · ${x.level>=2?"Ruled out":"Being evaluated"}</span></div></div>`).join("");
  clearTimeout(st.hurtT);st.hurtT=setTimeout(()=>el.remove(),7000)}
/* vos blessés « questionable » : renvoyer sur le terrain ou déclarer out */
function hurtPanel(){const list=st.over?[]:(LIVE.injured||[]).filter(x=>x.status!=="out");let el=view.querySelector(".gdmed");
  if(!list.length){el&&el.remove();return}
  if(!el){el=document.createElement("div");el.className="gdmed";el.style.cssText="position:absolute;left:10px;top:136px;z-index:4;display:flex;flex-direction:column;gap:6px;font:12px system-ui;color:#fff";view.append(el)}
  const key=list.map(x=>x.id+x.status).join();if(el.dataset.k===key)return;el.dataset.k=key;
  el.innerHTML=list.map(x=>`<div style="display:flex;gap:8px;align-items:center;padding:6px 10px;border-radius:8px;background:rgba(10,14,20,.82)"><span><b>${esc(x.name)}</b> · ${HURT_PART[x.part]||"Injury"} · ${x.status==="evaluating"?"being evaluated":x.status==="back"?"back on the field":"questionable"}</span>${x.status==="evaluating"?"":`${x.status==="questionable"?`<button class="btn primary" data-p="${esc(x.id)}" data-c="back">Send him back</button>`:""}<button class="btn" data-p="${esc(x.id)}" data-c="out">Rule him out</button>`}</div>`).join("");
  el.querySelectorAll("button").forEach(b=>b.onclick=()=>injuryCall(b.dataset.p,b.dataset.c))}
async function injuryCall(id,choice){if(st.busy||!st.pend){toast("Wait for the next break.");return}
  st.busy=true;try{const l=await api("/api/live_decide",{action:"injury",player_id:id,choice});LIVE.injured=l.injured;toast(choice==="back"?"He goes back in.":"Ruled out for the game.")}catch(e){toast(e.message,true)}st.busy=false;hurtPanel()}
function hurtScene(p){const h=[...p.hurt].sort((a,b)=>(b.level||0)-(a.level||0))[0];hurtCard(p.hurt);if(!scenesOn()||st.skip)return false;
  return scene(p,"injury",HURT_SECS[h.level]||4.8,{cast:[{id:h.id,team:h.team,part:h.part,level:Math.max(1,h.level===undefined?1:h.level),g:HURT_GROUP[h.position]||"R",num:(kitOf(h.team).num||{})[h.id]||0}]})}
function aside(p){if(p.hurt&&!p.replay&&hurtScene(p))return true;if(!scenesOn()||st.skip||p.replay)return false;const td=p.hl==="td",big=td||p.hl==="turnover"||p.type==="field_goal"&&p.q>=4&&p.clock<=300||p.down===4&&!p.first&&["run","pass","sack"].includes(p.type);if(!big)return false;
  const hero=p.star&&p.star.id,f=(td||p.hl==="turnover")&&hero?BCAST.family(hero):null;if(f){scene(p,"family",3.2,{cast:f.cast});f.say();return true}
  if(p.id-(st.aside||-99)<5)return false;st.aside=p.id;const good=p.type==="field_goal"?p.result==="good":td&&!p.six,up=good?p.offense:p.defense,dn=good?p.defense:p.offense,joy=p.id%5<3;return scene(p,"react",2.5,{coach:joy?up:dn,joy:joy?1:0,n:p.id%7})}
/* ---------- ralenti ---------- : l'action rejouée d'un autre angle, horloges arrêtées ; espace pour passer */
function startReplay(p,done){BCAST.hide();st.rp={p:{...p,id:p.id+"r",replay:true,before:p.score},t:null,cam:R3D.cam,done};if(!pref("angles",true)||p.trace.scene==="foul")R3D.view(R3D.cam==="tv"?"ground":"tv");R3D.foul=!!(p.trace&&p.trace.scene==="foul");slowEl.classList.add("on");resEl.classList.remove("on");st.skip=false;draw()}
function replay(){if(st.rp){st.skip=true;return}const c=st.ctx;if(!st.last||st.mode!=="dead"||!c||!c.decide||st.busy||!["offense","defense","fourth","punt_call"].includes(c.kind))return;startReplay(st.last,()=>{c.t0=0;draw()})}
/* un plan après l'autre (replay_director.js) ; une faute, ou le réglage coupé, garde l'ancien ralenti d'un seul angle */
function cut(r,k){r.k=k;const s=r.shots[k];r.t=s.a;R3D.shot=s;R3D.restart()}
function endReplay(){const r=st.rp;st.rp=null;st.skip=false;R3D.shot=null;R3D.foul=false;slowEl.classList.remove("on");R3D.view(r.cam);return r}
function stepReplay(dt){const r=st.rp,p=r.p;if(r.t===null&&!R3D.foul&&pref("angles",true)){const was=R3D.blind;R3D.blind=true;R3D.draw(view,p,kitOf(p.offense),kitOf(p.defense),0,0,()=>false);R3D.blind=was;const q=R3D.stats().Q;r.shots=q?RDIR.plan(q,p):[];if(r.shots.length)cut(r,0)}
  if(r.shots&&r.shots.length){const s=r.shots[r.k];r.t+=dt*RDIR.speed(s,r.t);if(st.skip||r.t>s.b){if(!st.skip&&r.k+1<r.shots.length)cut(r,r.k+1);else{endReplay();r.done();showRes();return}}
    R3D.draw(view,p,kitOf(p.offense),kitOf(p.defense),r.t,dt*RDIR.speed(r.shots[r.k],r.t),()=>false);return}
  if(r.t===null){R3D.draw(view,p,kitOf(p.offense),kitOf(p.defense),0,0,()=>false);r.end=R3D.endOf(p);r.t=Math.max(-.3,r.end-6.5);const f=R3D.foul&&R3D.stats().Q.fl;if(f){r.end=f.t+.7;r.t=Math.max(0,f.t-1.1)}}
  const n=r.end-r.t;r.t+=dt*(n<1.3&&n>-.25?.38:.8);R3D.draw(view,p,kitOf(p.offense),kitOf(p.defense),r.t,dt,()=>false);
  if(r.t>r.end+(p.hl==="td"?2.4:1)||st.skip){endReplay();r.done();showRes()}}
/* ---------- résultat de l'action : gain, qui, contre quoi, et la situation qui suit ---------- */
function result(p){const l=LIVE,n=st.q[0],own=["run","pass","scramble","sack"].includes(p.type),y=p.yards||0,to=n?{offense:n.offense,defense:n.defense,yard:n.yard,down:n.down,dist:n.dist,type:n.type}:l.finished?null:{...ctxPlay(l,"r"),type:""};
  const tk=own&&p.type!=="sack"&&p.hl!=="td"&&p.tk&&p.trace&&p.trace.players.find(x=>x.i===p.tk),kit=kitOf(p.offense),then=!to||p.hl==="td"?"":to.type==="extra_point"?"Extra point":to.type==="two_point"?"Two-point try":to.type==="kickoff"||!to.down?"Kickoff":`${ORD[to.down]} & ${to.dist>=100-to.yard?"goal":to.dist}<small>${esc(to.offense!==p.offense?to.offense+" ball, ":"")}${RHUD.spot(to)}</small>`;
  st.res=`<b style="background:${kit.fill};color:${kit.text}">${own?p.result==="incomplete"?"0":y>0?"+"+y:y:({kickoff:"KO",punt:y||"",field_goal:p.result==="good"?"+3":"✕",extra_point:p.result==="good"?"+1":"✕",two_point:p.result==="good"?"+2":"✕",penalty:"⚑"})[p.type]??""}</b><div>${esc(p.text)}${tk?` <span>Tackle: ${esc(tk.n.split(/\s+/).filter(w=>w.length>1&&w===w.toUpperCase()).join(" ")||tk.n)}.</span>`:""}${p.detail&&(own||p.type==="punt")?`<small>${esc(p.detail)}</small>`:""}</div>${then?`<span>${then}</span>`:""}`;showRes()}
function showRes(){if(!resEl)return;const c=st.ctx,chip=st.mode==="dead"&&c&&c.go&&st.called&&c.go.defense===LIVE.user;
  if(chip)resEl.innerHTML=`<div><small style="margin:0">${esc(st.called[0])}</small>${esc(st.called[1])}</div>`;else if(st.res)resEl.innerHTML=st.res;
  resEl.classList.toggle("called",!!chip);resEl.classList.toggle("on",!st.rp&&!st.over&&!!(chip||st.res&&(st.mode==="play"||c&&(c.decide?["offense","defense","fourth","punt_call"].includes(c.kind):!c.go&&!c.wait))))}
/* ---------- pause ---------- : tout s'arrête, on lit les statistiques ou le fil du match */
function pause(v){if(!st.on||st.over||tourId)return;st.paused=v===undefined?!st.paused:v;if(st.paused){RSND.live(0);COMM.hush()}last=performance.now();drawPause()}
/* le serveur a de l'avance sur l'écran : la première action pas encore montrée (null : tout est vu), pour que la pause ne dévoile rien */
const unseen=()=>{const c=st.ctx;return st.mode==="play"&&st.play?st.play:c&&c.go&&c.go!==st.play?c.go:st.q[0]||null};
function drawPause(){tipId=null;clearTimeout(tipTimer);$("#tip").style.display="none";pauseEl.classList.toggle("on",!!st.paused);if(!st.paused){pauseEl.innerHTML="";return}const l=LIVE,t=st.tab,u=unseen(),score=u&&u.before||l.score,events=u?l.events.filter(e=>e.id<u.id):l.events,later=`<p class="muted">The stats catch up once the plays on screen are over.</p>`,tabs=[["lineup","Lineup"],["notes","My notebook"],["film","Film room"],["scoring","Scoring summary"],["team","Team stats"],["players","Player stats"],["log","Play by play"],["keys","Controls"]];
  const box=t==="film"?`<div id="gdfr" class="my10"></div>`:t==="notes"?`<div id="gdnb" class="my10"></div>`:t==="lineup"?`<div id="gdlu" class="my10"><p class="muted">Loading…</p></div>`:t==="scoring"?scoringTable(l.scoring,l.away,l.home,u&&u.id):t==="team"?(u?later:teamStatsTable(l)):t==="players"?(u?later:playerStatsTables(l)):t==="log"?`<div class="log">${events.map(e=>`<div><span class="muted fs12">${esc(e.headline)}</span><br><b>${esc(e.text)}</b>${e.detail?`<br><span class="muted fs12">${esc(e.detail)}</span>`:""}</div>`).join("")||`<p class="muted">Nothing yet.</p>`}</div>`
    :`<div class="keys">${[["Space","Snap the ball, or skip the wait"],["1 to 6","Call one of the plays with a diagram"],["R","Replay the last play"],["T","Timeout"],["L","Lineup, substitutions, special teams"],["N","My notebook"],["F","Film room: every snap of tonight and of their season"],["S","Skip to the end of the drive, the quarter..."],["P or Esc","Pause"],["C","Change camera: field, defense, TV, end zone, press box"],["Drag, wheel","Turn the camera, zoom"]].map(([k,d])=>`<div><kbd>${k}</kbd>${d}</div>`).join("")}</div>
      <p><label><input type="checkbox" ${st.auto?"checked":""} onchange="GD.autoSkip()"> Fast clock: once your play is called, the clocks run down while your team lines up (never in a two-minute drill)</label></p>
      <p><label><input type="checkbox" ${pref("replays",true)?"checked":""} onchange="GD.setReplays(this.checked)"> Replay touchdowns, turnovers, fouls and great catches</label></p>
      <p><label><input type="checkbox" ${pref("angles",true)?"checked":""} onchange="GD.setPref('angles',this.checked)"> Several angles in slow motion: behind the quarterback, at field level, at the goal line. Also shows big gains and third-down sacks now and then</label></p>
      <p><label><input type="checkbox" ${pref("moves",true)?"checked":""} onchange="GD.setPref('moves',this.checked)"> Line battles and running styles: hands locked, linemen driven back, pancakes, jukes, stiff-arms</label></p>
      <p><label><input type="checkbox" ${pref("scenes",true)?"checked":""} onchange="GD.setPref('scenes',this.checked)"> Stories and sideline: rivals face to face before kickoff, families in the stands, the bench after a big play, handshake and trophy at the end</label></p>
      <p><label><input type="checkbox" ${pref("crowd",true)?"checked":""} onchange="GD.setPref('crowd',this.checked)"> Living crowd: fans stand up, celebrate, do the wave, or leave early (off: a painted crowd, lighter for the computer)</label></p>
      <p><label><input type="checkbox" ${BCAST.on?"checked":""} onchange="BCAST.set(this.checked)"> TV presentation: pregame show, player cards, memories, player of the game</label></p>
      <p><label><input type="checkbox" ${BCAST.rec?"checked":""} onchange="BCAST.setRec(this.checked)"> Record watch: what can fall on this drive, and the moment it does</label></p>
      <p class="row"><b>Weather</b>${[["auto","Real"],...RWEATHER.KINDS].map(([k,n])=>`<button class="btn ${savedSky()===k?"primary":""}" aria-pressed="${savedSky()===k}" onclick="GD.sky('${k}')">${n}</button>`).join("")}<span class="muted fs12">Today: <b>${skyText()}</b>. ${skyText()==="Indoors"||skyText()==="Clear"?"No effect on the game.":"It affects passing, kicking and ball security; the wind direction changes how far kicks carry."} The other buttons only change what you see.</span></p>
      <p class="row"><b>Commentary</b>${[["off","Off"],["text","Text"],["voice","Text and voice"]].map(([k,n])=>`<button class="btn ${COMM.mode===k?"primary":""}" aria-pressed="${COMM.mode===k}" onclick="COMM.set('${k}');GD.tab('keys')">${n}</button>`).join("")}</p>
      <p class="row"><b>Graphics</b><button class="btn ${R3D.quality.auto?"primary":""}" aria-pressed="${R3D.quality.auto}" onclick="R3D.quality.set('auto');GD.tab('keys')">Automatic${R3D.quality.auto?` (${R3D.quality.names[R3D.quality.level].toLowerCase()})`:""}</button>${R3D.quality.names.map((n,i)=>`<button class="btn ${!R3D.quality.auto&&R3D.quality.level===i?"primary":""}" aria-pressed="${!R3D.quality.auto&&R3D.quality.level===i}" onclick="R3D.quality.set(${i});GD.tab('keys')">${n}</button>`).join("")}
        <span class="muted">${R3D.quality.fps?`${R3D.quality.fps} images per second just before the pause.`:""} Automatic lowers the detail by itself when the game is not smooth.</span></p>
      <p class="mb0"><button class="btn" onclick="GD.pause(false);GD.tour(true)">Take the tour of this screen</button></p>`;
  pauseEl.innerHTML=`<div class="box"><div class="row jsb"><h2 class="m0">Paused · ${esc(l.away)} ${score[l.away]} – ${score[l.home]} ${esc(l.home)}</h2><button class="btn primary" id="gdresume" onclick="GD.pause(false)">Resume</button></div>
    <div class="pbtabs">${tabs.map(([k,n])=>`<button class="pbtab ${t===k?"on":""}" aria-pressed="${t===k}" onclick="GD.tab('${k}')">${n}</button>`).join("")}</div>${box}
    <p class="row mb0"><button class="btn" onclick="GD.pause(false);liveAutoRest()">Let the staff finish the game</button></p></div>`;const b=document.getElementById("gdresume");if(b)b.focus();if(t==="lineup")LU.load(true,()=>document.getElementById("gdlu"));if(t==="film")FR.live("gdfr",u&&u.id);if(t==="notes")NB.load(LIVE.opponent,()=>document.getElementById("gdnb"))}
/* ouvre la pause directement sur la composition */
function notes(){st.tab="notes";if(st.paused)drawPause();else pause(true)}
function film(){st.tab="film";if(st.paused)drawPause();else pause(true)}
function lineup(){st.tab="lineup";if(st.paused)drawPause();else pause(true)}
/* ---------- mi-temps ---------- : le score, les chiffres de la première période et les meilleurs, pendant que la fanfare joue */
function halfCard(){const c=st.ctx,on=st.mode==="dead"&&!!c&&c.shot==="show"&&!st.rp&&!view.querySelector(".r3ban.on");if(on===halfEl.classList.contains("on"))return;halfEl.classList.toggle("on",on);if(!on)return;
  const l=LIVE,t=(l.box||{}).teams||{},P=(l.box||{}).players||{},[a,b]=[l.away,l.home],A=t[a]||{},B=t[b]||{},k=n=>{const x=kitOf(n);return`background:${x.fill};color:${x.text}`},row=(n,f)=>f in A?`<tr><td>${A[f]}</td><th>${n}</th><td>${B[f]}</td></tr>`:"";
  const top=n=>{const p=P[n]||{},x=(p.passing||[])[0],r=(p.rushing||[])[0],w=(p.receiving||[])[0];return[x&&`${COMM.surname(x.name)} ${x.cmp}/${x.att}, ${x.yds} yds`,r&&`${COMM.surname(r.name)} ${r.yds} rush yds`,w&&`${COMM.surname(w.name)} ${w.yds} rec yds`].filter(Boolean).map(x=>`<span>${esc(x)}</span>`).join("")};
  halfEl.innerHTML=`<div class="hs"><b style="${k(a)}">${esc(a)}</b><strong>${l.score[a]}</strong><i>Half</i><strong>${l.score[b]}</strong><b style="${k(b)}">${esc(b)}</b></div><table>${row("Yards","yards")}${row("First downs","first_downs")}${row("Turnovers","turnovers")}</table><div class="ht"><div>${top(a)}</div><div>${top(b)}</div></div>${BCAST.honor()}`}
/* écran géant du stade : le score, et ce qui vient de se passer ou le joueur mis en avant */
function board(p,after){if(!R3D.board||!p)return;const l=LIVE,s=(after||!p.before?p.score:p.before)||l.score,k=t=>({name:t,score:s[t]??0,...kitOf(t)}),f=BCAST.face;
  R3D.board({away:k(l.away),home:k(l.home),q:p.q>4?"OT":ORD[p.q]||"",msg:st.msg?[st.msg[0],kitOf(st.msg[1])]:null,line:p.down&&p.dist?`${ORD[p.down]} & ${p.dist>=100-p.yard?"goal":p.dist}`:"",face:f&&!st.msg?{name:f.name,group:f.pos,team:f.team,id:f.id}:null})}
function hud(gc,pc){windTag();hurtPanel();const L=RHUD.live;if(!L)return;L.clock=fmtClock(Math.ceil(gc-1e-6));L.pc=pc==null?null:`:${String(Math.max(0,Math.ceil(pc-1e-6))).padStart(2,"0")}`;L.hot=pc!=null&&pc<=5}
function stepDead(dt){const c=st.ctx;if(!c)return;let k=1;
  if(st.skip&&(c.go||c.kind==="set")&&c.snap!=null){k=c.phase==="huddle"?9:2.2}else if(st.skip&&c.wait)k=5;
  let inc=dt*k;
  if(c.fast&&c.kind==="presnap"&&c.pc-c.el>RUN_TO)inc=Math.min(dt*RUN_RATE,c.pc-c.el-RUN_TO);              // les deux horloges défilent pendant que l'équipe se place
  else if(st.milk&&c.kind==="presnap"&&c.setAt!=null&&!c.held&&c.pc-c.el>1.2)inc=Math.min(dt*RUN_RATE,c.pc-c.el-1.1);
  else if(c.fast&&c.kind==="presnap"&&c.setAt!=null&&!c.held&&!c.rush&&!st.milk&&(c.setFor||0)>=HOLD&&c.pc-c.el>SNAP_AT)inc=Math.min(dt*RUN_RATE,c.pc-c.el-SNAP_AT);
  if(c.setAt!=null&&!(st.milk&&!c.held))c.setFor=(c.setFor||0)+dt;c.el+=inc;
  if(c.shotFor){c.shotFor-=inc;if(c.shotFor<=0){c.shotFor=0;const t=c.then;c.shot=null;if(t){Object.assign(c,{then:null,shotFor:0},t);c.sceneKey=c.shot+(st.sceneN=(st.sceneN||0)+1);if(t.cue)t.cue()}}}
  const gc=gameClock(c),left=c.pc-c.el,clocked=!c.noclock&&!c.wait;
  if(c.kind==="presnap"&&!c.cut&&left<=HEADSET){c.cut=true;c.held=false;LS.aud_kind=null;if(inc<=dt*1.01&&!c.now)RSND.play("beep");draw()}
  hud(gc,clocked?left:null);halfCard();BCAST.quietCounter(!c.decide&&!c.go);BCAST.tick(dt,c,st.q.length+(c.go?1:0),st.busy||!!st.rp||capEl.classList.contains("on")||!!view.querySelector(".r3ban.on"));board(c.p);
  if((c.kind==="presnap"||c.kind==="set"&&c.phase==="line"||c.go&&c.phase==="line"&&!cutTo(c.go))&&!c.told){c.told=true;if(!(c.go&&c.go.aud))COMM.before(c.p)}
  if(clocked&&left<=5&&left>0&&k===1){const b=Math.ceil(left);if(b<c.beep){c.beep=b;RSND.play("beep")}}
  /* mise en place : à temps pour le snap prévu */
  if(c.huddle>0){c.huddle-=dt*k;const late=c.huddle<=0;if(late){c.hwait=(c.hwait||0)+dt*k;c.huddle=.001}      // il ne se rompt que quand les remplaçants sont arrivés (3 s au plus)
    if(late&&(R3D.gathered||c.hwait>3)||c.now||left<=HUDDLE_LEFT-4){c.hwait=0;breakHuddle(c)}}
  if(c.go&&cutTo(c.go)){if(c.el>=c.snap-1.5){const p=c.go;c.go=null;play(p,1.5);return}}
  else if(c.go&&c.phase==="huddle"&&!(c.huddle>0)&&c.snap-c.el<=lead(c)+.4){c.phase="line";c.target=c.go;c.eta=Math.max(1,c.snap-c.el-.8);RSND.play("clap")}
  else if(c.kind==="set"&&!c.go&&!c.kick&&c.phase==="huddle"&&!(c.huddle>0)&&st.pend&&st.pend.look&&c.snap-c.el<=lead(c)+.4){c.phase="line";c.target=st.pend.look;c.eta=Math.max(1,c.snap-c.el-.8);RSND.play("clap")}
  const shot=c.shot||(c.phase==="huddle"&&!c.hurry&&(c.el>3.2||c.huddle>0)&&c.kind!=="defense"&&!c.target?"huddle":"line");
  const ok=R3D.dead(view,{p:c.p,target:c.target,eta:c.eta,units:upcoming(c),hurry:c.hurry,ballX:c.ballX,shot,show:shot==="show",coach:c.coach,cast:c.cast,joy:c.joy,n:c.n,bare:c.bare,pals:c.pals,aud:c.audAt!=null&&c.go?c.el-c.audAt:null,sceneKey:c.sceneKey||c.shot,real:dt},dt*Math.min(k,c.phase==="huddle"?1.7:2.2));            // l'horloge peut défiler, les joueurs gardent une allure d'homme
  if(c.wait){c.wait-=inc;if(c.wait<=0){st.ctx=null;st.skip=false;next()}return}
  if(st.busy)return;
  /* le quart se termine avant le snap de votre attaque */
  if(c.decide&&c.run&&gc<=0&&(["offense","fourth","presnap"].includes(c.kind)||c.kind==="set"&&LIVE.offense===LIVE.user)){post({action:"auto",expired:true,elapsed:Math.min(c.pc,c.clock+c.hold+1)}).then(y=>{if(y)after(c,true)});return}
  if(c.go){if(c.phase==="line"&&c.el>=c.snap&&(ok||c.el>c.snap+3||left<=.2)){const p=c.go;
    if(p.aud&&!st.skip){if(c.audAt==null){c.audAt=c.el;c.clock=gc;c.run=false;c.noclock=true;say(p.offense===LIVE.user&&p.audible?`AUDIBLE: ${p.audible}`.toUpperCase():"AUDIBLE",p.offense,AUD_SECS);COMM.say("The quarterback changes the play at the line.");RSND.play("clap")}if(c.el-c.audAt<AUD_SECS)return}
    c.go=null;play(p)}return}
  if(!c.decide)return;
  if(c.kind==="set"){if(c.kick?c.el>=c.snap-1.5:c.el>=c.snap&&(ok||c.el>c.snap+3||left<=.2))commit(c);return}
  if(c.kind==="offense"&&st.late>=2&&left<=10){st.late=0;toast("No call from you: your coordinator takes this one.");send({action:"auto"});return}     // absent : pas de pénalités à l'infini
  if(c.kind==="offense"&&left<=0){st.late=(st.late||0)+1;post({action:"delay",elapsed:c.pc}).then(y=>{if(y)after(c,true)});return}
  if((c.kind==="fourth"||c.kind==="punt_call")&&(left<=4||c.kind==="punt_call"&&c.snap!=null&&c.snap-c.el<=lead(c)+.5)){send({action:"auto"});return}
  if(c.kind==="defense"&&c.snap-c.el<=lead(c)+.5){send({action:"auto"});return}
  if(c.kind==="presnap"){if(ok&&c.setAt==null){c.setAt=c.el;tick()}
    if(c.setAt!=null&&(c.now||!c.held&&!st.milk&&c.setFor>=HOLD&&(!c.fast||left<=SNAP_AT+.05))||left<=1.05)snapNow(c)}
  if(Math.floor(c.el*2)!==c.tk){c.tk=Math.floor(c.el*2);tick()}}

/* ---------- visite guidée ---------- : le temps s'arrête pendant qu'on lit ; une courte visite par situation (attaque, à la ligne, défense) */
let tourId="";
function tour(again){const k=st.pend&&st.pend.kind,id=k==="offense"?"gd_offense":k==="defense"?"gd_defense":k==="presnap"?"gd_line":"";if(!id){if(again)toast("The tour starts at your next call.");if(again)st.wantTour=true;return}
  if(Tut.cur||!again&&(Tut.off||Tut.done[id]))return;const c=st.ctx;if(!c||!c.decide||!panelEl.innerHTML)return;st.wantTour=false;tourId=id;st.paused=true;RSND.live(0);tutStart(id)}
function tourTick(){if(tourId&&!Tut.cur){tourId="";st.paused=false;panelEl.scrollTop=0;last=performance.now()}else if(!tourId&&!st.paused&&st.mode==="dead"&&!st.rp&&!st.busy&&st.ctx&&st.ctx.decide&&(st.ctx.kind!=="presnap"||st.ctx.setAt!=null))tour(st.wantTour)}

/* ---------- panneaux ---------- */
function draw(){if(!st.on||!el)return;const c=st.ctx,l=LIVE,p=st.pend;let html="";
  const ask=st.mode==="dead"&&c&&c.decide&&p&&p.kind!=="set"&&!st.busy&&!st.rp;
  if(st.over)html=over(l);
  else if(ask)html=p.kind==="presnap"?line(l,p):decisionPanel(l);
  const scr=[...panelEl.querySelectorAll(".cscols,.cscards")].map(x=>x.scrollTop),top=panelEl.scrollTop,same=panelEl.dataset.k===(p?p.kind:"");
  panelEl.innerHTML=html;panelEl.dataset.k=p?p.kind:"";if(same){[...panelEl.querySelectorAll(".cscols,.cscards")].forEach((x,i)=>x.scrollTop=scr[i]||0);panelEl.scrollTop=top}
  el.classList.toggle("ask",!!html);el.classList.toggle("small",ask&&p.kind==="presnap"||st.over);bar();showRes()}
/* à la ligne : on lit la défense, on garde ou on change */
const qbName=p=>{const x=p.look&&p.look.trace&&p.look.trace.players.find(x=>x.g==="Q");return x?COMM.surname(x.n):"Your quarterback"};
function line(l,p){if(st.ctx.cut){const c=p.call,o=l.options;return `<div class="card gdline"><div class="row jsb"><div><b>${esc(((o[c.kind]||[]).find(x=>x.id===c.play)||{}).label||c.play)}</b> <span class="muted">${esc((c.formation||"").replace(/_/g," "))}</span></div><span class="muted" id="gdset"></span></div>
    <p class="my6"><b>Headset off.</b> ${esc(qbName(p))} reads the defense and can change the play himself.</p>
    <div class="row"><button class="btn primary" onclick="liveSend({keep:true})">Snap it</button><label class="muted"><input type="checkbox" ${st.milk?"checked":""} onchange="GD.milk(this.checked)"> Run the clock down</label></div></div>`}
  const o=l.options,c=p.call,lab=((o[c.kind]||[]).find(x=>x.id===c.play)||{}).label||c.play,sw=p.show,open=!!LS.aud_kind,ctx=st.ctx,list=p.audibles||[];
  return `<div class="card gdline"><div class="row jsb"><div><b>${esc(lab)}</b> <span class="muted">${esc((c.formation||"").replace(/_/g," "))}</span></div><span class="muted" id="gdset">${ctx.setAt==null?"Getting set…":"Set"}</span></div>
    <p class="muted fs12 my6">${esc(lookReading(p.look))}</p>${sw&&sw.count?`<p class="warn my6">${sw.count} defenders show blitz. <span class="muted">${sw.total?`Real ${sw.real} of ${sw.total} so far.`:"First time they show it."}</span></p>`:""}
    <div class="row">${sw&&sw.count&&c.kind==="pass"?`<button class="btn primary" onclick="liveSend({keep:true,adjust:true})">Keep the back in, throw hot</button><button class="btn" onclick="liveSend({keep:true,adjust:false})">Don't buy it</button>`:`<button class="btn primary" onclick="liveSend({keep:true})">Snap it</button>`}
      ${list.length?`<button class="btn" aria-pressed="${open}" onclick="GD.audible('on')">Audible</button>`:""}
      <label class="muted"><input type="checkbox" ${st.milk?"checked":""} onchange="GD.milk(this.checked)"> Run the clock down</label></div>
    ${open?CS.audibles(list):""}</div>`}
function audible(k){const c=st.ctx;if(c&&c.cut)return;LS.aud_kind=LS.aud_kind===k?null:k;if(c)c.held=!!LS.aud_kind;draw()}
/* fin du match : le score, les chiffres des deux équipes, les meilleurs de chaque côté */
function over(l){const me=l.user,opp=l.opponent,t=l.final?l.final.teams:null,sn=n=>{const w=String(n).split(/\s+/),c=w.filter(x=>x.length>1&&x===x.toUpperCase());return(c.length?c:w).join(" ")};
  const best=n=>{const p=((l.box||{}).players||{})[n]||{},a=k=>(p[k]||[])[0],q=a("passing"),r=a("rushing"),c=a("receiving"),d=[...(p.defense||[])].sort((x,y)=>y.int*4+y.sck*2+y.tkl*.5-x.int*4-x.sck*2-x.tkl*.5)[0];
    return `<div><h3>${esc(n)}</h3>${[q&&`${sn(q.name)} ${q.cmp}/${q.att}, ${q.yds} yards, ${q.td} TD${q.int?`, ${q.int} INT`:""}`,r&&`${sn(r.name)} ${r.att} runs, ${r.yds} yards${r.td?`, ${r.td} TD`:""}`,c&&`${sn(c.name)} ${c.rec} catches, ${c.yds} yards${c.td?`, ${c.td} TD`:""}`,d&&`${sn(d.name)} ${d.tkl} tackles${d.sck?`, ${d.sck} sack${d.sck>1?"s":""}`:""}${d.int?`, ${d.int} INT`:""}`].filter(Boolean).map(x=>`<p>${esc(x)}</p>`).join("")}</div>`};
  return `<div class="card"><h2 class="mt0">Final: ${esc(me)} ${l.score[me]} – ${l.score[opp]} ${esc(opp)}</h2>
  ${l.error?`<p class="bad">Engine error: ${esc(l.error)}</p>`:t?`<p class="muted">Yards ${t[me].yards} – ${t[opp].yards} · 1st downs ${t[me].first_downs} – ${t[opp].first_downs} · Turnovers ${t[me].turnovers} – ${t[opp].turnovers}</p><div class="gdfin">${best(me)}${best(opp)}</div>`:""}
  ${l.mvp&&st.voted?`<p><b>Super Bowl MVP:</b> ${esc(BCAST.nice(l.mvp.name))} <span class="muted">(${esc(l.mvp.position)}, ${esc(l.mvp.team)}) ${esc(l.mvp.line)}</span></p>`:""}
  <h3>Scoring summary</h3>${scoringTable(l.scoring,l.away,l.home)}
  ${BCAST.rec&&l.records&&(l.records.recap||[]).length?`<h3>Record watch</h3><ul class="gdrec">${l.records.recap.map(r=>`<li class="${r.done?"done":""}"><b>${esc(r.name)}</b> <span class="muted">${esc(r.team)}</span> ${r.done?"":"finishes "}${esc(r.text)}</li>`).join("")}</ul>`:""}
  <p class="row mb0"><button class="btn primary" onclick="GD.leave()">Stats and next step</button></p></div>`}
function bar(){const l=LIVE,c=st.ctx,k=st.pend&&st.pend.kind,can=hasTO()&&(c&&c.decide&&TO_KINDS.includes(k)||c&&(c.go||c.wait)&&c.kind!=="intro"||st.mode==="play"),wait=c&&(c.go||c.wait||c.kind==="set")||st.mode==="play";
  const again=st.last&&c&&c.decide&&st.mode==="dead"&&["offense","defense","fourth","punt_call"].includes(k)&&!st.rp;
  barEl.innerHTML=st.over?`<button class="btn" onclick="RSND.toggle();GD.draw()" aria-label="Sound">${RSND.on()?"🔊":"🔇"}</button>`:st.rp?`<button class="btn" onclick="GD.advance()" title="Shortcut: space">Skip the replay</button>`:`${can?`<button class="btn" onclick="GD.timeout()" aria-pressed="${!!st.wantTO}" title="${st.wantTO?"Called as soon as the play is over. Press again to cancel":"Shortcut: T"}">${st.wantTO?"Timeout after the play":`Timeout (${l.timeouts[l.user]})`}</button>`:""}${wait?`<button class="btn" onclick="GD.advance()" title="Shortcut: space">Skip</button>`:""}${again?`<button class="btn" onclick="GD.replay()" title="Shortcut: R">Replay</button>`:""}
    ${l.spectate?"":`<button class="btn" onclick="GD.lineup()" title="Depth chart and substitutions. Shortcut: L">Lineup</button><button class="btn" onclick="GD.notes()" title="What you wrote before the game. Shortcut: N">Notes</button><button class="btn" onclick="GD.film()" title="Every snap they played, tonight and this season. Shortcut: F">Film</button>`}
    <button class="btn" onclick="GD.skipMenu()" title="End of the drive, red zone, quarter, game. Shortcut: S">Skip to</button><button class="btn" onclick="GD.pause()" title="Statistics, play by play and settings. Shortcut: P">Pause</button>
    <button class="btn" onclick="GD.camera()" title="Change camera. Shortcut: C" aria-label="Change camera">📷 ${(R3D.VIEWS||[]).find(v=>v[0]===R3D.cam)?.[1]||""}</button><button class="btn" onclick="RSND.toggle();GD.draw()" aria-label="Sound">${RSND.on()?"🔊":"🔇"}</button>`}
function tick(){const s=document.getElementById("gdset"),c=st.ctx;if(s&&c){const h=Math.ceil(c.pc-c.el-HEADSET);s.textContent=(c.setAt==null?"Getting set…":c.now||st.milk||c.held||c.cut?"Set":`Set · snap in ${Math.max(0,Math.ceil(HOLD-(c.setFor||0)))}`)+(c.cut?"":` · headset ${h}s`)}}
return{sky:setSky,scenes:()=>scenesOn(),get on(){return st.on},lineup,notes,film,skipMenu,skipTo,pause,tour,touring:()=>!!tourId,replay,tab(k){st.tab=k;drawPause()},setReplays(v){keep("replays",v)},setPref(k,v){keep(k,v);if(k==="crowd")R3D.setPeople(v);if(k==="moves")RMOV.on=v},choose,open,close,send,draw,timeout,advance,audible,st,step,
  milk(v){st.milk=v;tick()},autoSkip(){st.auto=!st.auto;keep("fast",st.auto);if(st.auto&&st.ctx&&st.ctx.go)st.skip=true;if(!st.paused)bar()},
  camera(){const o=R3D.VIEWS.map(v=>v[0]),k=o[(o.indexOf(R3D.cam)+1)%o.length];R3D.view(k);try{localStorage.setItem("gd_camera",k)}catch(e){}if(!st.paused)bar()},leave(){close();renderLive()}}})();
