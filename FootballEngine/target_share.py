"""
Qui reçoit le ballon sur chaque concept, mesuré sur le terrain (moteur 2D) : part des ballons par place (receveur 0, 1, 2..., tight end, back).
Le coordinateur s'en sert pour placer son meilleur receveur (plays2d.feature_star), le moteur rapide pour tirer la première lecture (resolve._targets).
    python -m FootballEngine.target_share 60        (à refaire quand les routes ou les lectures du 2D changent)
"""
import json
import os
import sys
from collections import Counter
from typing import Dict

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "target_share.json")
_CACHE: Dict[str, Dict[str, float]] = {}


def table() -> Dict[str, Dict[str, float]]:
    """{concept: {"WR0": part, "TE0": part, ...}} ; vide si le fichier manque."""
    if not _CACHE and os.path.exists(PATH):
        with open(PATH, encoding="utf-8") as f:
            _CACHE.update(json.load(f))
    return _CACHE


def measure(n: int) -> Dict[str, Dict[str, float]]:
    from FootballEngine import play_lab as L, plays2d as P
    from FootballEngine.playbook import PASS_CONCEPTS
    keep, count = P.pass_2d, Counter()

    def spy(off, *a, **k):
        r = keep(off, *a, **k)
        if r.target is not None:
            for pos, pool in (("WR", off.wrs), ("TE", off.tes), ("RB", off.rbs)):
                for i, p in enumerate(pool):
                    if p is r.target:
                        count[f"{pos}{i}"] += 1
        return r
    out, P.pass_2d = {}, spy
    try:
        for c in PASS_CONCEPTS:
            count.clear()
            for cov in ("cover_1", "cover_2", "cover_3", "cover_4"):
                L.sample(c, (cov, "none"), n, seed=11, drill=74)
            total = max(1, sum(count.values()))
            out[c] = {k: round(v / total, 3) for k, v in sorted(count.items(), key=lambda kv: -kv[1])}
    finally:
        P.pass_2d = keep
    return out


if __name__ == "__main__":
    data = measure(int(sys.argv[1]) if len(sys.argv) > 1 else 60)
    with open(PATH, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=1, ensure_ascii=False)
    for name, shares in data.items():
        print(name, shares)
