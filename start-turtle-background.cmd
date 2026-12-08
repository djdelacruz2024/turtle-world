@echo off
rem Starts Turtle World hidden in the background, so http://127.0.0.1:8000 just works.
rem Used by the Windows login shortcut (install-autostart.cmd). Stop it with stop-turtle.cmd.
rem Server output goes to server\data\server.log.
setlocal
cd /d "%~dp0"

powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/api/health | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 (
  echo Turtle World is already running: http://127.0.0.1:8000
  exit /b 0
)

if not exist "server\.venv\Scripts\python.exe" (
  echo First-time setup is needed: see "Run it" in README.md.
  pause
  exit /b 1
)
if not exist "client\dist\index.html" (
  echo Building the viewer ^(first run only^)...
  pushd client
  call npx.cmd vite build --logLevel warn
  popd
)
if not exist "server\data" mkdir "server\data"

powershell -NoProfile -Command "Start-Process -WindowStyle Hidden -WorkingDirectory '%~dp0server' -FilePath '%~dp0server\.venv\Scripts\python.exe' -ArgumentList '-m','uvicorn','app.main:app','--port','8000' -RedirectStandardOutput '%~dp0server\data\server.out.log' -RedirectStandardError '%~dp0server\data\server.log'"
echo Turtle World is starting in the background: http://127.0.0.1:8000
