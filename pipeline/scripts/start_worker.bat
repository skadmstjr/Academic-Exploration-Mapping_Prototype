@echo off
cd /d "%~dp0\..\.."
set PYTHONUTF8=1
python -m pipeline.worker.server
pause
