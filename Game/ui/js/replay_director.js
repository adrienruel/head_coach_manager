/* ---------- replay 3D : le réalisateur des ralentis ----------
   plan(q, p) : les plans d'un ralenti, dans l'ordre (deux au plus). q : l'action préparée par replay3d.js, p : l'action du match.
   Un plan : {k: caméra, who: joueur suivi, a, b: début et fin dans l'action, key: l'instant qui compte (au plus lent), v: vitesse}. Les caméras sont dans replay3d.js (shotCam). */
const RDIR=(()=>{
  const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
  /* vitesse à l'instant t : on ralentit encore autour du moment clé */
  const speed=(s,t)=>s.v*(Math.abs(t-s.key)<.38?.5:1);
  const secs=s=>{let n=0;for(let t=s.a;t<s.b;n+=.05)t+=.05*speed(s,t);return n};
  /* mérite un ralenti sans qu'on le demande ? 2 : toujours ; 1 : de temps en temps ; 0 : non */
  function worth(p){if(!p||!p.trace||p.replay)return 0;if(p.hl==="td"||p.hl==="turnover"||p.trace.scene==="foul"||p.spec&&p.spec!=="toe")return 2;
    if(p.trace.scene==="kick")return p.type==="field_goal"&&p.q>=4&&p.clock<=120?2:p.result==="blocked"?2:0;
    return p.hl==="sack"&&p.down>=3||["run","pass","scramble"].includes(p.type)&&(p.yards||0)>=25?1:0}
  function plan(q,p){
    const out=[],T=q.T,end=q.end,add=(k,who,key,before,after,v)=>{if(who<0&&k!=="sky"&&k!=="post")return;const a=clamp(key-before,-.2,T),b=clamp(key+after,a+.4,end+1.2);out.push({k,who,key:clamp(key,a,b),a,b,v})};
    const got=q.got&&q.got.t,gotWho=q.reach.length?q.reach[0]:q.last,star=q.last>=0?q.last:q.final,pass=!!(q.th&&got);
    if(q.place){if(q.kick)add("post",q.kk,q.kick.t+.2,.9,Math.max(1.3,end-q.kick.t-.1),.75);return out}
    if(q.fum){add("side",q.fum.who,q.fum.t,1.1,1.1,.9);add("low",q.fum.who,q.fum.t,.45,.7,.5);return out}
    if(q.how==="touchdown"){
      if(pass&&end-got<1.4){add("qb",q.passer,got,1.6,.35,.95);add("low",gotWho,got,.5,Math.min(.9,end-got+.4),.5)}
      else{add(q.ret||end-(got||0)>5?"sky":"side",star,end-.6,q.ret?3.6:2.2,.7,1.1);add("goal",star,end,.9,.6,.55)}return out}
    if(pass&&q.got.type==="interception"){add("qb",q.passer,got,1.6,.4,.95);add("low",gotWho,got,.5,.8,.48);return out}
    if(pass&&p.spec){add("qb",q.passer,got,1.5,.3,.95);add("low",gotWho,got,.55,.6,.4);return out}
    if(p.type==="sack"||p.hl==="sack"){const t=q.contact?q.contact.t:end;add("sky",q.qb,t,1.8,.3,1);add("low",q.final>=0?q.final:q.qb,t,.5,.7,.5);return out}
    if(pass&&end-got<2)add("qb",q.passer,got,1.6,.35,.95);else add("side",star,end-1.2,2,.8,1.1);
    const t=q.contact?q.contact.t:end;add("low",star,t,.5,.7,.55);return out}
  return{plan,speed,secs,worth}})();
