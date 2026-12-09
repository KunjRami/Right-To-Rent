@echo off
setlocal
cd /d %~dp0
start "RightToRent API" cmd /k "cd /d %~dp0backend && call .venv\Scripts\activate.bat && uvicorn app.main:app --reload --host 127.0.0.1 --port 8000"
timeout /t 3 /nobreak >nul
start "RightToRent Web" cmd /k "cd /d %~dp0 && npm run dev"
