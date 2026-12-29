/* Duels de ligne et gestes du porteur dans le moteur 3D. Rien ne change le résultat : on lit la trace (duels engagés, qui domine, qui se dégage, style du porteur) et on choisit la pose.
   Conventions des poses : L / G jambes gauche et droite [cuisse, genou], aL / aR bras [épaule, coude], oL / oR écart des bras, lean buste, yaw torsion, hx tête, bodyX / bodyY / bodyZ corps entier. */
const RMOV=(()=>{
  const PI=Math.PI,clamp=(x,a,b)=>x<a?a:x>b?b:x,mix=(a,b,u)=>a+(b-a)*u,sm=(a,b,x)=>{const u=clamp((x-a)/(b-a),0,1);return u*u*(3-2*u)};
  const hash=s=>{let h=7;for(const c of String(s))h=(h*31+c.charCodeAt(0))>>>0;return h};
  const api={on:true,PANCAKE:17};
  /* duels de la trace : {b, d, t0, t1, e (> 0 : le bloqueur domine), shed} ; q.du[i][k] : le duel du joueur i à l'image k. Un ancien replay n'en a pas : la pose d'avant suffit */
  api.plan=(q,tr,busy)=>{
    q.duels=[];q.du=[];q.pan=null;if(!api.on||!tr.duels)return;
    q.duels=tr.duels.map(([b,d,t0,t1,e,s])=>({b,d,t0,t1:t1==null?q.T+9:t1,open:t1==null,e,a:clamp(e/16,-1,1),shed:!!s,h:hash(q.p.id+"|"+b+"|"+d)})).filter(x=>q.pos[x.b]&&q.pos[x.d]);
    q.duels.forEach((x,n)=>{for(let k=Math.ceil(x.t0/q.dt-1e-6);k<q.n&&k*q.dt<=x.t1+1e-6;k++){if(!q.du[x.b])q.du[x.b]=[];if(!q.du[x.d])q.du[x.d]=[];q.du[x.b][k]=n;q.du[x.d][k]=n}});
    /* pancake : un bloqueur qui écrase son homme jusqu'au bout finit par le coucher ; un au plus par action, et pas à toutes */
    const run=!!q.ho||q.p.type==="run",c=q.duels.filter(x=>run&&!q.scene&&x.open&&x.e>=api.PANCAKE&&q.end-x.t0>1.1&&!busy(x.b)&&!busy(x.d)).sort((a,b)=>b.e-a.e)[0];
    if(c&&(c.e>=30||hash(q.p.id+"|pan")%3===0))q.pan={t:Math.max(c.t0+.7,q.end-1.0),b:c.b,d:c.d}};
  api.mate=(q,i,k)=>{const n=q.du[i]&&q.du[i][k];if(n===undefined)return -1;const x=q.duels[n];return x.b===i?x.d:x.b};
  /* pose d'un joueur engagé. P : la pose en cours, modifiée sur place */
  api.duel=(q,i,t,P)=>{
    const to=(p,b,c)=>{p[0]=mix(p[0],b[0],c);p[1]=mix(p[1],b[1],c)},end=q.end+.35;
    for(const x of q.duels){if(x.b!==i&&x.d!==i||t<x.t0-.12||t>x.t1+.6)continue;
      const blk=x.b===i,mine=blk?x.a:-x.a,c=sm(x.t0-.12,x.t0+.12,t)*(1-sm(x.t1-.02,x.t1+.16,t))*(1-sm(end,end+.3,t)),w=t*(7.5+2.5*Math.abs(mine))+x.h%7,S=Math.sin(w),C=Math.cos(w),push=Math.max(0,mine),lose=Math.max(0,-mine),jolt=sm(x.t0-.1,x.t0+.02,t)*(1-sm(x.t0+.05,x.t0+.3,t));
      if(c>0){
        /* le choc, puis les mains : celles du bloqueur dedans sur le plastron, celles du défenseur dehors sur les épaules ; ça tire et ça pousse */
        const tug=.10*S;
        if(blk){to(P.aL,[-1.38-tug,-.42+tug],c);to(P.aR,[-1.38+tug,-.42-tug],c);P.oL=mix(P.oL,-.10,c);P.oR=mix(P.oR,-.10,c)}
        else{to(P.aL,[-1.62+tug,-.30-tug],c);to(P.aR,[-1.62-tug,-.30+tug],c);P.oL=mix(P.oL,.30,c);P.oR=mix(P.oR,.30,c)}
        /* celui qui gagne est bas et pousse sur ses jambes, celui qui recule se redresse et freine des talons */
        P.lean=mix(P.lean,.42+.30*push-.50*lose+.05*C*(1-lose)+.12*jolt,c);P.hx=mix(P.hx,-.34-.10*push+.20*lose,c);P.yaw=mix(P.yaw,.13*S*(1-.5*push),c);P.bodyZ+=.05*Math.sin(w*.5)*c;
        to(P.L,[-.50-.42*S*(1-.6*lose)+.10*lose,1.02+.32*C-.45*lose],c);to(P.G,[-.42+.42*S*(1-.6*lose)-.30*lose,1.02-.32*C-.35*lose],c)}
      if(x.shed&&t>x.t1-.34){
        const g=sm(x.t1-.32,x.t1-.06,t)*(1-sm(x.t1+.16,x.t1+.46,t)),side=x.h%2;
        if(g>0&&!blk){const a=side?P.aL:P.aR,o=side?P.aR:P.aL,s=side?1:-1;                 // il se dégage : le bras par-dessus (swim) ou par-dessous (rip), l'épaule passe
          if(x.h%3){const u=sm(x.t1-.30,x.t1+.12,t);to(a,[mix(-2.95,-1.0,u),mix(-.7,-.15,u)],g)}else{const u=sm(x.t1-.26,x.t1+.10,t);to(a,[mix(.15,-2.35,u),mix(-1.5,-.55,u)],g)}
          to(o,[-1.05,-.9],g);P.yaw=mix(P.yaw,-s*.55,g);P.bodyZ+=s*.16*g;P.lean=mix(P.lean,.50,g)}
        const f=sm(x.t1-.04,x.t1+.14,t)*(1-sm(x.t1+.28,x.t1+.58,t));
        if(f>0&&blk){P.lean=mix(P.lean,.95,f);to(P.aL,[-1.9,-.12],f);to(P.aR,[-1.9,-.12],f);P.oL=mix(P.oL,.15,f);P.oR=mix(P.oR,.15,f);to(P.L,[-1.0,.75],f);to(P.G,[.55,.55],f);P.hx=mix(P.hx,-.5,f)}}}      // battu : il part en avant, les mains dans le vide
    const p=q.pan;if(p&&(i===p.b||i===p.d)&&t>p.t-.2){
      const c=sm(p.t-.06,p.t+.34,t),h=Math.sin(clamp((t-p.t+.06)/.42,0,1)*PI),me=i===p.d;P.fall=me?{c,dir:-1,low:.16*h}:{c:sm(p.t+.05,p.t+.44,t)*.95,dir:1,low:.24};P.lean*=1-c*.8;P.freeze=p.t;
      if(me){to(P.aL,[-2.2,-.4],c);to(P.aR,[-1.9,-.5],c);P.oL=mix(P.oL,1.0,c);P.oR=mix(P.oR,1.0,c);to(P.L,[-1.0,.75],c);to(P.G,[-.45,.7],c);P.hx=mix(P.hx,.3,c)}
      else{to(P.aL,[-1.5,-.5],c);to(P.aR,[-1.5,-.5],c);to(P.L,[-.1,.35],c);to(P.G,[.15,.5],c);P.hx=mix(P.hx,-.45,c)}}
    return P};
  /* hinge : le pied intérieur se pose, puis le corps s'ouvre et recule, mains prêtes. Wrong arm : il plonge l'épaule extérieure sous le bloqueur, le bras passe par-dessous. s : le côté, en x */
  api.tech=(q,i,t,P)=>{if(!api.on)return P;const to=(p,b,c)=>{p[0]=mix(p[0],b[0],c);p[1]=mix(p[1],b[1],c)},h=q.hinge[i],r=q.rip[i],duel=q.duels.find(x=>x.b===i),cut=duel?1-sm(duel.t0-.15,duel.t0+.08,t):1;
    if(h){const a=sm(h.t,h.t+.12,t)*(1-sm(h.t+.24,h.t+.38,t)),b=sm(h.t+.26,h.t+.46,t)*(1-sm(h.end+.1,h.end+.4,t))*cut,l=h.s>0;
      if(a>0){to(l?P.G:P.L,[-.75,.85],a);to(l?P.L:P.G,[.10,.70],a);P.lean=mix(P.lean,.45,a);to(P.aL,[-1.0,-.9],a);to(P.aR,[-1.0,-.9],a)}
      if(b>0){const S=Math.sin(t*11);P.lean=mix(P.lean,.30,b);P.hx=mix(P.hx,-.25,b);to(P.L,[-.55-.22*S,1.0],b);to(P.G,[-.55+.22*S,1.0],b);P.oL=mix(P.oL,.30,b);P.oR=mix(P.oR,.30,b);to(P.aL,[-1.25,-.75],b);to(P.aR,[-1.25,-.75],b)}}
    if(r){const c=sm(r.t-.05,r.t+.18,t)*(1-sm(r.t+.50,r.t+.80,t));if(c>0){const l=r.s>0,out=l?P.aL:P.aR,inn=l?P.aR:P.aL,u=sm(r.t,r.t+.32,t);          // il fait face à l'attaque : son bras gauche est du côté des x positifs
      P.lean=mix(P.lean,.88,c);P.yaw=mix(P.yaw,-r.s*.75,c);P.hx=mix(P.hx,-.45,c);to(out,[mix(.25,-2.05,u),mix(-1.3,-.35,u)],c);to(inn,[-.35,-1.25],c);to(l?P.L:P.G,[-1.15,1.25],c);to(l?P.G:P.L,[.25,.85],c);P.bodyZ+=-r.s*.10*c}}
    return P};
  /* geste du porteur sur un plaquage manqué, selon son style (power : l'épaule et le bras tendu ; shifty : crochet, tour sur lui-même, saut) ; fr : le défenseur est-il devant lui ? */
  api.beat=(style,fr,fast,h)=>{const front=fr>.55;
    if(!api.on||!style)return front?(fast&&h%4===0?"hurdle":h%4<3?"truck":"stiff"):h%3===0?"spin":"stiff";
    if(style==="power")return front?(h%4<3?"truck":"stiff"):"stiff";
    return front?["juke","spin",fast?"hurdle":"juke"][h%3]:h%2?"juke":"spin"};
  /* crochets : là où sa course casse d'un coup avec un défenseur tout près ; le bras tendu avant un plaquage de côté dont il a quand même tiré des yards */
  api.moves=(q)=>{if(!api.on)return;const n=q.n,dt=q.dt,s=Math.max(2,Math.round(.25/dt));let last=-9;
    if(q.jab){                                                                       // counter : le pas d'appel du back, planté là où sa course repart de l'autre côté
      const c=q.pl.findIndex(x=>x.i===q.jab.player);if(c>=0){const P=q.pos[c],k0=clamp(Math.round(q.jab.plant/dt),1,n-3),sd=q.jab.side;let k=k0;
        for(let j=k0;j<Math.min(n-2,k0+Math.round(.4/dt));j++)if((P[j][0]-P[k][0])*-sd>0)k=j;                                   // le point le plus loin à l'opposé du jeu
        const a=[P[k][0]-P[Math.max(0,k-s)][0],P[k][1]-P[Math.max(0,k-s)][1]],e=Math.min(n-1,k+s),b=[P[e][0]-P[k][0],P[e][1]-P[k][1]];
        q.moves.push({t:k*dt,p:c,how:"juke",spin:false,side:a[1]*b[0]-a[0]*b[1]>0?-1:1,cut:1,big:1})}}
    for(let k=s;k<n-s;k++){const c=q.h[k],t=k*dt;if(c<0||c===q.passer||q.h[k-s]!==c||q.h[k+s]!==c||t-last<.95||t>q.end-.35||q.moves.some(m=>Math.abs(m.t-t)<.7)||q.mesh&&Math.abs(t-q.mesh.t)<.5)continue;
      const P=q.pos[c],a=[P[k][0]-P[k-s][0],P[k][1]-P[k-s][1]],b=[P[k+s][0]-P[k][0],P[k+s][1]-P[k][1]],la=Math.hypot(...a),lb=Math.hypot(...b);if(la<s*dt*3||lb<s*dt*2.2)continue;
      const x=a[1]*b[0]-a[0]*b[1],turn=Math.atan2(Math.abs(x),a[0]*b[0]+a[1]*b[1]);if(turn<(q.pl[c].s==="power"?.85:.55))continue;
      let d=9;for(let j=0;j<q.N;j++)if(q.pl[j].t!==q.pl[c].t)d=Math.min(d,Math.hypot(q.pos[j][k][0]-P[k][0],q.pos[j][k][1]-P[k][1]));if(d>4.5)continue;
      q.moves.push({t,p:c,how:"juke",spin:false,side:x>0?-1:1,cut:1});last=t}
    const ct=q.ct;if(ct&&(ct.how==="side"||ct.how==="wrap"&&q.pl[q.final].s==="power")&&ct.push>=.6&&q.pl[q.final].s!=="shifty"&&!q.moves.some(m=>Math.abs(m.t-ct.t)<.7)){const k=clamp(Math.round(ct.t/dt),2,n-1),c=q.final,v=[q.pos[c][k][0]-q.pos[c][k-2][0],q.pos[c][k][1]-q.pos[c][k-2][1]],dx=q.pos[q.tk][k][0]-q.pos[c][k][0],dz=q.pos[q.tk][k][1]-q.pos[c][k][1];
      q.moves.push({t:ct.t-.16,p:c,how:"stiff",spin:false,side:v[1]*dx-v[0]*dz>0?1:-1})}};
  /* crochet : il plante le pied côté défenseur, le corps bascule de l'autre côté, puis il repart */
  api.juke=(m,t,P)=>{const to=(p,b,c)=>{p[0]=mix(p[0],b[0],c);p[1]=mix(p[1],b[1],c)},g=(m.big?1.3:1)*sm(m.t-(m.big?.40:.30),m.t-.06,t)*(1-sm(m.t+(m.big?.08:.02),m.t+(m.big?.30:.22),t)),r=sm(m.t+.0,m.t+.16,t)*(1-sm(m.t+.24,m.t+.48,t)),l=m.side>0,pl=l?P.L:P.G,fr=l?P.G:P.L;
    if(g>0){to(pl,[-.18,.55],g);to(fr,[-.95,1.25],g);P.bodyZ+=m.side*.30*g;P.yaw=mix(P.yaw,m.side*.42,g);P.lean=mix(P.lean,.34,g);P.hx=mix(P.hx,-.2,g);to(P.aL,[-.5,-1.1],g);P.oL=mix(P.oL,.75,g)}
    if(r>0){P.bodyZ+=m.side*.12*r;P.yaw=mix(P.yaw,-m.side*.35,r);P.lean=mix(P.lean,.52,r);to(pl,[.55,.35],r);to(fr,[-1.0,1.0],r)}};
  return api})();
