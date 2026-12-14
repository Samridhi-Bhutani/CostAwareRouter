@echo off
title Cost-Aware Router - Frontend (Vite, port 3000)
cd /d "%~dp0"
echo Starting the React app on http://localhost:3000 (proxying /api to port 8000)
call npm run dev
pause
