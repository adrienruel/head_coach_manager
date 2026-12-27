@echo off
rem Rebuilds "Draft GM standalone.exe" (needs: pip install pyinstaller -r requirements.txt)
cd /d "%~dp0"
python build_standalone.py
