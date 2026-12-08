@echo off
rem Turtle World in one window: builds the viewer, starts the world server, opens your browser.
rem Double-click this file, or run .\run-turtle.cmd in a terminal. Close the window (or Ctrl+C) to stop;
rem his world is saved when the server stops.
setlocal
cd /d "%~dp0"

rem Already running in the background? Just open him.
powershell -NoProfile -Command "try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/api/health | Out-Null; exit 0 } catch { exit 1 }"
if not errorlevel 1 (
  start "" http://127.0.0.1:8000
  exit /b 0
)

if not exist "server\.venv\Scripts\python.exe" (
  echo First-time setup is needed: see "Run it" in README.md ^(create server\.venv and pip install^).
  pause
  exit /b 1
)
if not exist "client\node_modules" (
  echo Installing the viewer's packages ^(first run only^)...
  pushd client
  call npm.cmd install || (popd & pause & exit /b 1)
  popd
)

echo Building the viewer...
pushd client
call npx.cmd vite build --logLevel warn || (popd & pause & exit /b 1)
popd

echo.
echo   Turtle World: http://127.0.0.1:8000
echo   (close this window or press Ctrl+C to stop; his world is saved)
echo.
rem Open the browser once the server answers (catching up after a long break can take a while).
start "" /b powershell -NoProfile -Command "for ($i = 0; $i -lt 300; $i++) { try { Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 http://127.0.0.1:8000/api/health | Out-Null; Start-Process 'http://127.0.0.1:8000'; break } catch { Start-Sleep -Seconds 1 } }"

cd server
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
if errorlevel 1 (
  echo.
  echo The world server stopped with an error ^(see above^). Is another copy already running?
  pause
)
