@echo off
rem Rebuilds "Draft GM.exe" (needs: pip install pyinstaller)
cd /d "%~dp0"
python -m PyInstaller --onefile --console --name "Draft GM" --distpath . --workpath build_tmp --specpath build_tmp launcher.py
rmdir /s /q build_tmp
