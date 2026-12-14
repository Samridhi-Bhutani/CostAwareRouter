@echo off
title Cost-Aware Router - start all
cd /d "%~dp0"
echo Starting the router with the configured Ollama and database connections.
start "Router backend" /D "%~dp0." cmd /c start_backend.bat
echo Waiting for FastAPI at http://127.0.0.1:8000/api/config...
powershell.exe -NoProfile -Command "$deadline = (Get-Date).AddSeconds(60); do { try { $response = Invoke-WebRequest -UseBasicParsing -Uri 'http://127.0.0.1:8000/api/config' -TimeoutSec 2; if ($response.StatusCode -eq 200) { exit 0 } } catch {} ; Start-Sleep -Milliseconds 500 } while ((Get-Date) -lt $deadline); exit 1"
if errorlevel 1 (
    echo FastAPI did not respond in time. Check the Router backend window.
    exit /b 1
)
start "Router frontend" /D "%~dp0." cmd /c start_frontend.bat
echo Backend:  http://127.0.0.1:8000/api/health
echo Frontend: http://localhost:3000
