@echo off
cd /d "%~dp0"
set PYTHONUTF8=1
python -m pipeline.worker.run_now --limit 5
if exist "%~dp0pipeline\out" start "" "%~dp0pipeline\out"
pause
