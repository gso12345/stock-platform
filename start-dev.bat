@echo off
rem Starts the server (8000) and the web app (5173) together.
rem First time: install both as described in README.md.
rem ASCII only on purpose: cmd reads this file in the system code page.
cd /d "%~dp0backend"
start "StockPlatform server" /min cmd /c ".\venv\Scripts\uvicorn.exe app.main:app --port 8000 >> server.log 2>&1"
timeout /t 2 /nobreak > nul
cd /d "%~dp0frontend"
start "StockPlatform web" /min cmd /c "npm run dev"
