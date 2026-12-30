@echo off
cd /d %~dp0
set MB_AGENT_TOKEN=change-me-secret-token
pip install -r requirements.txt
uvicorn main:app --host 0.0.0.0 --port 8000
pause
