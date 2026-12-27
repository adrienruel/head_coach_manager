"""
Lanceur autonome ("Draft GM standalone.exe") : Python et les bibliothèques sont dans l'exe, rien à installer.
Le code du jeu et ses données restent lus dans le dossier (un git pull suffit, sans reconstruire). Reconstruire : build_standalone.bat.
"""
import multiprocessing
import os
import runpy
import sys

FOLDER = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))


def main():
    os.chdir(FOLDER)
    sys.path.insert(0, FOLDER)
    if not os.path.isdir(os.path.join(FOLDER, "Game")):
        print("This program must stay in the game folder (next to the 'Game' folder).")
        return input("Press Enter to close...")
    module = "Game.server"
    if sys.argv[1:2] == ["--run"] and len(sys.argv) > 2:          # "--run Game.presets compact" : les autres commandes du jeu
        module = sys.argv[2]
        del sys.argv[1:3]
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    multiprocessing.freeze_support()
    main()
