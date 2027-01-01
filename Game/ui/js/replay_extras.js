/* ---------- replay 3D : bandeau de score façon diffusion, annonce de fin d'action, et sons ----------
   Tout vient de l'action rejouée (view2d.play_view) : score avant et après, quart, horloge, down. Les sons sont fabriqués ici (Web Audio), sans fichier. */
const RHUD=(()=>{
  let el=null,cur=null,ban,shown="";
  const kit=(k,t)=>k[t]||{fill:"#555",trim:"#fff",text:"#fff"},clock=c=>c==null?"":`${Math.floor(c/60)}:${String(c%60).padStart(2,"0")}`;
  const spot=p=>p.yard===50?"50":p.yard<50?`${p.offense.slice(0,3).toUpperCase()} ${p.yard}`:`${p.defense.slice(0,3).toUpperCase()} ${100-p.yard}`;       // où est posé le ballon
  /* annonce : [texte, équipe dont on prend les couleurs] */
  function call(p){
    const o=p.offense,d=p.defense,y=Math.abs(p.yards||0),m=k=>p.trace&&p.trace.marks.some(x=>x.type===k);
    if(p.id==="presnap"||!p.type||p.replay)return null;
    if(p.hl==="td")return["TOUCHDOWN!",p.six||p.result==="interception"||p.result==="fumble"?d:o];
    if(p.type==="field_goal"||p.type==="extra_point")return p.result==="good"?["IT'S GOOD!",o]:[m("block")?"BLOCKED!":"NO GOOD",d];
    if(p.type==="two_point")return p.result==="good"?["TWO-POINT CONVERSION!",o]:["NO GOOD",d];
    if(p.result==="safety")return["SAFETY!",d];
    if(p.hl==="turnover")return[m("interception")?"INTERCEPTION!":p.result==="fumble"||m("fumble")?(m("fumble_recovery")?`${d.toUpperCase()} BALL!`:"FUMBLE!"):"TURNOVER!",d];
    if(p.kept&&p.hl!=="sack")return[`${o.toUpperCase()} KEEP IT!`,o];
    if(p.hl==="sack")return["SACK!",d];
    if(p.type==="penalty")return[p.foul?`${p.foul.name.toUpperCase()} · ${Math.abs(p.yards||0)} YARDS`:"FLAG ON THE PLAY",p.result==="offense_penalty"?o:d];
    if(p.result==="blocked")return["BLOCKED!",d];
    if(p.result==="touchback")return["TOUCHBACK",o];
    if(p.type==="punt"&&(p.result==="downed"||p.result==="out_of_bounds"))return[p.spot<=10?`PINNED AT THE ${p.spot}!`:p.result==="downed"?`DOWNED AT THE ${p.spot}`:`OUT OF BOUNDS AT THE ${p.spot}`,d];
    if(p.result==="fair_catch")return["FAIR CATCH",o];
    if(p.hl==="onside")return["ONSIDE KICK",p.result==="onside_recovered"?d:o];
    if(p.spec&&p.type==="pass")return["WHAT A CATCH!",o];
    if(p.hl==="big"&&(p.type==="run"||p.type==="pass"||p.type==="scramble"))return[`BIG PLAY · ${y} YARDS`,o];
    if(p.first&&(p.type==="run"||p.type==="pass"||p.type==="scramble"))return["FIRST DOWN",o];
    if(p.score&&["run","pass","sack","scramble"].includes(p.type)&&p.down===4)return["TURNOVER ON DOWNS",d];
    return null}
  function mount(box){if(!el){el=document.createElement("div");el.className="r3hud";ban=document.createElement("div");ban.className="r3ban"}if(el.parentNode!==box)box.append(el,ban)}
  /* t : temps de l'action, end : fin de l'action ; le score change à la fin, comme à la télévision */
  function draw(box,p,home,away,kits,t,end){
    mount(box);const live=RHUD.live,after=t>=end+.35,key=[p.id,after,home,live?[live.clock,live.pc,live.hot,...Object.values(live.to||{})].join():""].join("|");
    if(live&&cur!==p)ban.dataset.on="";
    if(cur!==p||shown!==key){const fresh=cur!==p||!live;cur=p;shown=key;const sc=(after||!p.before?p.score:p.before)||{},tm=(n,side)=>{const k=kit(kits,n);return `<span class="tm ${side}" style="background:${k.fill};color:${k.text};border-color:${k.trim}">${n===p.offense?"<i></i>":""}<em>${esc(n)}</em>${live&&live.to?`<u title="Timeouts left">${"●".repeat(live.to[n]||0)}${"○".repeat(Math.max(0,3-(live.to[n]||0)))}</u>`:""}</span>${p.score?`<b>${sc[n]??0}</b>`:""}`};
      const mid=[p.q?(p.q>4?"OT":["1st","2nd","3rd","4th"][p.q-1]):"",live?live.clock:clock(p.clock),p.down&&p.dist&&!["extra_point","two_point","kickoff"].includes(p.type)?`${["1st","2nd","3rd","4th"][p.down-1]||""} & ${p.dist>=100-p.yard?"Goal":p.dist}`:p.type==="extra_point"?"Extra point":p.type==="two_point"?"2-pt try":p.type==="kickoff"?"Kickoff":p.type==="punt"?"Punt":"",live&&p.down&&p.dist&&p.yard!=null&&!["extra_point","two_point","kickoff"].includes(p.type)?"@"+spot(p):""].filter(Boolean);
      el.innerHTML=away?tm(away,"l")+mid.map(x=>x[0]==="@"?`<span class="md sp" title="Ball on">${x.slice(1)}</span>`:`<span class="md">${x}</span>`).join("")+(p.score?`<b>${sc[home]??0}</b>`:"")+tm(home,"r").replace(/<b>.*<\/b>/,"")+(live&&live.pc!=null?`<span class="pc ${live.hot?"hot":""}" title="Play clock">${live.pc}</span>`:""):"";
      if(fresh||after){const c=call(p);ban.dataset.on=c?"1":"";if(c){say.until=0;const k=kit(kits,c[1]);ban.textContent=c[0];ban.style.background=`linear-gradient(90deg,transparent,${k.fill} 14%,${k.fill} 86%,transparent)`;ban.style.color=k.text}}}
    const on=say.until>performance.now()||ban.dataset.on&&t>end+.3&&t<end+2.9;ban.classList.toggle("on",!!on)}
  /* annonce libre (temps mort, fin de quart, deux minutes) */
  const say={until:0};function announce(text,color,ink,secs=2.6){if(!ban)return;ban.textContent=text;ban.style.background=`linear-gradient(90deg,transparent,${color} 14%,${color} 86%,transparent)`;ban.style.color=ink;say.until=performance.now()+secs*1000}
  const hide=()=>{if(el){el.remove();ban.remove();shown=""}};
  return{draw,hide,call,announce,spot,live:null}})();

