"""
Construit "Draft GM standalone.exe" (pip install pyinstaller). Le code du jeu n'est pas dans l'exe : on relève ses imports
pour y mettre les modules Python et les bibliothèques dont il a besoin.
"""
import ast
import importlib.util
import os
import shutil

import PyInstaller.__main__

ROOT = os.path.dirname(os.path.abspath(__file__))
LOCAL = ("Game", "Games", "FootballEngine", "Tests")


def imports():
    found = set()
    for folder in LOCAL[:3]:
        for base, _dirs, files in os.walk(os.path.join(ROOT, folder)):
            for f in (f for f in files if f.endswith(".py")):
                with open(os.path.join(base, f), encoding="utf-8-sig") as h:
                    tree = ast.parse(h.read())
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        found.update(a.name for a in node.names)
                    elif isinstance(node, ast.ImportFrom) and not node.level:
                        found.add(node.module)
    keep = []
    for name in sorted(found):
        top = name.split(".")[0]
        if top not in LOCAL and top != "matplotlib" and importlib.util.find_spec(top):
            keep.append(name)
    return keep


if __name__ == "__main__":
    os.chdir(ROOT)
    args = ["--onefile", "--console", "--noconfirm", "--name", "Draft GM standalone", "--distpath", ".",
            "--workpath", "build_tmp", "--specpath", "build_tmp"]
    for name in imports():
        args += ["--hidden-import", name]
    for name in LOCAL + ("matplotlib", "tkinter"):
        args += ["--exclude-module", name]
    PyInstaller.__main__.run(args + ["launcher_standalone.py"])
    shutil.rmtree("build_tmp", ignore_errors=True)
