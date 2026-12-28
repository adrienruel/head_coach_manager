/* ---------- replay 3D : petites scènes entre deux actions ----------
   duo    deux joueurs face à face au centre du terrain, avant le coup d'envoi
   hero   un joueur seul (retour de blessure, joueur du match)
   react  le banc et le coach après un gros moment : la joie d'un côté, la grimace de l'autre
   family quelqu'un qui compte pour un joueur, au premier rang, avec sa pancarte
   shake  la poignée de main des deux coachs à la fin
   title  le trophée, les confettis et toute l'équipe
   injury un joueur blessé : sobre, selon la gravité et la zone touchée, qui est marquée en rouge
   Les figurines n'existent que le temps de la scène. Rien ne touche au match. h : ce que le moteur prête (rig, limbs, kits, coachs, mix, sm, canvas). */
const RSCENE=(()=>{
  const PI=Math.PI,KINDS=["duo","hero","react","family","shake","title","mvp","injury"],rnd=(i,k=1)=>{const x=Math.sin(i*127.1+k*311.7)*43758.5;return x-Math.floor(x)};
  const CROSS=[-.62,.10,-1.42,1.05,1],UP=[-2.75,.62,-.18,0,1],CALM=[-.05,.22,-.35,0,1],HEAD=[-2.55,.35,-2.0,.55,1],CLAP=s=>[-1.05,-.02+.10*s,-1.05,-.35+.35*s,1],FIST=[-2.75,.58,-.30,0,1],HOLD=[-.95,-.05,-1.15,-.12,1];
  const RANK=["O","D","L","W","T","C","S","R"];
  function make(T,S,scene,h){
    const {mix,sm,V}=h;let cur=null,u=0,A=[],X=[];
    const man=(x,num,kit,i,type,at,rot)=>{const r=h.rig(x,num,kit,i,type);r.root.position.set(at[0],at[2]||0,at[1]);r.root.rotation.y=rot;const a={r,i,at,rot,ph:rnd(i)*6};A.push(a);return a};
    const add=o=>{scene.add(o);X.push(o);return o};
    const stand=(a,L,G,o)=>{h.limbs(a.r,0,0,L,G,o);const y=a.at[2]||0;a.r.root.position.y=y};
    const look=(a,x,y)=>a.r.head.rotation.set(x||0,y||0,0);
    /* pancarte ou panneau : un canvas à plat */
    function board(w,hh,px,draw){const cv=document.createElement("canvas");cv.width=px;cv.height=Math.round(px*hh/w);draw(cv.getContext("2d"),cv.width,cv.height);const t=new T.CanvasTexture(cv);t.encoding=T.sRGBEncoding;t.anisotropy=4;const m=new T.Mesh(new T.PlaneGeometry(w,hh),new T.MeshBasicMaterial({map:t,side:T.DoubleSide,toneMapped:false}));m.userData.own=1;return m}
    function trophy(){const g=new T.Group(),M=new T.MeshStandardMaterial({color:0xdfe4ea,metalness:.35,roughness:.28,emissive:0x59606a}),add=(ge,p,s,r)=>{const m=new T.Mesh(ge,M);m.position.set(...p);if(s)m.scale.set(...s);if(r)m.rotation.set(...r);m.castShadow=true;m.userData.own=1;g.add(m)};
      add(new T.CylinderGeometry(.05,.15,.42,3),[0,.21,0]);add(new T.SphereGeometry(.13,18,12),[0,.52,0],[.85,.85,1.55],[-.5,0,0]);return g}
    function confetti(cols){const n=520,g=new T.PlaneGeometry(.10,.17),m=new T.InstancedMesh(g,new T.MeshBasicMaterial({side:T.DoubleSide}),n),c=new T.Color();m.frustumCulled=false;m.userData.own=1;for(let i=0;i<n;i++)m.setColorAt(i,c.set(cols[i%cols.length]));m.userData.o=new T.Object3D();return add(m)}
    /* le trophée du meilleur joueur : un ballon doré debout sur un socle gravé */
    function prize(){const g=new T.Group();part(g,new T.BoxGeometry(.26,.12,.26),0x20242c,[0,.06,0]);const gold=(ge,p,sc)=>{const m=part(g,ge,0xe8b93c,p);m.material.metalness=.35;m.material.roughness=.3;m.material.emissive.set(0x5a3f08);if(sc)m.scale.set(...sc)};
      gold(new T.CylinderGeometry(.09,.11,.05,20),[0,.145,0]);gold(new T.CylinderGeometry(.03,.05,.12,12),[0,.23,0]);gold(new T.SphereGeometry(.12,18,14),[0,.45,0],[.9,1.5,.9]);return add(g)}
    /* l'estrade de la cérémonie, aux couleurs du champion */
    const UPON=.3,stage=k=>{const g=new T.Group();part(g,new T.BoxGeometry(4.2,UPON,1.9),0x1b2130,[0,UPON/2,0]);part(g,new T.BoxGeometry(4.22,.07,1.92),k.fill,[0,UPON-.07,0]);g.position.set(0,0,-49.75);return add(g)};
    /* les confettis partent d'en haut quand le trophée se lève (`u` compté depuis ce moment) */
    function rain(m,u){m.visible=u>0;if(u<=0)return;const o=m.userData.o;for(let i=0;i<m.count;i++){const fall=1.5+rnd(i,2)*1.3,H=7,d=u*fall-rnd(i,3)*H,y=d<0?-9:H-d%H;o.position.set((rnd(i,4)-.5)*20+Math.sin(u*1.4+i)*.5,y,-47.2-rnd(i,5)*13+Math.cos(u*1.1+i)*.5);o.rotation.set(u*(2+rnd(i,6)*4),i,u*(1+rnd(i,7)*3));o.updateMatrix();m.setMatrixAt(i,o.matrix)}m.instanceMatrix.needsUpdate=true}
    const coach=t=>h.coaches().find(c=>c.team===t)||h.coaches()[0];

    /* ---------- blessures ---------- : cast[0] = {part, level} (Game/injury_draw.py). Niveau 0 sonné, 1 légère, 2 sérieuse, 3 saison terminée */
    const part=(g,geo,color,p,r)=>{const m=new T.Mesh(geo,new T.MeshStandardMaterial({color,roughness:.6}));m.userData.own=1;m.position.set(...p);if(r)m.rotation.set(...r);m.castShadow=true;g.add(m);return m};
    const box=(g,size,color,p,r)=>part(g,new T.BoxGeometry(...size),color,p,r);
    function stretcher(){const g=new T.Group();box(g,[.7,.07,1.9],0xf2efe6,[0,0,0]);for(const x of[-.37,.37])box(g,[.05,.05,2.6],0x7a5232,[x,-.01,0]);return add(g)}
    function cart(){const g=new T.Group();box(g,[2.3,.34,1.2],0xf4f4f4,[0,.48,0]);box(g,[.5,.34,1.1],0xf4f4f4,[.9,.8,0]);box(g,[.9,.12,1.05],0x23262d,[-.55,.72,0]);box(g,[1.5,.08,1.25],0xd62828,[.1,2.0,0]);
      for(const x of[-.6,.85])for(const z of[-.55,.55])box(g,[.05,1.3,.05],0x9aa0a8,[x,1.34,z]);box(g,[.3,.06,.1],0xd62828,[0,.5,.63]);box(g,[.1,.06,.3],0xd62828,[0,.5,.62],[PI/2,0,0]);
      g.userData.wheels=[];for(const x of[-.75,.75])for(const z of[-.62,.62])g.userData.wheels.push(part(g,new T.CylinderGeometry(.3,.3,.2,16),0x1b1d22,[x,.3,z],[PI/2,0,0]));return add(g)}
    function mark(){const m=new T.Mesh(new T.SphereGeometry(.17,20,14),new T.MeshBasicMaterial({color:0xff2a2a,transparent:true,depthTest:false,depthWrite:false}));m.userData.own=1;m.renderOrder=9;return add(m)}
    const trainer=(at,rot,i)=>man({g:"S"},i*11+3,{fill:"#f4f4f4",trim:"#d62828",text:"#d62828"},i*5+4,"coach",at,rot);
    const lie=a=>{a.r.root.rotation.order="YXZ";a.r.root.rotation.x=-PI/2};
    const sit=(a,L,R,o)=>{h.limbs(a.r,0,0,L,R,o);for(const l of[a.r.lL,a.r.lR]){l.t.rotation.x=-1.45;l.k.rotation.x=.35}a.r.hips.position.y=.2};
    /* les mains vont à l'endroit qui fait mal */
    const REST=[-.12,.16,-.2,0,1],HOLDS={head:[REST,[-2.55,.35,-2.0,.55,1]],torso:[[-.55,-.12,-1.55,-.55,1],[-.55,-.12,-1.55,-.55,1]],arms:[[-.55,-.3,-1.5,-.8,1],[-.2,.1,-.5,0,1]],legs:[REST,[-.75,.1,-.1,0,1]],knees:[REST,[-.95,.08,-.05,0,1]]};
    const spotOf=(a,zone,v,w)=>{const r=a.r;r.root.updateMatrixWorld(true);if(zone==="head"){r.head.getWorldPosition(v);v.y+=.28}else if(zone==="torso"){r.torso.getWorldPosition(v);r.head.getWorldPosition(w);v.lerp(w,.4)}else if(zone==="arms")r.aR.f.getWorldPosition(v);
      else{r.lR.k.getWorldPosition(v);if(zone==="legs"){r.lR.t.getWorldPosition(w);v.lerp(w,.6)}}return v};

    function injury(c){const p=(c.cast||[])[0]||{},zone=HOLDS[p.part]?p.part:"legs",lvl=p.level===undefined?1:p.level,leg=zone==="legs"||zone==="knees",kit=h.kit(p.team),hurt=man({g:p.g,i:p.id},p.num,kit,p.num,lvl>=3?"bare":"player",[0,-50],0);
      Object.assign(cur,{hurt,zone,lvl,leg,v:V(0,0,0),w:V(0,0,0),dot:mark(),way:lvl>=3?(zone==="head"?"stretcher":"cart"):lvl===2&&zone==="head"?"stretcher":lvl===2&&leg?"carried":"walk",staff:[]});
      const n=cur.way==="walk"?(lvl>0?1:0):cur.way==="cart"?1:2;for(let i=0;i<n;i++)cur.staff.push(trainer([-8-i*1.5,-50],PI/2,i+1));
      if(cur.way==="stretcher"){cur.bed=stretcher();cur.bed.rotation.y=PI/2}if(cur.way==="cart")cur.cart=cart();
      if(lvl>=3)for(let i=0;i<4;i++)man({g:RANK[i*2]},(i*13+(p.num||0))%89+1,kit,i*5+2,"bare",[(i%2?1:-1)*(1.3+.55*(i>1)),-51.5-.5*(i>1)],(i%2?-1:1)*.35)}

    function hurtStep(){const a=cur.hurt,m=cur.staff,o=a.r.root.position,zone=cur.zone,way=cur.way,lvl=cur.lvl,H=HOLDS[zone],down=lvl>0?1.7:.9;
      let p=V(Math.sin(u*.06+.3)*5.4,2.0,-50+Math.cos(u*.06+.3)*5.4),l=V(0,1.0,-50),fov=38;
      const walk=(k,x,z,rot,sp,arm,lean)=>{k.r.root.position.set(x,0,z);k.r.root.rotation.y=rot;h.limbs(k.r,sp,u*5+k.ph,arm||null,arm||null,{lean:lean||0});k.r.root.position.y=0};
      a.r.root.rotation.set(0,0,0);o.set(0,0,-50);
      const hurtPose=(sp,lean)=>{h.limbs(a.r,sp,u*4.2,H[0],H[1],{lean});a.r.root.position.y=0;a.r.head.rotation.set(.22,0,zone==="head"?.12*Math.sin(u*2):0)};
      /* au sol d'abord : à genoux ou assis, les mains sur la blessure */
      const floor=()=>{sit(a,H[0],H[1],{lean:cur.leg?.3:.12});a.r.head.rotation.set(.28,0,0)};
      const come=(k,i,x,z,rot)=>{const t=sm(.2+i*.2,down+.2+i*.2,u);walk(k,mix(-8-i*1.2,x,t),z,t<1?PI/2:rot,t>0&&t<1?2.2:0,null,t<1?0:.35)};
      if(way==="walk"){if(u<down){if(lvl>0)floor();else hurtPose(0,.3);m.forEach((k,i)=>come(k,i,-.95,-49.8,PI/2))}
        else{const x=(u-down)*(lvl?.5:.75);o.set(x,0,-50);a.r.root.rotation.y=PI/2*.8;hurtPose(cur.leg?1.4:2.0,cur.leg?.14:.05);o.set(x,cur.leg?.05*Math.abs(Math.sin(u*4.2)):0,-50);if(cur.leg)a.r.root.rotation.z=.06*Math.sin(u*4.2);
          m.forEach(k=>walk(k,x-.2,-50.85,PI/2,2.0,null,0));l=V(x*.85,1.0,-50);p.x+=x*.6}}
      else if(way==="carried"){if(u<down){floor();m.forEach((k,i)=>come(k,i,i?.95:-.95,-50,i?-PI/2:PI/2))}
        else{const x=(u-down)*.42,step=Math.abs(Math.sin(u*4));a.r.root.rotation.y=PI/2*.55;h.limbs(a.r,0,0,[-.1,1.45,-.3,0,1],[-.1,1.45,-.3,0,1],{lean:.1});a.r.lR.t.rotation.x=-.45;a.r.lR.k.rotation.x=1.1;a.r.head.rotation.set(.2,0,0);o.set(x,.05*step,-50);
          m.forEach((k,i)=>walk(k,x+(i?.15:-.15),-50+(i?-.72:.72),PI/2*.8,1.6,null,.04));l=V(x*.85,1.0,-50);p.x+=x*.6}}
      else if(way==="stretcher"){const t=sm(0,1.5,u),lift=sm(2.6,3.2,u),go=Math.max(0,u-3.4)*.7,x=mix(-7,0,t)+go,y=mix(.14,.75,lift),sp=t<1&&u>0||go>0?1.9:0,on=u>2.0;
        m.forEach((k,i)=>walk(k,on?x+(i?1.5:-1.5):mix(-8,i?1.5:-1.5,sm(0,1.5,u)),-50,PI/2,on?sp:u<1.5?2.2:0,go>0||lift>0?[-.7,.1,-.4,0,1]:null,on&&lift<1?.3*(1-lift):0));
        cur.bed.position.set(on?x:x-.2,y,on?-50:-50.9);lie(a);a.r.root.rotation.y=PI/2;o.set((on?x:0)+.55,on?y+.3:.3,-50);h.limbs(a.r,0,0,REST,H[1],{});p=V(x*.6+.6,3.0,-45.2);l=V(x*.8,.6,-50)}
      else{const x=u<2.0?mix(-14,-2.6,sm(0,2.0,u)):-2.6+Math.max(0,u-3.6)*.9,on=u>2.9;cur.cart.position.set(x,0,-50.9);for(const w of cur.cart.userData.wheels)w.rotation.y=-x/.3;
        const k=m[0];k.r.root.position.set(x-.45,.5,-50.9);k.r.root.rotation.y=PI/2;sit(k,[-1.2,.15,-.4,0,1],[-1.2,.15,-.4,0,1]);
        if(on){o.set(x+.35,.55,-50.35);a.r.root.rotation.y=.15;sit(a,u>4.6?[-2.6,.45,-.3,0,1]:H[0],H[1],{lean:-.05});a.r.head.rotation.set(u>4.6?-.05:.2,0,0)}else{floor()}
        p=V(1.4+Math.max(0,x)*.5,2.7,-43.6);l=V(x*.4,.95,-50.4);fov=42}
      spotOf(a,zone,cur.v,cur.w);cur.dot.position.copy(cur.v);const beat=.5+.5*Math.sin(u*5);cur.dot.scale.setScalar(.85+.4*beat);cur.dot.material.opacity=.4+.3*beat;
      return{p,l,fov}}

    function stop(){if(!cur)return;for(const a of A)scene.remove(a.r.root);for(const o of X){scene.remove(o);o.traverse(m=>{if(m.userData.own){m.geometry.dispose();if(m.material.map)m.material.map.dispose();m.material.dispose()}})}A=[];X=[];
      if(cur.shot==="shake"||cur.shot==="title")h.coaches().forEach(c=>c.root.position.set(c.side*29.4,0,c.root.position.z));cur=null}
    function start(c){stop();cur=c;u=0;const K=c.cast||[],kit=t=>h.kit(t),k0=kit(K[0]&&K[0].team||c.coach);
      if(c.shot==="duo")K.slice(0,2).forEach((p,i)=>man({g:p.g,i:p.id},p.num,kit(p.team),p.num,"player",[i?1.0:-1.0,-50],i?-PI/2:PI/2));
      else if(c.shot==="hero"){const p=K[0];man({g:p.g,i:p.id},p.num,k0,p.num,c.bare?"bare":"player",[0,-50],0);if(c.pals)for(let i=0;i<4;i++)man({g:RANK[i*2]},(p.num*7+i*13)%89+1,k0,i*5+p.num,"player",[(i%2?1:-1)*(1.35+.75*(i>1)),-51.2-.5*(i>1)],0)}
      else if(c.shot==="react"){const o=coach(c.coach).root.position,s=coach(c.coach).side;for(let i=0;i<6;i++)man({g:RANK[(i*3+1)%8]},(i*17+(c.n||0)*7)%89+1,k0,i*3+(c.n||0),i%3===1?"bare":"player",[s*(30.2+(i%2)*.9),o.z+(i-2.5)*1.15+(i>2?.55:-.55)],-s*PI/2)}
      else if(c.shot==="family"){const s=coach(K[0].team).side,p=K[0],nm=String(p.name||"").split(" ").slice(-1)[0].toUpperCase();
        for(let i=0;i<3;i++){const a=man({g:"S"},p.num,k0,(p.num||3)*3+i*4+1,"bare",[s*40.25,-50+(i-1)*1.25,i===2?1.55:1.75],-s*PI/2);if(i===2)a.r.root.scale.multiplyScalar(.72)}
        const b=board(2.5,.95,640,(g,w,hh)=>{g.fillStyle="#f7f4ea";g.fillRect(0,0,w,hh);g.strokeStyle=k0.fill;g.lineWidth=22;g.strokeRect(11,11,w-22,hh-22);g.fillStyle=k0.fill;g.textAlign="center";g.textBaseline="middle";let f=120;do g.font=`800 ${f}px sans-serif`;while(g.measureText(nm).width>w*.82&&(f-=6)>30);g.fillText(nm,w/2,hh*.40);g.font="800 58px sans-serif";g.fillText(`★ ${p.num||""} ★`,w/2,hh*.76)});b.rotation.y=-s*PI/2;b.position.set(s*39.6,2.1,-50.6);add(b);cur.sign=b}
      else if(c.shot==="injury")injury(c);
      else if(c.shot==="title"||c.shot==="mvp"){const mvp=c.shot==="mvp",p=K[0];stage(k0);
        for(let i=0;i<13;i++){const a=PI*(.56+.88*i/12),R=i%2?3.5:2.6;man({g:RANK[i%8]},(i*19+4)%89+1,k0,i*3+1,i%3===2?"player":"bare",[Math.sin(a)*R,-49.9+Math.cos(a)*R*.72],Math.sin(a)*-.35)}
        const suit=man({g:"S"},5,{fill:"#1d2433",trim:"#1d2433",text:"#fff"},2,"host",[mvp?-.75:-.65,-49.7,UPON],PI/2);suit.suit=1;
        if(p&&p.id){A[0].star=1;scene.remove(A[0].r.root);A.shift();const m=man({g:p.g,i:p.id},p.num,k0,p.num,"bare",mvp?[.42,-49.65,UPON]:[1.45,-49.8,UPON],mvp?-PI/2:-.3);m.star=1}
        if(mvp){cur.cup=prize();const nm=String(p.label||p.name||"").toUpperCase(),line=String(p.line||"");
          const b=board(4.8,1.5,1024,(g,w,hh)=>{g.fillStyle=k0.fill;g.fillRect(0,0,w,hh);g.strokeStyle="#e8b93c";g.lineWidth=16;g.strokeRect(8,8,w-16,hh-16);g.fillStyle=k0.text;g.textAlign="center";g.textBaseline="middle";const fit=(t,f,y,wt)=>{do g.font=`${wt} ${f}px sans-serif`;while(g.measureText(t).width>w*.88&&(f-=4)>24);g.fillText(t,w/2,y)};fit("SUPER BOWL MVP",58,hh*.23,700);fit(nm,118,hh*.53,800);if(line)fit(line,44,hh*.82,600)});b.position.set(0,4.1,-53.1);add(b)}
        else cur.cup=add(trophy());
        cur.paper=confetti([k0.fill,k0.trim,"#ffd65a","#ffffff"])}}

    /* une image ; rend le cadrage */
    function step(c,dt){if(!KINDS.includes(c.shot)){stop();return null}
      if(!cur||cur.key!==c.key)start({...c});u+=dt;const s=cur.shot,all=h.coaches();
      if(s==="injury")return hurtStep();
      if(s==="duo"){A.forEach((a,i)=>{const b=Math.sin(u*2.1+i*2)*.03;stand(a,CROSS,CROSS,{lean:.05+b});look(a,-.02,Math.sin(u*.9+i)*.06)});return{p:V(Math.sin(u*.12-.3)*5.2,1.55,-50+Math.cos(u*.12-.3)*(5.6-.12*Math.min(u,6))),l:V(0,1.32,-50),fov:34}}
      if(s==="hero"){A.forEach((a,i)=>{const w=sm(.7,1.1,u)*(1-sm(3.6,4.1,u)),q=Math.abs(Math.sin(u*7+i));if(i)stand(a,CLAP(q),CLAP(q),{hop:.03*q});else{stand(a,[mix(CALM[0],FIST[0],w),mix(.22,FIST[1],w),-.3,0,1],CALM,{hop:.10*w*Math.abs(Math.sin(u*6))});look(a,-.05,Math.sin(u*.8)*.18)}});return{p:V(Math.sin(u*.10+.25)*4.5,1.5,-50+Math.cos(u*.10+.25)*4.5),l:V(0,1.28,-50),fov:36}}
      if(s==="react"){const k=coach(c.coach),o=k.root.position,side=k.side,z=o.z,good=c.joy;
        A.forEach((a,i)=>{const w=sm(.05+.12*i,.3+.12*i,u),j=Math.abs(Math.sin(u*6.6+a.ph));a.r.root.position.x=mix(a.at[0],a.at[0]-side*.7*good,sm(0,.5,u));if(good)stand(a,i%3===2?[-2.9,.3,-.4,0,w]:[UP[0],UP[1],UP[2],0,w],i%3===1?[-.6,.2,-1.6,.4,w]:[UP[0],UP[1],UP[2],0,w],{hop:.22*j*w});else{const H=i%2?HEAD:CROSS;stand(a,[...H.slice(0,4),w],[...H.slice(0,4),w],{lean:.10*w});look(a,.30*w,Math.sin(u*1.2+i)*.12)}});
        const w=sm(.15,.5,u);if(good){const p=Math.sin(u*9)*.35;h.limbs(k,0,0,[-1.6+p,.10,-1.35,0,w],[-1.6-p,.10,-1.35,0,w],{hop:.07*Math.abs(p)*w})}else{h.limbs(k,0,0,[...HEAD.slice(0,4),w],[...HEAD.slice(0,4),w],{lean:.16*w});k.head.rotation.x=.25*w}
        k.root.rotation.y=-side*PI/2;return{p:V(o.x-side*(5.4-.12*Math.min(u,4)),1.7,z+.9),l:V(o.x+side*.5,1.35,z),fov:44}}
      if(s==="family"){const sd=coach(cur.cast[0].team).side;A.forEach((a,i)=>{const j=Math.abs(Math.sin(u*6+a.ph));stand(a,i===1?UP:i?UP:HOLD,i===1?UP:i?UP:HOLD,{hop:i?.10*j:.03*j});look(a,-.05,Math.sin(u+i)*.1)});cur.sign.position.y=2.12+.05*Math.sin(u*5);return{p:V(sd*34.2,2.75,-49.4+u*.10),l:V(sd*40,2.72,-50.05),fov:34}}
      if(s==="shake"){const w=sm(0,2.0,u),g=sm(1.8,2.15,u)*(1-sm(4.6,5.1,u)),pat=sm(2.5,2.9,u)*(1-sm(4.4,4.9,u)),go=u<1.9?2.4:0;all.forEach((k,i)=>{const sd=i?1:-1;k.root.position.set(sd*mix(3.4,.62,w),0,-50);k.root.rotation.y=-sd*PI/2;const pump=Math.sin(u*9)*.06*g;
          h.limbs(k,go,u*7,[-1.05,.28,-.55,.25,pat],[-1.12+pump,-.10,-.42,0,g],{lean:.05*g});k.head.rotation.set(-.04,0,.05*Math.sin(u*2+i))});return{p:V(Math.sin(.25+u*.05)*4.6,1.6,-50+Math.cos(.25+u*.05)*4.6),l:V(0,1.32,-50),fov:36}}
      /* title, mvp : l'homme en costume tend le trophée, l'autre le prend, se tourne vers le public et le lève */
      const mvp=s==="mvp",give=sm(.9,1.7,u),face=sm(2.2,2.9,u),up=sm(2.5,3.2,u),party=u>2.7,winner=mvp&&A.find(a=>a.star),coachR=mvp?null:coach(c.coach),wx=mvp?.42:.45,arms=[mix(-1.25,-2.85,up),mix(-.05,.02,up),mix(-.45,-.12,up),0,1],hop=party?.05*Math.abs(Math.sin(u*4)):0;
      if(coachR){coachR.root.rotation.y=mix(-PI/2,.05,face);h.limbs(coachR,0,0,arms,arms,{hop});coachR.root.position.set(wx,UPON+hop,-49.7);coachR.head.rotation.set(-.12*up,.05,0)}
      A.forEach((a,i)=>{const j=Math.abs(Math.sin(u*(5.2+rnd(i)*1.6)+a.ph)),C=CLAP(j);
        if(a.suit){const g=1-sm(1.6,2.1,u),r=[-1.25,-.05,-.45,0,g],q=u>2.1?C:r;stand(a,q,q,{});a.r.root.rotation.y=mix(PI/2,.55,face);look(a,0,0);return}
        if(a===winner){a.r.root.rotation.y=mix(-PI/2,.05,face);h.limbs(a.r,0,0,arms,arms,{hop});a.r.root.position.y=UPON+hop;look(a,-.12*up,.05);return}
        if(!party||mvp&&i%3===0){stand(a,C,C,{hop:.02*j});look(a,-.05,Math.sin(u+i)*.15);return}
        stand(a,i%4===1?C:UP,i%4===1?C:i%4===2?FIST:UP,{hop:(a.star?.06:.22)*j});look(a,-.12,Math.sin(u*1.3+i)*.2)});
      const zc=mvp?-49.65:-49.7;cur.cup.position.set(mix(mix(-.24,.02,give),wx,face),mix(.80,2.0,up)+UPON+hop,zc+.36*Math.sin(face*PI/2)*(1-up*.5));cur.cup.rotation.y=face*(mvp?0:.5)+(party?Math.sin(u*1.1)*.25:0);rain(cur.paper,u-2.7);
      const near=mvp?mix(6.6,5.8,sm(0,6,u)):mix(5.2,7.0,sm(2.2,4.2,u)),w=u*.06-(mvp?.18:.3);return{p:V(Math.sin(w)*near,mvp?1.75:1.9,-50+Math.cos(w)*near),l:V(0,mvp?mix(1.8,2.6,sm(2.0,3.6,u)):mix(1.45,1.7,face),-50),fov:42}}
    return{step,stop,get on(){return!!cur},get kind(){return cur&&cur.shot},get people(){return A.length}}}
  return{make,KINDS}})();