const RSND=(()=>{
  let ac=null,out,noise,bed,on=(()=>{try{return localStorage.getItem("replaySound")!=="0"}catch(e){return true}})();
  function init(){if(ac)return true;try{ac=new(window.AudioContext||window.webkitAudioContext)();out=ac.createGain();out.gain.value=.5;const lim=ac.createDynamicsCompressor();out.connect(lim);lim.connect(ac.destination);
      noise=ac.createBuffer(1,ac.sampleRate*2,ac.sampleRate);const d=noise.getChannelData(0);let b=0;for(let i=0;i<d.length;i++){b=.93*b+.07*(Math.random()*2-1);d[i]=b*2.4+(Math.random()*2-1)*.18}
      const s=ac.createBufferSource(),f=ac.createBiquadFilter();s.buffer=noise;s.loop=true;f.type="bandpass";f.frequency.value=620;f.Q.value=.5;bed=ac.createGain();bed.gain.value=0;s.connect(f);f.connect(bed);bed.connect(out);s.start();return true}catch(e){ac=null;return false}}
  const env=(g,a,v,d,t)=>{g.gain.setValueAtTime(.0001,t);g.gain.exponentialRampToValueAtTime(v,t+a);g.gain.exponentialRampToValueAtTime(.0001,t+a+d)};
  function puff(type,freq,q,a,v,d){const t=ac.currentTime,s=ac.createBufferSource(),f=ac.createBiquadFilter(),g=ac.createGain();s.buffer=noise;s.loop=true;f.type=type;f.frequency.value=freq;f.Q.value=q;env(g,a,v,d,t);s.connect(f);f.connect(g);g.connect(out);s.start(t,Math.random());s.stop(t+a+d+.05)}
  function tone(type,f0,f1,a,v,d,wob){const t=ac.currentTime,o=ac.createOscillator(),g=ac.createGain();o.type=type;o.frequency.setValueAtTime(f0,t);o.frequency.exponentialRampToValueAtTime(f1,t+a+d);if(wob){const l=ac.createOscillator(),m=ac.createGain();l.frequency.value=wob;m.gain.value=f0*.035;l.connect(m);m.connect(o.frequency);l.start(t);l.stop(t+a+d+.05)}env(g,a,v,d,t);o.connect(g);g.connect(out);o.start(t);o.stop(t+a+d+.05)}
  const FX={snap:()=>puff("bandpass",1500,1.2,.004,.25,.06),kick:()=>{tone("sine",150,48,.004,.9,.16);puff("lowpass",900,.7,.003,.5,.08)},hit:()=>{tone("sine",110,42,.004,.8,.18);puff("lowpass",1300,.8,.003,.7,.13)},
    catch:()=>puff("bandpass",900,1.4,.003,.35,.07),whistle:()=>{tone("square",2350,2300,.015,.05,.34,38);tone("sine",2820,2780,.015,.09,.34,38)},flag:()=>{tone("square",2350,2300,.015,.05,.16,38)},
    cheer:()=>{puff("bandpass",850,.55,.45,1.5,2.6);puff("bandpass",1700,.8,.6,.5,2.0)},beep:()=>tone("sine",980,980,.004,.12,.08),clap:()=>{puff("bandpass",1900,1.6,.002,.7,.06)},groan:()=>puff("bandpass",380,.9,.3,1.0,1.3)};
  /* cadence de fanfare (mi-temps) : boucle de 16 pas écrite pour le jeu, calée sur le pas des musiciens (t : secondes depuis le début du spectacle) */
  const BASS=[1,0,0,0,1,0,0,1,1,0,0,0,1,0,1,0],SNARE=[0,1,1,0,1,0,1,1,0,1,1,0,1,1,1,1],TUNE=[[262,330,392],0,0,[262,330,392],0,0,[294,349,440],0,[330,392,494],0,0,[294,349,440],0,0,[262,330,392],0];let bstep=-1;
  function band(t){if(!on||!ac||ac.state!=="running")return;const k=Math.floor(t*1.97*4);if(k===bstep)return;bstep=k;const i=k%16,bar=Math.floor(k/16)%4;if(BASS[i])tone("sine",96,52,.004,.42,.16);if(SNARE[i])puff("bandpass",2100,.9,.002,i%4===0?.26:.13,.05);
    if(bar&&TUNE[i])for(const f of TUNE[i]){const m=bar===2?1.335:bar===3?1.498:1;tone("sawtooth",f*m,f*m,.02,.035,.2)}}
  function play(k){if(!on||!ac||ac.state!=="running"||!FX[k])return;FX[k]()}
  /* ambiance : entretenue par le replay à chaque image, elle retombe toute seule quand l'écran n'est plus là */
  let last=0;function live(level){last=performance.now();if(!on||!init())return;if(ac.state==="suspended"){if(navigator.userActivation&&!navigator.userActivation.hasBeenActive)return;ac.resume()}bed.gain.setTargetAtTime(level,ac.currentTime,.4)}
  setInterval(()=>{if(ac&&bed&&(performance.now()-last>400||document.hidden))bed.gain.setTargetAtTime(0,ac.currentTime,.2)},500);
  return{play,live,band,on:()=>on,toggle(){on=!on;try{localStorage.setItem("replaySound",on?"1":"0")}catch(e){}if(!on&&bed)bed.gain.setTargetAtTime(0,ac.currentTime,.05);return on}}})();
