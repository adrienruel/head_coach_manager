"""
Launcher of the game ("Draft GM.exe" is this script frozen with PyInstaller).
Double-click: finds Python on the computer, installs pandas/numpy the first time if they are missing, starts the game server
and opens the browser. Closing the window stops the game. Rebuild the exe with build_launcher.bat.
"""
import os
import shutil
import subprocess
import sys

FOLDER = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
NEEDED = "import sys, pandas, numpy; assert sys.version_info >= (3, 9)"


def candidates():
    for cmd in (["py", "-3"], ["python"], ["python3"]):
        if shutil.which(cmd[0]):
            yield cmd


def works(cmd):
    try:
        return subprocess.run(cmd + ["-c", NEEDED], capture_output=True, cwd=FOLDER, timeout=60).returncode == 0
    except Exception:  # noqa: BLE001
        return False


def find_python():
    first = None
    for cmd in candidates():
        first = first or cmd
        if works(cmd):
            return cmd
    if first is None:
        return None
    print("First launch: installing the libraries the game needs (pandas, numpy)...")
    if subprocess.run(first + ["-m", "pip", "install", "-r", os.path.join(FOLDER, "requirements.txt")]).returncode == 0 and works(first):
        return first
    return None


def pause(message):
    print("\n" + message)
    input("Press Enter to close...")


def main():
    os.chdir(FOLDER)
    if not os.path.isdir(os.path.join(FOLDER, "Game")):
        return pause("This program must stay in the game folder (next to the 'Game' folder).")
    python = find_python()
    if python is None:
        return pause("Python 3.9+ was not found (or the libraries could not be installed).\n"
                     "Install Python from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then run this program again.")
    print("Starting the game... your browser will open. Close this window to stop the game.\n")
    try:
        subprocess.run(python + ["-m", "Game.server"] + sys.argv[1:], cwd=FOLDER)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
