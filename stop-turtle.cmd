@echo off
rem Stops the background Turtle World server. His world is saved every few seconds.
rem Only stops the process on port 8000 if it is this project's server.
powershell -NoProfile -Command "$c = Get-NetTCPConnection -LocalPort 8000 -State Listen -ErrorAction SilentlyContinue; if (-not $c) { 'Turtle World is not running.'; exit }; $p = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $c[0].OwningProcess); if ($p.CommandLine -notmatch 'uvicorn app.main:app') { 'Port 8000 is used by something else; leaving it alone.'; exit }; $pp = Get-CimInstance Win32_Process -Filter ('ProcessId=' + $p.ParentProcessId); Stop-Process -Id $p.ProcessId; if ($pp -and $pp.CommandLine -match 'uvicorn app.main:app') { Stop-Process -Id $pp.ProcessId }; 'Turtle World stopped.'"
