import random,json
from FootballEngine import plays2d as P, playbook as PB, resolve as R, roster
roster.load_team("Patriots"); T=sorted(roster._LEAGUE["teams"])
def units(s,k):
    h,a=random.Random(s).sample(T,2); th,ta=roster.load_team(h).fresh(),roster.load_team(a).fresh()
    return R.build_off_unit(th,PB.OFF_PERSONNEL["11"],k),R.build_def_unit(ta,PB.DEF_PERSONNEL["nickel"])
def job(k,play,cov,bl,show,hot,ok,form="shotgun"):
    for s in range(4000):
        off,dfn=units(s,k); rng=random.Random(s)
        if k=="pass": r=P.pass_2d(off,dfn,PB.PASS_CONCEPTS[play],PB.COVERAGES[cov],PB.BLITZES[bl],None,(None,None),75,70,rng,62,formation=form,show=show,hot=hot)
        else: r=P.run_2d(off,dfn,PB.RUN_PLAYS[play],PB.COVERAGES[cov],(None,None),75,70,rng,formation=form,blitz=PB.BLITZES[bl],los=38,show=show)
        if ok(r): return s,r
def tk(r): return any(m["type"]=="end" for m in r.trace["marks"])
S=[("bluff",)+job("pass","dig","cover_3","none",True,False,lambda r:r.kind=="complete" and 17<=r.yards<=30 and r.air_yards>=11 and "pressure" not in r.flags),
   ("blitz",)+job("pass","dig","cover_1","double_a",True,False,lambda r:r.kind=="sack"),
   ("run",)+job("run","inside_left","cover_3","none",False,False,lambda r:12<=r.yards<=25)]
NUM={"QB":[12],"RB":[28,34],"WR":[11,17,83,88],"TE":[87,85],"OL":[72,65,58,66,76],"DL":[94,97,91,98],"LB":[54,52,58,55],"CB":[21,24,29,27],"S":[32,36]}
out=[]
for name,s,r in S:
    t=r.trace; c={}; pl=[]
    for p in t["players"]:
        k=(p["team"],p["group"]); i=c.get(k,0); c[k]=i+1; pl.append([p["team"],p["group"],p["label"],NUM.get(p["group"],[1])[i%len(NUM.get(p["group"],[1]))]])
    idx={p["id"]:i for i,p in enumerate(t["players"])}
    marks=[{**{k:v for k,v in m.items() if k!="player"},**({"p":idx.get(m["player"])} if "player" in m else {})} for m in t["marks"]]
    tac=getattr(r,"tackler",None) or getattr(r,"defender",None)
    out.append({"id":name,"yards":r.yards,"los":t["los"],"dt":t["dt"],"sc":t["scale"],"by":t["ball_y"],"pl":pl,"tk":idx.get(tac.id) if tac else None,"f":t["frames"],"b":t["ball"],"m":marks})
    print(name,s,r.yards,len(t["frames"]),t["scale"],t["dt"],marks,out[-1]["tk"])
    print([ (x[2],a/t["scale"]-t["los"],b/t["scale"]) for x,a,b in zip(pl,t["frames"][0][::2],t["frames"][0][1::2])])
open("proto3d/data.json","w").write(json.dumps(out,separators=(",",":")))
