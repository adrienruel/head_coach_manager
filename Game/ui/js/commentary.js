/* ---------- commentaires du match en 3D ----------
   Une phrase à la fois, écrite en bas de l'image et, si on veut, dite par la voix du navigateur (hors ligne, sans fichier). Tout vient de l'action
   montrée (view2d.play_view) : on ne parle que de ce qui est déjà passé à l'écran, et les totaux par joueur sont comptés ici, action après action,
   jamais lus dans les statistiques du serveur (elles ont une action d'avance). Aucun effet sur le match. */
const COMM=(()=>{
  const get=()=>{try{return localStorage.getItem("gd_talk")||"text"}catch(e){return "text"}};let mode=get();       // off | text | voice
  let blind=false,el=null,until=0,used={},tally={},teams={},drive=null,lastPre="";
  const surname=n=>{const w=String(n||"").split(/\s+/),c=w.filter(x=>x.length>1&&x===x.toUpperCase()),s=(c.length?c:w.slice(-1)).join(" ");return s.toLowerCase().replace(/(^|[\s'-])([a-zà-ÿ])/g,(m,a,b)=>a+b.toUpperCase()).replace(/\bMc([a-z])/g,(m,a)=>"Mc"+a.toUpperCase())};
  /* chaque famille de phrases tourne : une même tournure ne revient qu'après toutes les autres */
  const pick=(key,list)=>{const k=used[key]=(used[key]===undefined?Math.floor(Math.random()*list.length):used[key]+1);return list[k%list.length]};
  const mark=(p,...k)=>(p.trace&&p.trace.marks||[]).find(m=>k.includes(m.type)),name=(p,m)=>{const x=m&&m.player!=null&&p.trace.players.find(x=>x.i===m.player);return x?surname(x.n):""};
  const byLetter=(p,g)=>{const x=p.trace&&p.trace.players.find(x=>x.g===g&&x.t==="O");return x?surname(x.n):""};
  const yds=y=>`${y} yard${Math.abs(y)===1?"":"s"}`,ord=n=>["","first","second","third","fourth"][n]||"",count=n=>n%100>10&&n%100<14?n+"th":n+(["th","st","nd","rd"][n%10]||"th");
  const spot=p=>p.yard===50?"midfield":p.yard<50?`their own ${p.yard}`:`the ${p.defense} ${100-p.yard}`;
  function mount(view){el=document.createElement("div");el.className="gdcom";view.append(el);blind=false;used={};tally={};teams={};drive=null;lastPre="";until=0;called.clear()}
  function say(text,secs,voice){if(mode==="off"||!el||!text)return;el.textContent=text;el.classList.add("on");until=performance.now()+(secs||Math.max(2.4,text.length*.062))*1000;
    if(mode==="voice"&&voice!==false&&RSND.on()&&window.speechSynthesis){try{const s=window.speechSynthesis,u=new SpeechSynthesisUtterance(text),v=s.getVoices().filter(v=>/^en/i.test(v.lang));if(voice==="cut"||s.pending)s.cancel();if(v.length)u.voice=v.find(v=>v.localService&&/US/i.test(v.lang))||v.find(v=>v.localService)||v[0];u.lang="en-US";u.rate=1.12;s.speak(u)}catch(e){}}}
  function frame(paused){if(el&&until&&!paused&&performance.now()>until){el.classList.remove("on");until=0}}
  const skipped=()=>{blind=true;drive=null;lastPre="";hush()};                       // des actions n'ont pas été montrées : plus de totaux par joueur, ils seraient faux
  const hush=()=>{if(el)el.classList.remove("on");until=0;try{window.speechSynthesis&&window.speechSynthesis.cancel()}catch(e){}};
  const lead=(p,s)=>{const a=s[p.offense],b=s[p.defense];return a===b?`tied at ${a}`:a>b?`up ${a} to ${b}`:`down ${b} to ${a}`};

  /* avant le snap : seulement quand la situation le mérite */
  function before(p){if(!p.down||!p.dist||!p.yard||lastPre===p.offense+p.down+p.yard+p.q)return;lastPre=p.offense+p.down+p.yard+p.q;const s=p.before||p.score,goal=p.dist>=100-p.yard,late=(p.q===4||p.q===2)&&p.clock<=120;
    if(p.down===4)return say(pick("4",["Fourth down. They are staying on the field.",`Fourth and ${goal?"goal":p.dist}. Everything on this one.`]));
    if(late&&s&&Math.abs(s[p.offense]-s[p.defense])<=8)return say(pick("late",[`${p.offense} ${lead(p,s)}, under two minutes to play.`,`Clock is the enemy now. ${p.offense} ${lead(p,s)}.`]));
    if(goal)return say(pick("goal",[`${ord(p.down)[0].toUpperCase()+ord(p.down).slice(1)} and goal from the ${100-p.yard}.`,`${100-p.yard} yards from the end zone for ${p.offense}.`]));
    if(p.down===3)return say(p.dist>=8?pick("3l",[`Third and long. ${p.offense} need ${p.dist}.`,`Third and ${p.dist}: the pass rush can pin its ears back.`,`A long third down, ${yds(p.dist)} to go.`]):p.dist<=2?pick("3s",[`Third and short. Run or pass?`,`They need ${yds(p.dist)} to keep the drive going.`]):pick("3m",[`Third and ${p.dist} from ${spot(p)}.`,`Big third down here, ${p.dist} to go.`]));
    if(p.yard>=80&&p.down===1)return say(pick("rz",[`${p.offense} are in the red zone.`,`First down inside the 20 for ${p.offense}.`]))}

  /* pendant l'action : le lancer, la réception, la percée. bump(t) dit si l'instant t vient de passer */
  function during(p,bump){if(!p.trace||p.replay)return;flagged(p,bump);const fu=mark(p,"fumble"),fr=mark(p,"fumble_recovery");if(fu&&bump(fu.t+.05))say(pick("fum",["FUMBLE! The ball is loose!","The ball is out!","He lost it! Loose ball!"]),1.4,"cut");if(fr&&!mark(p,"pile")&&bump(fr.t+.25))say(`${name(p,fr)||p.defense} ${pick("scp",["scoops it up and he's running!","picks it up on the run!"])}`,1.6,"cut");const th=mark(p,"throw"),got=mark(p,"catch"),int=mark(p,"interception"),ho=mark(p,"handoff"),scr=mark(p,"scramble"),blk=mark(p,"block"),qb=byLetter(p,"Q");
    if(p.trace.scene==="kick"){const k=mark(p,"kick");if(k&&bump(k.t)&&p.type==="field_goal")say(pick("fg",["The kick is up...","It's on its way..."]),1.6);return}
    if(p.type==="kickoff"||p.type==="punt"){const k=mark(p,"kick");if(k&&bump(k.t+.3))say(p.type==="punt"?pick("pu",["The punt is away.","A high punt.","They kick it away."]):pick("ko",["And the kick is away.","Here is the kickoff.","The ball is in the air."]),1.8);return}
    if(th&&bump(th.t+.08)&&qb){const land=got||int||mark(p,"incomplete","breakup","drop"),far=(land?land.t:th.t)-th.t>1.55;say(far?pick("deep",[`${qb} goes deep...`,`${qb} lets it fly...`,`${qb} is looking for the big one...`]):pick("thr",[`${qb} throws...`,`${qb} gets it out...`,`${qb} fires...`,`${qb} pulls the trigger...`,`Here is the pass from ${qb}...`]),1.6,far?"cut":false)}
    if(got&&bump(got.t+.08)){const w=name(p,got);if(w)say(pick("got",[`Caught by ${w}!`,`${w} has it!`,`${w} makes the catch.`,`Complete to ${w}.`]),1.8,p.hl||p.first?"cut":false)}
    if(int&&bump(int.t+.05))say(pick("int",["Picked off!","It's intercepted!",`${name(p,int)||"The defense"} steps in front of it!`]),2.4,"cut");
    if(ho&&bump(ho.t+.1)){const w=name(p,ho);if(w)say(pick("run",[`Handoff to ${w}.`,`${w} takes it.`,`${w} looks for a hole.`,`They give it to ${w}.`]),1.6,false)}
    if(scr&&bump(scr.t+.1)&&qb)say(pick("scr",[`${qb} takes off!`,`Nobody open, ${qb} runs.`]),1.8,"cut");
    const T=p.trace.frames.length*p.trace.dt;if(p.hl==="td"&&T>4&&bump(T-1.1)&&(p.yards||0)>=20)say(pick("gone",["Nobody is going to catch him!","He could go all the way!","There is only grass ahead!"]),1.6,"cut")}

  const flagged=(p,bump)=>{const f=mark(p,"flag");if(f&&p.trace.scene==="foul"&&bump(f.t+.1))say(pick("flag",["There is a flag down!","Flag on the field.","The official saw something."]),1.8,"cut")};
  const who=p=>{const m=mark(p,"catch","interception")||mark(p,"handoff");return name(p,m)||(p.type==="scramble"||mark(p,"scramble")?byLetter(p,"Q"):"")};
  /* après l'action : le fait, puis un chiffre quand il y en a un qui vaut la peine */
  function after(p){if(p.replay)return;const w=who(p),qb=byLetter(p,"Q"),y=p.yards||0,run=p.type==="run"||p.type==="scramble",pass=p.type==="pass",sc=p.score,s=sc&&p.before&&sc[p.offense]!==p.before[p.offense]?` ${p.offense} ${sc[p.offense]}, ${p.defense} ${sc[p.defense]}.`:"";
    const T=n=>tally[n]=tally[n]||{car:0,ry:0,rec:0,cy:0,td:0,sk:0},D=teams[p.offense]=teams[p.offense]||{n:0,y:0};let extra="",big=false;
    if(!drive||drive.o!==p.offense||p.down===0)drive={o:p.offense,n:0,y:0,p0:p.yard};
    if(run||pass||p.type==="sack"){drive.n++;drive.y+=y;D.n++;D.y+=y}
    if(w&&run&&p.result!=="fumble"){const a=T(w);a.car++;a.ry+=y;if(p.hl==="td")a.td++;if(a.ry>=50&&a.ry-y<50)extra=`${w} is over 50 yards on the ground.`;else if(a.ry>=100&&a.ry-y<100)extra=`That is a 100-yard day for ${w}!`;else if(a.car>=10&&a.car%5===0)extra=`${a.car} carries for ${w}, ${a.ry} yards.`}
    if(w&&pass&&p.result!=="incomplete"&&!mark(p,"interception")){const a=T(w);a.rec++;a.cy+=y;if(p.hl==="td")a.td++;if(a.cy>=100&&a.cy-y<100)extra=`${w} goes over 100 receiving yards!`;else if(a.rec>=4)extra=pick("rec",[`His ${count(a.rec)} catch today.`,`${a.rec} catches now for ${w}.`])}
    const long=drive.n>=9&&p.hl==="td"?` ${drive.n} plays on that drive.`:"";let text="";
    const rec=mark(p,"fumble_recovery"),rk=name(p,rec);
    if(p.hl==="td"&&p.result==="fumble"){big=true;text=pick("sas",[`Scoop and score! ${rk||p.defense} takes it all the way!`,`${rk||p.defense} picks up the loose ball and nobody catches him! Touchdown!`])+(sc?` ${p.defense} ${sc[p.defense]}, ${p.offense} ${sc[p.offense]}.`:"")}
    else if(p.hl==="td"&&p.result==="interception"){big=true;const k=name(p,mark(p,"interception"));text=pick("six",[`Pick six! ${k||p.defense} takes it all the way!`,`Intercepted and returned for a touchdown by ${k||p.defense}!`])+(sc?` ${p.defense} ${sc[p.defense]}, ${p.offense} ${sc[p.offense]}.`:"")}
    else if(p.hl==="td"){big=true;text=pick("td",[`Touchdown, ${p.offense}!`,`${w||p.offense} in for the touchdown!`,`He's in! Touchdown ${p.offense}!`])+(!blind&&w&&tally[w]&&tally[w].td>1?` His ${count(tally[w].td)} of the day.`:long)+s}
    else if(p.type==="field_goal")text=p.result==="good"?pick("fgg",["It's good.","Right down the middle."])+s:pick("fgn",["No good! That is a big miss.","He pushed it! No good."]);
    else if(p.type==="extra_point")text=p.result==="good"?"Extra point is good."+s:"He missed the extra point!";
    else if(p.type==="two_point")text=p.result==="good"?"They get the two points!"+s:"The two-point try fails.";
    else if(p.result==="safety")text="Safety! Two points for the defense."+s;
    else if(p.hl==="turnover"){big=true;text=mark(p,"interception")?pick("tint",[y>=12?`${yds(y)} on the return, and ${p.defense} take over.`:`A turnover, and ${p.defense} take over.`,`${qb||"The quarterback"} would love to have that one back.`]):pick("tfum",rk?[`${rk} comes out of the pile with it! ${p.defense} ball!`,`Recovered by ${rk}, and ${p.defense} take over!`,`${name(p,mark(p,"fumble"))||"He"} loses it, and ${rk} is there!`]:[`The ball is out! ${p.defense} have it!`,`Fumble, recovered by ${p.defense}!`])}
    else if(p.type==="sack"){big=true;const k=name(p,mark(p,"sack"));if(k){const a=T(k);a.sk++;extra=a.sk>1?`That is sack number ${a.sk} for ${k}.`:""}text=pick("sk",[`${k||"The rush"} gets home! Loss of ${Math.abs(y)}.`,`${qb||"The quarterback"} goes down, sacked${k?" by "+k:""}.`,`No time at all for ${qb||"the quarterback"}!`])}
    else if(p.down===4&&(run||pass)&&!p.first)text=`Stopped! Turnover on downs, ${p.defense} ball.`;
    else if(p.type==="penalty"){const f=(p.foul||{}).id,m=mark(p,"foul","flag"),k=name(p,m),n=(p.foul||{}).name;text=f==="holding"?pick("hold",[`Holding on ${k||"the offense"}. That one comes back.`,`${k||"He"} got caught holding, ten yards.`]):f==="roughing"?`Roughing the passer! ${k||"The rusher"} was late.`:f==="facemask"?`${k||"He"} had a hand on the facemask, fifteen yards.`:n?`${n}${k?" on "+k:""}, ${Math.abs(y)} yards.`:pick("pen",["There is a flag on the play.","Flag down, and it will cost them."])}
    else if(p.type==="punt")text=p.result==="blocked"?"It's blocked!":p.result==="touchback"?"Into the end zone for a touchback.":p.result==="fair_catch"?"Fair catch.":"";
    else if(p.type==="kickoff")text=p.result==="touchback"?"Touchback.":"";
    else if(pass&&p.result==="incomplete")text=mark(p,"breakup")?pick("bu",[`Broken up by ${name(p,mark(p,"breakup"))||"the defense"}!`,"Great coverage, the ball is knocked away.",`${name(p,mark(p,"breakup"))||"The corner"} gets a hand on it.`]):mark(p,"drop")?pick("dr",[`${name(p,mark(p,"drop"))||"He"} drops it! That one hit him in the hands.`,"Right in his hands, and he drops it.",`${name(p,mark(p,"drop"))||"The receiver"} will want that one back.`,"Dropped! The throw was there."]):mark(p,"throwaway")?pick("ta",["He throws it away. Smart.","Nothing there, so he gets rid of it."]):pick("inc",["Incomplete.","Just out of reach.","They could not connect."]);
    else if(pass&&p.spec){big=true;const k=w||p.offense;text=pick("sp"+p.spec,{one:[`One hand! ${k} pulls it in with one hand!`,`Oh my! ${k} snags it one-handed!`],moss:[`${k} goes up over the defender and takes it away!`,`Up on the ladder! ${k} wins that one in the air!`],dive:[`Full stretch! ${k} lays out and holds on!`,`A diving catch by ${k}!`],toe:[`He got both feet in! What control by ${k}!`,`Toes down on the sideline! ${k} makes it count!`]}[p.spec])+` ${yds(y)}.`}
    else if(run||pass){if(y>=20){big=true;text=pick("big",[`What a play! ${yds(y)}!`,`${w||p.offense} breaks a big one, ${yds(y)}!`,`${yds(y)}! The defense lost him.`])}else if(p.first)text=pick("fd",[`First down, ${p.offense}.`,`${yds(y)}, and that moves the chains.`,`Enough for the first down.`,`${w||p.offense} past the marker.`,`Fresh set of downs for ${p.offense}.`]);
      else if(p.down===3)text=pick("3n",[`Short of the marker. ${p.defense} get the stop.`,"They come up short on third down.",`A big stop by ${p.defense}.`]);else if(y<0)text=pick("neg",[`Loss of ${Math.abs(y)}.`,`${p.defense} blow it up in the backfield.`]);else if(y<=2)text=pick("sh",["Not much there.",`Nowhere to go. ${y?yds(y):"No gain"}.`,"The defense closes fast.","Stuffed at the line.",`${p.defense} were all over that one.`]);else text=pick("ok",[`A gain of ${y}.`,`${yds(y)} for ${w||p.offense}.`,`Picks up ${y}.`])}
    if(!blind&&big&&(p.hl==="td"||p.hl==="turnover"))text+=nickOf(p,p.result==="fumble"?rec:p.result==="interception"?mark(p,"interception"):mark(p,"catch")||mark(p,"handoff"));
    if(blind)extra="";if(text)say(text+(extra?" "+extra:""),big?4.2:0,big?"cut":text.length>18||!!extra)}

  /* le surnom, une fois par joueur et par match, quand il vient de marquer ou de prendre le ballon */
  const called=new Set(),nickOf=(p,m)=>{const id=m&&m.player,n=id&&typeof BCAST!=="undefined"&&BCAST.nick(id);if(!n||called.has(id))return"";called.add(id);return pick("nick",[` They call him “${n}”.`,` “${n}” strikes again.`,` That is why they call him “${n}”.`])};
  function half(l){const s=l.score,[a,b]=[l.home,l.away],h=s[a]===s[b]?`All square at ${s[a]} at the half.`:`${s[a]>s[b]?a:b} lead ${Math.max(s[a],s[b])} to ${Math.min(s[a],s[b])} at the half.`;say(h+" "+pick("half",["Here comes the band.","Time for the marching band."]),6,"cut")}
  return{mount,skipped,frame,before,during,after,half,say,hush,surname,get mode(){return mode},set(m){mode=m;try{localStorage.setItem("gd_talk",m)}catch(e){}if(m!=="voice")try{window.speechSynthesis&&window.speechSynthesis.cancel()}catch(e){}if(m==="off")hush()}}})();
