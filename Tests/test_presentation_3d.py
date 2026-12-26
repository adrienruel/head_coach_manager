"""
Présentation du moteur 3D : réalisateur des ralentis (replay_director.js) et public vivant (replay_crowd.js). Règles pures, lues avec node.
    python -m unittest Tests.test_presentation_3d -v
"""
import json
import os
import shutil
import subprocess
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
JS = os.path.join(ROOT, "Game", "ui", "js")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Presentation(unittest.TestCase):
    def run_js(self, file, name, expr):
        with open(os.path.join(JS, file), encoding="utf-8") as f:
            code = f.read()
        r = subprocess.run(["node", "-e", f"{code}\nconsole.log(JSON.stringify((()=>{{{expr}}})()))"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_a_replay_has_two_short_shots_around_the_moment_that_matters(self):
        base = "{T:7,end:6,passer:0,qb:0,reach:[5],last:5,final:5,contact:{t:5.8},th:{t:2},"
        plays = {"catch": base + "got:{t:5,type:'catch'},how:'tackled'}", "pass td": base + "got:{t:5.2,type:'catch'},how:'touchdown'}", "run td": "{T:7,end:6,reach:[],last:3,final:-1,how:'touchdown'}",
                 "pick": base + "got:{t:4,type:'interception'},how:'tackled'}", "fumble": "{T:7,end:6,reach:[],last:3,final:3,fum:{t:4,who:3}}"}
        for k, q in plays.items():
            shots = self.run_js("replay_director.js", "RDIR", f"return RDIR.plan({q},{{type:'pass'}}).map(s=>({{...s,secs:RDIR.secs(s),slow:RDIR.speed(s,s.key),fast:RDIR.speed(s,s.key-2)}}))")
            self.assertEqual(len(shots), 2, k)
            self.assertNotEqual(shots[0]["k"], shots[1]["k"], k)
            self.assertLess(sum(s["secs"] for s in shots), 9, k)
            for s in shots:
                self.assertTrue(s["a"] <= s["key"] <= s["b"] and s["slow"] < s["fast"], (k, s))

    def test_what_deserves_a_replay(self):
        got = self.run_js("replay_director.js", "RDIR", "const t={trace:{}},w=o=>RDIR.worth({...t,...o});return[w({hl:'td'}),w({hl:'turnover'}),w({hl:'sack',down:1}),w({hl:'sack',down:3}),"
                          "w({type:'run',yards:30}),w({type:'run',yards:4}),w({hl:'td',replay:true}),RDIR.worth({hl:'td'})]")
        self.assertEqual(got, [2, 2, 0, 1, 1, 0, 0, 0])

    def test_the_crowd_reads_the_game(self):
        m = self.run_js("replay_crowd.js", "RCROWD", "const M=(o,...a)=>RCROWD.mood({offense:'A',defense:'H',down:1,yard:40,type:'run',q:1,clock:800,score:{A:0,H:0},...o},'H',...a);"
                        "return{calm:M({}),third:M({down:3}),ours:M({offense:'H',defense:'A',down:3}),joy:M({},'H',1),pain:M({},'A',1),late:M({q:4,clock:60}),lost:M({q:4,clock:60,score:{A:35,H:3}}),won:M({q:4,clock:60,score:{A:3,H:35}}),none:RCROWD.mood(null)}")
        self.assertGreater(m["third"]["up"], m["calm"]["up"])
        self.assertLess(m["ours"]["up"], m["calm"]["up"])                          # silence pour son attaque
        self.assertGreater(m["joy"]["up"], 0.9)
        self.assertLess(m["pain"]["up"], 0.05)
        self.assertGreater(m["pain"]["upA"], 0.9)                                   # le coin des visiteurs fait la fête
        self.assertGreater(m["late"]["up"], 0.5)
        self.assertGreater(m["lost"]["gone"], m["won"]["gone"])
        self.assertLess(m["calm"]["gone"], 0.1)
        self.assertEqual(m["none"]["jump"], 0)

    def test_line_battles_and_moves(self):
        """Duels lus dans la trace : qui tient, qui se dégage, un pancake seulement quand le bloqueur écrase son homme jusqu'au bout ; le style du porteur choisit son geste."""
        r = self.run_js("replay_moves.js", "RMOV", """
          const mk=(duels,id='a')=>{const q={p:{id,type:'run'},dt:.1,n:31,N:4,T:3,end:3,scene:'',pos:[0,1,2,3].map(()=>Array(31).fill([0,0]))};RMOV.plan(q,{duels},()=>false);return q};
          const q=mk([[0,2,.4,null,34,0],[1,3,.5,1.5,-12,1]]),weak=mk([[0,2,.4,null,9,0]]),old=mk(undefined);
          const pose=(i,t)=>RMOV.duel(q,i,t,{L:[0,0],G:[0,0],aL:[0,0],aR:[0,0],oL:0,oR:0,lean:0,yaw:0,hx:0,bodyZ:0});
          RMOV.on=false;const off=mk([[0,2,.4,null,34,0]]);RMOV.on=true;
          return{mate:[RMOV.mate(q,0,10),RMOV.mate(q,3,10),RMOV.mate(q,3,20),RMOV.mate(old,0,10)],pan:q.pan,weak:weak.pan,off:off.duels.length,lean:[pose(0,1.2).lean,pose(2,1.2).lean],
            power:[...Array(8).keys()].map(h=>RMOV.beat('power',.9,true,h)),shifty:[...Array(8).keys()].map(h=>RMOV.beat('shifty',.1,true,h))}""")
        self.assertEqual(r["mate"], [2, 1, -1, -1])
        self.assertEqual((r["pan"]["b"], r["pan"]["d"]), (0, 2))
        self.assertIsNone(r["weak"])
        self.assertEqual(r["off"], 0)
        self.assertGreater(r["lean"][0], r["lean"][1] + 0.4)                     # le bloqueur qui domine est bas, l'autre se redresse
        self.assertTrue(set(r["power"]) <= {"truck", "stiff"})
        self.assertTrue(set(r["shifty"]) <= {"juke", "spin"})


if __name__ == "__main__":
    unittest.main()
