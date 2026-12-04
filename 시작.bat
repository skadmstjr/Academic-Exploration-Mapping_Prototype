@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
python pipeline\scripts\setup_windows.py
pause
