@echo off
rem Makes Turtle World start in the background every time you log into Windows.
rem Run with "remove" to undo:  install-autostart.cmd remove
setlocal
set "LINK=%APPDATA%\Microsoft\Windows\Start Menu\Programs\Startup\Turtle World.lnk"

if /i "%~1"=="remove" (
  if exist "%LINK%" del "%LINK%"
  echo Turtle World will no longer start at login.
  exit /b 0
)

powershell -NoProfile -Command "$s = (New-Object -ComObject WScript.Shell).CreateShortcut($env:LINK); $s.TargetPath = '%~dp0start-turtle-background.cmd'; $s.WorkingDirectory = '%~dp0'; $s.WindowStyle = 7; $s.Description = 'Turtle World (background)'; $s.Save()"
echo Turtle World will start in the background each time you log in.
echo Bookmark http://127.0.0.1:8000. To undo: install-autostart.cmd remove
