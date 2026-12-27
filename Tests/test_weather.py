"""
Météo du match (Game/ui/js/replay_weather.js) : visuelle seulement, tirée du lieu et de la date. Règles pures, lues avec node.
    python -m unittest Tests.test_weather -v
"""
import json
import os
import shutil
import subprocess
import unittest

FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "Game", "ui", "js", "replay_weather.js")


@unittest.skipUnless(shutil.which("node"), "node not installed")
class Weather(unittest.TestCase):
    def run_js(self, expr):
        with open(FILE, encoding="utf-8") as f:
            code = f.read()
        r = subprocess.run(["node", "-e", f"{code}\nconsole.log(JSON.stringify((()=>{{{expr}}})()))"], capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    def test_the_same_game_always_has_the_same_weather(self):
        got = self.run_js("const g={home:'Packers',year:2026,week:15,game_id:'x'};return[0,1,2,3].map(()=>RWEATHER.pick(g))")
        self.assertEqual(len(set(got)), 1)

    def test_domes_stay_dry_and_snow_needs_a_cold_city_in_winter(self):
        count = "const C=(home,week)=>{const n={};for(let y=2000;y<2600;y++){const k=RWEATHER.pick({home,year:y,week,game_id:'g'});n[k]=(n[k]||0)+1}return n};"
        got = self.run_js(count + "return{dome:C('Lions',16),winter:C('Packers',16),summer:C('Packers',2),miami:C('Dolphins',16)}")
        self.assertEqual(list(got["dome"]), ["clear"])
        self.assertGreater(got["winter"].get("snow", 0), 100)
        self.assertNotIn("snow", got["summer"])
        self.assertLess(got["miami"].get("snow", 0), 30)


if __name__ == "__main__":
    unittest.main()
