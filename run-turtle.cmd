@echo off
rem Turtle World in one window: builds the viewer, starts the world server, opens your browser.
rem Double-click this file, or run .\run-turtle.cmd in a terminal. Close the window (or Ctrl+C) to stop;
rem his world is saved when the server stops.
setlocal
cd /d "%~dp0"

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
echo   Turtle World: http://localhost:8000
echo   (close this window or press Ctrl+C to stop; his world is saved)
echo.
rem Open the browser a few seconds from now, once the server is listening.
start "" /b cmd /c "timeout /t 4 /nobreak >nul & start http://localhost:8000"

cd server
.venv\Scripts\python.exe -m uvicorn app.main:app --port 8000
