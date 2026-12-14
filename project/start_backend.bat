@echo off
title Cost-Aware Router - FastAPI backend (port 8000)
cd /d "%~dp0"
if exist .venv\Scripts\activate.bat call .venv\Scripts\activate.bat
echo Starting FastAPI on http://127.0.0.1:8000  (API docs: http://127.0.0.1:8000/docs)
python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
pause
