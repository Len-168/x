@echo off
cd /d %~dp0
rem Dry run: shows what would happen, installs nothing
set MB_DRY_RUN=1
python agent.py
pause
